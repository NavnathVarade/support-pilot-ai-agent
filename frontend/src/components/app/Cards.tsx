import { UploadCloud } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, StatusBadge } from '@/components/ui'
import { fmtDate } from '@/lib/utils'
import type { Approval, Ticket } from '@/lib/types'

export function TicketCard({ ticket, to }: { ticket: Ticket; to: string }) {
  return (
    <Link to={to} className="block rounded-[var(--radius-card)] border border-slate-200 bg-white p-4 shadow-sm hover:border-brand-500">
      <div className="flex items-center justify-between gap-2"><span className="text-xs font-medium text-slate-500">{ticket.number}</span><StatusBadge value={ticket.status} /></div>
      <div className="mt-1 font-medium">{ticket.subject}</div>
      <div className="mt-1 text-xs text-slate-500">Updated {fmtDate(ticket.updated_at)}</div>
    </Link>
  )
}

const ACTION_LABEL = { REFUND: 'Refund', CANCEL_ORDER: 'Order cancellation', UPDATE_ACCOUNT: 'Account change' } as const

export function ApprovalCard({ approval, onApprove, onReject }: { approval: Approval; onApprove?: () => void; onReject?: () => void }) {
  const p = approval.payload as Record<string, unknown>
  const details = approval.action === 'UPDATE_ACCOUNT'
    ? Object.entries((p.changes ?? {}) as Record<string, string>).map(([k, v]) => `${k.replace('_', ' ')} → ${v}`).join(', ')
    : `Order ${String(p.order_number)} · ${String(p.amount)} ${String(p.currency)}`
  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2"><span className="font-semibold">{ACTION_LABEL[approval.action]}</span><span className="text-xs text-slate-500">{approval.number}</span></div>
        <StatusBadge value={approval.status} />
      </div>
      <dl className="mt-3 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
        <div><dt className="inline text-slate-500">Customer: </dt><dd className="inline">{approval.customer_name}</dd></div>
        <div><dt className="inline text-slate-500">Details: </dt><dd className="inline">{details}</dd></div>
        {!!p.reason && <div className="sm:col-span-2"><dt className="inline text-slate-500">Customer's reason: </dt><dd className="inline">{String(p.reason)}</dd></div>}
        {!!p.eligibility && <div className="sm:col-span-2"><dt className="inline text-slate-500">Policy check: </dt><dd className="inline">{String(p.eligibility)}</dd></div>}
        <div><dt className="inline text-slate-500">Requested: </dt><dd className="inline">{fmtDate(approval.created_at)}</dd></div>
        <div><dt className="inline text-slate-500">Expires: </dt><dd className="inline">{fmtDate(approval.expires_at)}</dd></div>
        {approval.status !== 'PENDING' && <div className="sm:col-span-2"><dt className="inline text-slate-500">Outcome: </dt><dd className="inline">{approval.result ?? approval.rejection_reason ?? '—'}{approval.approver_name ? ` (by ${approval.approver_name}, ${fmtDate(approval.decided_at)})` : ''}</dd></div>}
      </dl>
      {approval.status === 'PENDING' && (
        <div className="mt-4 flex gap-2">
          <Button onClick={onApprove}>Approve</Button><Button variant="secondary" onClick={onReject}>Reject…</Button>
        </div>
      )}
    </Card>
  )
}

const ACCEPT = '.pdf,.docx,.txt,.md,.markdown'
export function FileUploader({ onFile, uploading, error }: { onFile: (file: File) => void; uploading?: boolean; error?: string }) {
  const input = useRef<HTMLInputElement>(null)
  const [drag, setDrag] = useState(false)
  return (
    <div>
      <div onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files[0]; if (f) onFile(f) }}
        className={`rounded-[var(--radius-card)] border-2 border-dashed p-8 text-center ${drag ? 'border-brand-500 bg-brand-50' : 'border-slate-300 bg-white'}`}>
        <UploadCloud className="mx-auto size-8 text-slate-400" aria-hidden />
        <p className="mt-2 text-sm text-slate-600">Drag a file here, or</p>
        <Button className="mt-2" variant="secondary" loading={uploading} onClick={() => input.current?.click()}>Choose file</Button>
        <input ref={input} type="file" accept={ACCEPT} aria-label="Upload document" className="sr-only" onChange={(e) => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = '' }} />
        <p className="mt-2 text-xs text-slate-500">PDF, DOCX, TXT or Markdown, up to 10 MB</p>
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-red-600">{error}</p>}
    </div>
  )
}
