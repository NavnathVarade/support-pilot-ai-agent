import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Activity, ClipboardCheck, FileCheck2, Headset, Ticket, Users } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { z } from 'zod'
import { ApprovalCard, FileUploader } from '@/components/app/Cards'
import { QueryBoundary } from '@/components/app/QueryBoundary'
import { Button, Card, ConfirmationDialog, DataTable, EmptyState, Field, Input, MetricCard, PageHeader, Pager, Select, StatusBadge, Textarea } from '@/components/ui'
import { useAuth } from '@/features/auth'
import { errorOf, http } from '@/lib/api'
import { fmtDate } from '@/lib/utils'
import type { AgentEvent, AgentStats, Approval, AuditLog, Doc, Overview, Page, Settings, Staff, SystemStatus, TicketStats } from '@/lib/types'

const get = <T,>(url: string, params?: object) => async () => (await http.get<T>(url, { params })).data

export function AdminDashboard() {
  const overview = useQuery({ queryKey: ['overview'], queryFn: get<Overview>('/analytics/overview'), refetchInterval: 15000 })
  const tickets = useQuery({ queryKey: ['ticket-stats'], queryFn: get<TicketStats>('/analytics/tickets') })
  const agent = useQuery({ queryKey: ['agent-stats'], queryFn: get<AgentStats>('/analytics/agent') })
  const status = useQuery({ queryKey: ['system'], queryFn: get<SystemStatus>('/system/status') })
  return (
    <>
      <PageHeader title="Dashboard" description="Live figures for the last 14 days, computed from your data." />
      <QueryBoundary query={overview}>{(o) => (
        <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <MetricCard label="Open tickets" value={o.open_tickets} icon={<Ticket className="size-4" />} />
          <MetricCard label="Pending approvals" value={o.pending_approvals} icon={<ClipboardCheck className="size-4" />} />
          <MetricCard label="Waiting for a person" value={o.handoffs} icon={<Headset className="size-4" />} />
          <MetricCard label="Customers" value={o.customers} icon={<Users className="size-4" />} />
          <MetricCard label="Conversations" value={o.conversations} hint={`${o.messages} messages`} icon={<Activity className="size-4" />} />
          <MetricCard label="Documents ready" value={o.documents_ready} hint={o.documents_failed ? `${o.documents_failed} failed` : undefined} icon={<FileCheck2 className="size-4" />} />
        </div>)}</QueryBoundary>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5"><h2 className="mb-3 font-medium">Tickets created per day</h2>
          <QueryBoundary query={tickets} rows={3}>{(t) => (
            <div className="h-56" role="img" aria-label="Line chart of tickets created per day"><ResponsiveContainer><LineChart data={t.created_per_day}><CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" /><XAxis dataKey="date" tickFormatter={(d: string) => d.slice(5)} fontSize={12} /><YAxis allowDecimals={false} fontSize={12} width={28} /><Tooltip /><Line type="monotone" dataKey="count" name="Tickets" stroke="#4f46e5" strokeWidth={2} dot={false} /></LineChart></ResponsiveContainer></div>)}</QueryBoundary></Card>
        <Card className="p-5"><h2 className="mb-3 font-medium">Assistant requests by tool</h2>
          <QueryBoundary query={agent} rows={3}>{(a) => Object.keys(a.by_intent).length === 0 ? <EmptyState title="No assistant activity yet" /> : (
            <div className="h-56" role="img" aria-label="Bar chart of assistant requests by tool"><ResponsiveContainer><BarChart data={Object.entries(a.by_intent).map(([name, count]) => ({ name: name.replace(/_/g, ' '), count }))} layout="vertical"><CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" /><XAxis type="number" allowDecimals={false} fontSize={12} /><YAxis type="category" dataKey="name" width={130} fontSize={11} /><Tooltip /><Bar dataKey="count" name="Runs" fill="#4f46e5" radius={[0, 4, 4, 0]} /></BarChart></ResponsiveContainer></div>)}</QueryBoundary></Card>
        <Card className="p-5"><h2 className="mb-3 font-medium">Assistant performance</h2>
          <QueryBoundary query={agent} rows={2}>{(a) => (
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <div><dt className="text-slate-500">Runs</dt><dd className="text-xl font-semibold">{a.runs}</dd></div>
              <div><dt className="text-slate-500">Fallbacks / errors</dt><dd className="text-xl font-semibold">{(a.by_status.fallback ?? 0) + (a.by_status.error ?? 0)}</dd></div>
              <div><dt className="text-slate-500">Average latency</dt><dd className="text-xl font-semibold">{a.avg_latency_ms ?? '—'}{a.avg_latency_ms !== null && ' ms'}</dd></div>
              <div><dt className="text-slate-500">p95 latency</dt><dd className="text-xl font-semibold">{a.p95_latency_ms ?? '—'}{a.p95_latency_ms !== null && ' ms'}</dd></div>
              <div><dt className="text-slate-500">Tokens in / out</dt><dd className="text-xl font-semibold">{a.input_tokens} / {a.output_tokens}</dd></div>
            </dl>)}</QueryBoundary></Card>
        <Card className="p-5"><h2 className="mb-3 font-medium">System</h2>
          <QueryBoundary query={status} rows={2}>{(s) => (
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
              {([['Environment', s.environment], ['AI provider', s.ai_provider], ['Chat model', s.chat_model], ['Embedding model', s.embedding_model], ['pgvector', s.pgvector ?? 'missing'], ['Tracing (Langfuse)', s.langfuse ? 'on' : 'off'], ['Email (SMTP)', s.smtp ? 'configured' : 'outbox file'], ['Reranker', s.reranker]] as const).map(([k, v]) => <div key={k}><dt className="text-slate-500">{k}</dt><dd className="font-medium">{v}</dd></div>)}
            </dl>)}</QueryBoundary></Card>
      </div>
    </>
  )
}

export function Approvals() {
  const qc = useQueryClient()
  const [status, setStatus] = useState('PENDING')
  const [page, setPage] = useState(1)
  const [target, setTarget] = useState<{ approval: Approval; kind: 'approve' | 'reject' } | null>(null)
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const query = useQuery({ queryKey: ['approvals', status, page], refetchInterval: 8000, queryFn: get<Page<Approval>>('/approvals', { status: status || undefined, page, page_size: 10 }) })
  const decide = useMutation({
    mutationFn: async () => target!.kind === 'approve' ? http.post(`/approvals/${target!.approval.id}/approve`) : http.post(`/approvals/${target!.approval.id}/reject`, { reason }),
    onSuccess: () => { setTarget(null); setReason(''); setError(''); void qc.invalidateQueries({ queryKey: ['approvals'] }); void qc.invalidateQueries({ queryKey: ['overview'] }) },
    onError: (e) => setError(errorOf(e).message),
  })
  return (
    <>
      <PageHeader title="Approvals" description="Sensitive actions wait here until you approve or reject them." actions={<Select aria-label="Status" className="w-auto" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }}><option value="PENDING">Pending</option><option value="APPROVED">Approved</option><option value="REJECTED">Rejected</option><option value="EXPIRED">Expired</option><option value="">All</option></Select>} />
      <QueryBoundary query={query}>{(d) => d.items.length === 0 ? <EmptyState title={status === 'PENDING' ? 'No pending approvals' : 'Nothing here'} description="New requests appear automatically." /> : (
        <><div className="space-y-4">{d.items.map((a) => <ApprovalCard key={a.id} approval={a} onApprove={() => { setError(''); setTarget({ approval: a, kind: 'approve' }) }} onReject={() => { setError(''); setTarget({ approval: a, kind: 'reject' }) }} />)}</div>
          <Pager page={page} pageSize={10} total={d.total} onPage={setPage} /></>)}</QueryBoundary>
      <ConfirmationDialog open={!!target} onOpenChange={(o) => { if (!o) { setTarget(null); setError('') } }} loading={decide.isPending} danger={target?.kind === 'reject'}
        title={target?.kind === 'approve' ? `Approve ${target.approval.number}?` : `Reject ${target?.approval.number}?`}
        description={target?.kind === 'approve' ? 'The action runs once, immediately, and the customer is told the result.' : 'The customer is told it was not approved, with your reason.'}
        confirmLabel={target?.kind === 'approve' ? 'Approve' : 'Reject'} onConfirm={() => { if (target?.kind === 'reject' && reason.trim().length < 3) { setError('Give a reason of at least 3 characters.'); return } decide.mutate() }}>
        {target?.kind === 'reject' && <Field label="Reason shown to the customer" htmlFor="reason"><Textarea id="reason" rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>}
        {error && <p role="alert" className="mt-2 text-sm text-red-600">{error}</p>}
      </ConfirmationDialog>
    </>
  )
}

export function Knowledge({ readOnly }: { readOnly?: boolean }) {
  const qc = useQueryClient()
  const [error, setError] = useState('')
  const [deleting, setDeleting] = useState<Doc | null>(null)
  const [preview, setPreview] = useState('')
  const [hits, setHits] = useState<{ chunk_id: string; title: string; page: number | null; score: number; snippet: string }[] | null>(null)
  const query = useQuery({
    queryKey: ['documents'], queryFn: get<Page<Doc>>('/knowledge/documents', { page_size: 100, sort: '-created_at' }),
    refetchInterval: (q) => (q.state.data?.items.some((d) => d.status === 'PENDING' || d.status === 'PROCESSING') ? 2000 : 15000),
  })
  const refresh = () => qc.invalidateQueries({ queryKey: ['documents'] })
  const upload = useMutation({
    mutationFn: async (file: File) => { const form = new FormData(); form.append('file', file); return http.post('/knowledge/documents', form) },
    onSuccess: () => { setError(''); void refresh() }, onError: (e) => setError(errorOf(e).message),
  })
  const reindex = useMutation({ mutationFn: async (id: string) => http.post(`/knowledge/documents/${id}/reindex`), onSuccess: () => void refresh() })
  const remove = useMutation({ mutationFn: async (id: string) => http.delete(`/knowledge/documents/${id}`), onSuccess: () => { setDeleting(null); void refresh() } })
  return (
    <>
      <PageHeader title="Knowledge base" description="Documents the assistant may quote. Answers always cite the passage used." />
      {!readOnly && <div className="mb-6"><FileUploader uploading={upload.isPending} error={error} onFile={(f) => upload.mutate(f)} /></div>}
      <QueryBoundary query={query}>{(d) => d.items.length === 0 ? <EmptyState title="No documents yet" description={readOnly ? 'An administrator can upload documents.' : 'Upload a policy or help article to get started.'} /> : (
        <DataTable rows={d.items} rowKey={(x) => x.id} columns={[
          { header: 'Title', cell: (x) => <div><div className="font-medium">{x.title}</div><div className="text-xs text-slate-500">{x.filename}</div></div> },
          { header: 'Status', cell: (x) => <div><StatusBadge value={x.status} />{x.error && <div className="mt-1 text-xs text-red-600">{x.error}</div>}</div> },
          { header: 'Chunks', cell: (x) => x.chunk_count }, { header: 'Size', cell: (x) => `${Math.max(1, Math.round(x.size_bytes / 1024))} KB` }, { header: 'Added', cell: (x) => fmtDate(x.created_at) },
          ...(readOnly ? [] : [{ header: '', className: 'text-right', cell: (x: Doc) => <div className="flex justify-end gap-2"><Button variant="ghost" onClick={() => reindex.mutate(x.id)}>Re-index</Button><Button variant="ghost" onClick={() => setDeleting(x)}>Delete</Button></div> }]),
        ]} />)}</QueryBoundary>
      <h2 className="mb-2 mt-8 font-medium">Try a search</h2>
      <form className="flex gap-2" onSubmit={async (e) => { e.preventDefault(); if (preview.trim()) setHits((await http.post('/knowledge/search', { query: preview })).data) }}>
        <Input aria-label="Search query" placeholder="e.g. how long do refunds take?" value={preview} onChange={(e) => setPreview(e.target.value)} /><Button type="submit" variant="secondary">Search</Button>
      </form>
      {hits && (hits.length === 0 ? <p className="mt-3 text-sm text-slate-500">No passage is relevant enough. The assistant would offer a human instead.</p> : <ul className="mt-3 space-y-2">{hits.map((h) => <li key={h.chunk_id}><Card className="p-3 text-sm"><div className="mb-1 flex justify-between text-xs text-slate-500"><span>{h.title}{h.page ? `, p. ${h.page}` : ''}</span><span>score {h.score}</span></div>{h.snippet}</Card></li>)}</ul>)}
      <ConfirmationDialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)} danger title={`Delete “${deleting?.title}”?`} description="The file and all its passages are removed. The assistant can no longer cite it." confirmLabel="Delete" loading={remove.isPending} onConfirm={() => deleting && remove.mutate(deleting.id)} />
    </>
  )
}

