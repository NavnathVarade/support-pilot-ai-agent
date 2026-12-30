import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { ChatInput, ChatMessage } from '@/components/app/Chat'
import { QueryBoundary } from '@/components/app/QueryBoundary'
import { Button, StatusBadge } from '@/components/ui'
import { errorOf, http, streamMessage } from '@/lib/api'
import type { Conversation, Message } from '@/lib/types'

/** One conversation: history, streaming replies, and the actions available to this viewer. */
export function Thread({ id, staff }: { id: string; staff?: boolean }) {
  const qc = useQueryClient()
  const conversation = useQuery({ queryKey: ['conversation', id], queryFn: async () => (await http.get<Conversation>(`/conversations/${id}`)).data, refetchInterval: 5000 })
  const messages = useQuery({ queryKey: ['messages', id], queryFn: async () => (await http.get<Message[]>(`/conversations/${id}/messages`)).data, refetchInterval: 4000 })
  const [draft, setDraft] = useState<{ user?: string; reply: string; status: string; base: number } | null>(null)
  const [error, setError] = useState('')
  const scroller = useRef<HTMLDivElement>(null)
  // Scroll only the message list; scrollIntoView would also scroll the page.
  useEffect(() => { const el = scroller.current; if (el) el.scrollTop = el.scrollHeight }, [messages.data?.length, draft?.reply, draft?.status])

  const refresh = () => Promise.all([qc.invalidateQueries({ queryKey: ['messages', id] }), qc.invalidateQueries({ queryKey: ['conversation', id] }), qc.invalidateQueries({ queryKey: ['conversations'] })])

  const send = async (text: string) => {
    setError('')
    setDraft({ user: text, reply: '', status: staff ? '' : 'Thinking', base: messages.data?.length ?? 0 })
    try {
      await streamMessage(id, text, crypto.randomUUID(), {
        onStatus: (label) => setDraft((d) => d && { ...d, status: label }),
        onToken: (t) => setDraft((d) => d && { ...d, reply: d.reply + t, status: '' }),
        onError: (m) => setError(m),
        onMessage: () => undefined,
      })
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Message could not be sent')
    } finally {
      await refresh()
      setDraft(null)
    }
  }

  const act = useMutation({
    mutationFn: async (kind: 'handoff' | 'ACTIVE' | 'CLOSED') =>
      kind === 'handoff' ? http.post(`/conversations/${id}/handoff`, {}) : http.patch(`/conversations/${id}`, { status: kind }),
    onSuccess: refresh,
    onError: (e) => setError(errorOf(e).message),
  })

  return (
    <QueryBoundary query={conversation}>
      {(c) => (
        <div className="flex h-[calc(100vh-9rem)] min-h-[420px] flex-col overflow-hidden rounded-[var(--radius-card)] border border-slate-200 bg-slate-50 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-white px-4 py-2.5">
            <div className="min-w-0"><div className="truncate font-medium">{c.title}</div>{staff && <div className="text-xs text-slate-500">{c.customer_name}</div>}</div>
            <div className="flex items-center gap-2">
              <StatusBadge value={c.status} />
              {!staff && c.status === 'ACTIVE' && <Button variant="secondary" loading={act.isPending} onClick={() => act.mutate('handoff')}>Talk to a person</Button>}
              {staff && c.status === 'HANDOFF' && <Button variant="secondary" onClick={() => act.mutate('ACTIVE')}>Return to assistant</Button>}
              {staff && c.status !== 'CLOSED' && <Button variant="ghost" onClick={() => act.mutate('CLOSED')}>Close</Button>}
            </div>
          </div>
          <div ref={scroller} className="flex-1 space-y-5 overflow-y-auto p-4" aria-live="polite">
            <QueryBoundary query={messages}>
              {(list) => (
                <>
                  {list.length === 0 && !draft && <p className="py-10 text-center text-sm text-slate-500">Ask about an order, a policy, or request help.</p>}
                  {list.map((m) => <ChatMessage key={m.id} message={m} />)}
                  {draft?.user && list.length < draft.base + 1 && <ChatMessage message={{ role: 'CUSTOMER', content: draft.user }} pending />}
                  {draft && !staff && list.length < draft.base + 2 && (draft.reply || draft.status) && <ChatMessage message={{ role: 'ASSISTANT', content: draft.reply || `${draft.status}…` }} pending />}
                </>
              )}
            </QueryBoundary>
          </div>
          {error && <p role="alert" className="border-t border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">{error}</p>}
          {c.status === 'CLOSED'
            ? <p className="border-t border-slate-200 bg-white p-3 text-center text-sm text-slate-500">This conversation is closed.</p>
            : staff && c.status !== 'HANDOFF'
              ? <p className="border-t border-slate-200 bg-white p-3 text-center text-sm text-slate-500">The assistant is handling this conversation. Replies are possible after a handoff.</p>
              : <ChatInput onSend={(t) => void send(t)} disabled={!!draft} placeholder={staff ? 'Reply to the customer…' : c.status === 'HANDOFF' ? 'A person will reply here…' : undefined} />}
        </div>
      )}
    </QueryBoundary>
  )
}
