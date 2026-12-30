import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { QueryBoundary } from '@/components/app/QueryBoundary'
import { Button, Card, DataTable, EmptyState, Input, PageHeader, Pager, Select, StatusBadge, Textarea } from '@/components/ui'
import { useAuth } from '@/features/auth'
import { errorOf, http } from '@/lib/api'
import { fmtDate } from '@/lib/utils'
import type { Page, Staff, Ticket, TicketDetail } from '@/lib/types'

const STATUSES = ['OPEN', 'IN_PROGRESS', 'WAITING_CUSTOMER', 'RESOLVED', 'CLOSED']

/** Ticket list used by customers (own tickets) and staff (queue with filters). */
export function TicketList({ base, staff }: { base: string; staff?: boolean }) {
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const [status, setStatus] = useState('')
  const [assigned, setAssigned] = useState('')
  const [escalated, setEscalated] = useState('')
  const [q, setQ] = useState('')
  const query = useQuery({
    queryKey: ['tickets', { page, status, assigned, escalated, q }],
    queryFn: async () => (await http.get<Page<Ticket>>('/tickets', { params: { page, page_size: 10, sort: '-updated_at', status: status || undefined, assigned: assigned || undefined, escalated: escalated || undefined, q: q || undefined } })).data,
  })
  return (
    <>
      <div className="mb-4 flex flex-wrap gap-2">
        <Input aria-label="Search tickets" placeholder="Search subject or number" className="max-w-xs" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} />
        <Select aria-label="Status" className="w-auto" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }}><option value="">All statuses</option>{STATUSES.map((s) => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}</Select>
        {staff && <Select aria-label="Assignment" className="w-auto" value={assigned} onChange={(e) => { setAssigned(e.target.value); setPage(1) }}><option value="">Anyone</option><option value="me">Assigned to me</option><option value="unassigned">Unassigned</option></Select>}
        {staff && <Select aria-label="Escalation" className="w-auto" value={escalated} onChange={(e) => { setEscalated(e.target.value); setPage(1) }}><option value="">All</option><option value="true">Escalated</option><option value="false">Not escalated</option></Select>}
      </div>
      <QueryBoundary query={query}>{(d) => d.items.length === 0 ? <EmptyState title="No tickets match" description="Try changing the filters." /> : (
        <>
          <DataTable rows={d.items} rowKey={(t) => t.id} onRowClick={(t) => navigate(`${base}/${t.id}`)} columns={[
            { header: 'Ticket', cell: (t) => <Link className="font-medium text-brand-700" to={`${base}/${t.id}`}>{t.number}</Link> },
            { header: 'Subject', cell: (t) => <span>{t.subject}{t.escalated && <span className="ml-2 text-xs font-medium text-amber-700">Escalated</span>}</span> },
            ...(staff ? [{ header: 'Customer', cell: (t: Ticket) => t.customer_name }, { header: 'Assignee', cell: (t: Ticket) => t.assignee_name ?? 'Unassigned' }] : []),
            { header: 'Priority', cell: (t) => <StatusBadge value={t.priority} /> },
            { header: 'Status', cell: (t) => <StatusBadge value={t.status} /> },
            { header: 'Updated', cell: (t) => fmtDate(t.updated_at) },
          ]} />
          <Pager page={page} pageSize={10} total={d.total} onPage={setPage} />
        </>)}</QueryBoundary>
    </>
  )
}

export function StaffTickets() {
  return (<><PageHeader title="Ticket queue" description="Work escalated and open tickets." /><TicketList base="/staff/tickets" staff /></>)
}