export function AgentActivity() {
  const [page, setPage] = useState(1)
  const [kind, setKind] = useState('')
  const [status, setStatus] = useState('')
  const query = useQuery({ queryKey: ['events', page, kind, status], refetchInterval: 10000, queryFn: get<Page<AgentEvent>>('/agent-events', { page, page_size: 15, kind: kind || undefined, status: status || undefined }) })
  return (
    <>
      <PageHeader title="Agent activity" description="Every run and tool call. Message text is never stored here." actions={<div className="flex gap-2">
        <Select aria-label="Kind" className="w-auto" value={kind} onChange={(e) => { setKind(e.target.value); setPage(1) }}><option value="">All kinds</option><option value="run">Runs</option><option value="tool">Tools</option><option value="retrieval">Retrieval</option></Select>
        <Select aria-label="Result" className="w-auto" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }}><option value="">Any result</option>{['ok', 'denied', 'fallback', 'error'].map((s) => <option key={s}>{s}</option>)}</Select></div>} />
      <QueryBoundary query={query}>{(d) => d.items.length === 0 ? <EmptyState title="No activity yet" /> : (
        <><DataTable rows={d.items} rowKey={(e) => e.id} columns={[
          { header: 'Time', cell: (e) => fmtDate(e.created_at) }, { header: 'Kind', cell: (e) => e.kind }, { header: 'Name', cell: (e) => e.name },
          { header: 'Result', cell: (e) => <StatusBadge value={e.status} /> }, { header: 'Latency', cell: (e) => `${e.latency_ms} ms` },
          { header: 'Details', cell: (e) => <code className="text-xs text-slate-500">{JSON.stringify(e.data)}</code> }]} />
          <Pager page={page} pageSize={15} total={d.total} onPage={setPage} /></>)}</QueryBoundary>
    </>
  )
}

