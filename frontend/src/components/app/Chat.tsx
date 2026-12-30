import { FileText, Send, UserRound, Bot, Headset } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Button, Textarea } from '@/components/ui'
import { cn } from '@/lib/utils'
import type { Citation, Message } from '@/lib/types'

export function SourceCitation({ citation }: { citation: Citation }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 text-xs">
      <button className="flex w-full items-center gap-2 px-2.5 py-1.5 text-left" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span className="grid size-5 place-items-center rounded bg-brand-100 font-semibold text-brand-700">{citation.index}</span>
        <FileText className="size-3.5 text-slate-400" aria-hidden />
        <span className="font-medium text-slate-700">{citation.title}{citation.page ? `, p. ${citation.page}` : ''}</span>
      </button>
      {open && <p className="border-t border-slate-200 px-2.5 py-2 text-slate-600">“{citation.snippet}”</p>}
    </div>
  )
}

export function ChatMessage({ message, pending }: { message: Pick<Message, 'role' | 'content'> & Partial<Message>; pending?: boolean }) {
  const mine = message.role === 'CUSTOMER'
  const Avatar = mine ? UserRound : message.role === 'AGENT' ? Headset : Bot
  const author = mine ? 'You' : message.role === 'AGENT' ? String(message.meta?.author ?? 'Support agent') : 'Assistant'
  return (
    <div className={cn('flex gap-3', mine && 'flex-row-reverse')}>
      <div className={cn('grid size-8 shrink-0 place-items-center rounded-full', mine ? 'bg-slate-200' : 'bg-brand-100 text-brand-700')}><Avatar className="size-4" aria-hidden /></div>
      <div className={cn('max-w-[85%] space-y-2', mine && 'items-end')}>
        <div className="text-xs text-slate-500">{author}</div>
        <div className={cn('whitespace-pre-wrap rounded-2xl px-4 py-2.5 text-sm shadow-sm', mine ? 'bg-brand-600 text-white' : 'border border-slate-200 bg-white', pending && 'opacity-80')}>{message.content || '…'}</div>
        {!!message.citations?.length && <div className="space-y-1.5" aria-label="Sources">{message.citations.map((c) => <SourceCitation key={c.chunk_id} citation={c} />)}</div>}
      </div>
    </div>
  )
}

export function ChatInput({ onSend, disabled, placeholder }: { onSend: (text: string) => void; disabled?: boolean; placeholder?: string }) {
  const [text, setText] = useState('')
  const submit = (e?: FormEvent) => {
    e?.preventDefault()
    const value = text.trim()
    if (!value || disabled) return
    onSend(value)
    setText('')
  }
  return (
    <form onSubmit={submit} className="flex items-end gap-2 border-t border-slate-200 bg-white p-3">
      <Textarea aria-label="Message" rows={1} maxLength={4000} value={text} placeholder={placeholder ?? 'Ask about an order, a policy, or request help…'}
        className="max-h-32 min-h-10 resize-none" onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit() } }} />
      <Button type="submit" disabled={disabled || !text.trim()} aria-label="Send"><Send className="size-4" /></Button>
    </form>
  )
}