export function TicketDetailPage({ staff }: { staff?: boolean }) {
  const { id = '' } = useParams()
  const qc = useQueryClient()
  const { user } = useAuth()
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const ticket = useQuery({ queryKey: ['ticket', id], queryFn: async () => (await http.get<TicketDetail>(`/tickets/${id}`)).data })
  const team = useQuery({ queryKey: ['staff'], enabled: !!staff, queryFn: async () => (await http.get<Staff[]>('/users/staff')).data })
  const done = () => { setError(''); void qc.invalidateQueries({ queryKey: ['ticket', id] }); void qc.invalidateQueries({ queryKey: ['tickets'] }) }
  const patch = useMutation({ mutationFn: async (body: Record<string, unknown>) => http.patch(`/tickets/${id}`, body), onSuccess: done, onError: (e) => setError(errorOf(e).message) })
  const addNote = useMutation({ mutationFn: async () => http.post(`/tickets/${id}/notes`, { body: note }), onSuccess: () => { setNote(''); done() }, onError: (e) => setError(errorOf(e).message) })
  return (
    <QueryBoundary query={ticket}>{(t) => (
      <>
        <PageHeader title={`${t.number} · ${t.subject}`} description={`Opened by ${t.customer_name} on ${fmtDate(t.created_at)}`} actions={<div className="flex gap-2"><StatusBadge value={t.priority} /><StatusBadge value={t.status} /></div>} />
        <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
          <div className="space-y-6">
            <Card className="p-5"><h2 className="mb-2 text-sm font-medium text-slate-500">Description</h2><p className="whitespace-pre-wrap text-sm">{t.description}</p></Card>
            {t.conversation_id && <Link className="inline-block text-sm font-medium text-brand-700" to={staff ? `/staff/conversations/${t.conversation_id}` : `/app/chat/${t.conversation_id}`}>Open conversation</Link>}
            {staff && (
              <Card className="p-5">
                <h2 className="mb-3 text-sm font-medium text-slate-500">Internal notes (not visible to the customer)</h2>
                {t.notes.length === 0 ? <p className="text-sm text-slate-500">No notes yet.</p> : <ul className="space-y-3">{t.notes.map((n) => <li key={n.id} className="rounded-lg bg-amber-50 p-3 text-sm"><div className="mb-1 text-xs text-slate-500">{n.author_name} · {fmtDate(n.created_at)}</div>{n.body}</li>)}</ul>}
                <Textarea aria-label="New note" className="mt-4" rows={3} maxLength={4000} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Add an internal note…" />
                <Button className="mt-2" disabled={!note.trim()} loading={addNote.isPending} onClick={() => addNote.mutate()}>Add note</Button>
              </Card>)}
          </div>
          <Card className="h-fit space-y-4 p-5 text-sm">
            {staff ? <>
              <label className="block"><span className="mb-1 block text-slate-500">Status</span><Select value={t.status} onChange={(e) => patch.mutate({ status: e.target.value })}>{STATUSES.map((s) => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}</Select></label>
              <label className="block"><span className="mb-1 block text-slate-500">Priority</span><Select value={t.priority} onChange={(e) => patch.mutate({ priority: e.target.value })}>{['LOW', 'MEDIUM', 'HIGH', 'URGENT'].map((s) => <option key={s}>{s}</option>)}</Select></label>
              <label className="block"><span className="mb-1 block text-slate-500">Assignee</span><Select value={t.assignee_id ?? ''} onChange={(e) => patch.mutate({ assignee_id: e.target.value || null })}><option value="">Unassigned</option>{team.data?.filter((s) => s.is_active).map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}</Select></label>
              {user && t.assignee_id !== user.id && <Button variant="secondary" className="w-full" onClick={() => patch.mutate({ assignee_id: user.id })}>Assign to me</Button>}
              <Button variant="secondary" className="w-full" onClick={() => patch.mutate({ escalated: !t.escalated })}>{t.escalated ? 'Remove escalation' : 'Escalate'}</Button>
              <Link className="block text-brand-700" to={`/staff/customers/${t.customer_id}`}>View customer</Link>
            </> : <>
              <div><span className="text-slate-500">Assignee: </span>{t.assignee_name ?? 'Not yet assigned'}</div>
              <div><span className="text-slate-500">Updated: </span>{fmtDate(t.updated_at)}</div>
              {t.status !== 'CLOSED' && <Button variant="secondary" className="w-full" loading={patch.isPending} onClick={() => patch.mutate({ status: 'CLOSED' })}>Close ticket</Button>}
            </>}
            {error && <p role="alert" className="text-red-600">{error}</p>}
          </Card>
        </div>
      </>)}</QueryBoundary>
  )
}