const staffSchema = z.object({ full_name: z.string().trim().min(1, 'Enter a name'), email: z.string().email('Enter a valid email'), password: z.string().min(10, 'At least 10 characters'), role: z.enum(['SUPPORT_AGENT', 'ADMIN']) })

export function AdminSettings() {
  const qc = useQueryClient()
  const { user } = useAuth()
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')
  const [auditPage, setAuditPage] = useState(1)
  const settings = useQuery({ queryKey: ['settings'], queryFn: get<Settings>('/settings') })
  const team = useQuery({ queryKey: ['staff'], queryFn: get<Staff[]>('/users/staff') })
  const audit = useQuery({ queryKey: ['audit', auditPage], queryFn: get<Page<AuditLog>>('/audit-logs', { page: auditPage, page_size: 10 }) })
  const staffForm = useForm({ resolver: zodResolver(staffSchema), defaultValues: { full_name: '', email: '', password: '', role: 'SUPPORT_AGENT' as const } })
  const toggle = useMutation({ mutationFn: async (s: Staff) => http.patch(`/users/${s.id}`, { is_active: !s.is_active }), onSuccess: () => void qc.invalidateQueries({ queryKey: ['staff'] }), onError: (e) => setError(errorOf(e).message) })
  return (
    <>
      <PageHeader title="Settings" />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5"><h2 className="mb-3 font-medium">Policy</h2>
          <QueryBoundary query={settings} rows={2}>{(s) => (
            <form className="space-y-4" onSubmit={async (e) => {
              e.preventDefault(); setSaved(false); setError('')
              const f = new FormData(e.currentTarget)
              try { await http.patch('/settings', { refund_window_days: Number(f.get('refund')), approval_expiry_hours: Number(f.get('expiry')) }); await qc.invalidateQueries({ queryKey: ['settings'] }); setSaved(true) } catch (err) { setError(errorOf(err).message) }
            }}>
              <Field label="Refund window (days after delivery)" htmlFor="refund"><Input id="refund" name="refund" type="number" min={0} max={365} defaultValue={s.refund_window_days} /></Field>
              <Field label="Approval requests expire after (hours)" htmlFor="expiry"><Input id="expiry" name="expiry" type="number" min={1} max={720} defaultValue={s.approval_expiry_hours} /></Field>
              {saved && <p role="status" className="text-sm text-emerald-700">Saved.</p>}
              <Button type="submit">Save</Button>
            </form>)}</QueryBoundary></Card>
        <Card className="p-5"><h2 className="mb-3 font-medium">Team</h2>
          <QueryBoundary query={team} rows={2}>{(list) => <ul className="mb-4 divide-y divide-slate-100 text-sm">{list.map((s) => (
            <li key={s.id} className="flex items-center justify-between py-2"><div><div className="font-medium">{s.full_name}</div><div className="text-xs text-slate-500">{s.email} · {s.role.replace('_', ' ').toLowerCase()}</div></div>
              {s.id !== user?.id && <Button variant="ghost" onClick={() => toggle.mutate(s)}>{s.is_active ? 'Deactivate' : 'Activate'}</Button>}</li>))}</ul>}</QueryBoundary>
          <form className="space-y-3 border-t border-slate-200 pt-4" noValidate onSubmit={staffForm.handleSubmit(async (v) => {
            setError('')
            try { await http.post('/users/staff', v); staffForm.reset(); await qc.invalidateQueries({ queryKey: ['staff'] }) } catch (e) { setError(errorOf(e).message) }
          })}>
            <h3 className="text-sm font-medium">Add team member</h3>
            <Field label="Name" htmlFor="s_name" error={staffForm.formState.errors.full_name?.message}><Input id="s_name" {...staffForm.register('full_name')} /></Field>
            <Field label="Email" htmlFor="s_email" error={staffForm.formState.errors.email?.message}><Input id="s_email" type="email" {...staffForm.register('email')} /></Field>
            <Field label="Temporary password" htmlFor="s_pw" error={staffForm.formState.errors.password?.message}><Input id="s_pw" type="password" autoComplete="new-password" {...staffForm.register('password')} /></Field>
            <Field label="Role" htmlFor="s_role"><Select id="s_role" {...staffForm.register('role')}><option value="SUPPORT_AGENT">Support agent</option><option value="ADMIN">Administrator</option></Select></Field>
            <Button type="submit" loading={staffForm.formState.isSubmitting}>Add</Button>
          </form></Card>
      </div>
      {error && <p role="alert" className="mt-4 text-sm text-red-600">{error}</p>}
      <h2 className="mb-2 mt-8 font-medium">Audit log</h2>
      <QueryBoundary query={audit}>{(d) => d.items.length === 0 ? <EmptyState title="No entries" /> : (
        <><DataTable rows={d.items} rowKey={(a) => a.id} columns={[{ header: 'Time', cell: (a) => fmtDate(a.created_at) }, { header: 'Action', cell: (a) => <code className="text-xs">{a.action}</code> }, { header: 'Entity', cell: (a) => `${a.entity_type} ${a.entity_id.slice(0, 8)}` }]} />
          <Pager page={auditPage} pageSize={10} total={d.total} onPage={setAuditPage} /></>)}</QueryBoundary>
    </>
  )
}
