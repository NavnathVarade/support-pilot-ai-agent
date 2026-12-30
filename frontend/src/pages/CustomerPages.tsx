import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { z } from 'zod'
import { TicketCard } from '@/components/app/Cards'
import { QueryBoundary } from '@/components/app/QueryBoundary'
import { Button, Card, DataTable, EmptyState, Field, Input, MetricCard, PageHeader, Select, StatusBadge, Textarea } from '@/components/ui'
import { useAuth } from '@/features/auth'
import { errorOf, http } from '@/lib/api'
import { fmtDate } from '@/lib/utils'
import type { Conversation, Me, Order, Page } from '@/lib/types'
import { Thread } from './Thread'
import { TicketList } from './TicketPages'

export function CustomerDashboard() {
  const { user } = useAuth()
  const orders = useQuery({ queryKey: ['orders', 'recent'], queryFn: async () => (await http.get<Page<Order>>('/orders?page_size=3')).data })
  const tickets = useQuery({ queryKey: ['tickets', 'recent'], queryFn: async () => (await http.get<Page<import('@/lib/types').Ticket>>('/tickets?page_size=3&sort=-updated_at')).data })
  return (
    <>
      <PageHeader title={`Hello, ${user?.full_name.split(' ')[0]}`} description="Here is what is happening with your account." actions={<Link to="/app/chat"><Button><Plus className="size-4" />New conversation</Button></Link>} />
      <div className="mb-6 grid gap-4 sm:grid-cols-2">
        <MetricCard label="Orders" value={orders.data?.total ?? '…'} />
        <MetricCard label="Support tickets" value={tickets.data?.total ?? '…'} />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <section><h2 className="mb-3 font-medium">Recent orders</h2>
          <QueryBoundary query={orders} rows={3}>{(d) => d.items.length === 0 ? <EmptyState title="No orders yet" /> : <div className="space-y-2">{d.items.map((o) => (
            <Card key={o.id} className="flex items-center justify-between p-4"><div><div className="font-medium">{o.number}</div><div className="text-xs text-slate-500">{o.items.map((i) => i.product_name).join(', ')}</div></div><StatusBadge value={o.status} /></Card>))}</div>}</QueryBoundary></section>
        <section><h2 className="mb-3 font-medium">Recent tickets</h2>
          <QueryBoundary query={tickets} rows={3}>{(d) => d.items.length === 0 ? <EmptyState title="No tickets" description="Ask the assistant to open one, or create it from the Tickets page." /> : <div className="space-y-2">{d.items.map((t) => <TicketCard key={t.id} ticket={t} to={`/app/tickets/${t.id}`} />)}</div>}</QueryBoundary></section>
      </div>
    </>
  )
}

export function ChatPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const list = useQuery({ queryKey: ['conversations'], queryFn: async () => (await http.get<Page<Conversation>>('/conversations?page_size=50')).data })
  const create = useMutation({
    mutationFn: async () => (await http.post<Conversation>('/conversations', {})).data,
    onSuccess: (c) => { void qc.invalidateQueries({ queryKey: ['conversations'] }); navigate(`/app/chat/${c.id}`) },
  })
  return (
    <>
      <PageHeader title="Assistant" description="Answers come from your company's documents and your own account data." actions={<Button loading={create.isPending} onClick={() => create.mutate()}><Plus className="size-4" />New conversation</Button>} />
      <div className="grid gap-4 lg:grid-cols-[16rem_1fr]">
        <aside aria-label="Conversation history" className="space-y-1">
          <QueryBoundary query={list} rows={3}>{(d) => d.items.length === 0 ? <p className="text-sm text-slate-500">No conversations yet.</p> : <>{d.items.map((c) => (
            <Link key={c.id} to={`/app/chat/${c.id}`} className={`block rounded-lg border px-3 py-2 text-sm ${c.id === id ? 'border-brand-500 bg-brand-50' : 'border-slate-200 bg-white hover:bg-slate-50'}`}>
              <div className="truncate font-medium">{c.title}</div><div className="text-xs text-slate-500">{fmtDate(c.updated_at)}</div></Link>))}</>}</QueryBoundary>
        </aside>
        {id ? <Thread key={id} id={id} /> : <EmptyState title="Start a conversation" description="Ask about shipping, refunds or warranty, check an order, or ask for a person." action={<Button onClick={() => create.mutate()}>New conversation</Button>} />}
      </div>
    </>
  )
}

export function OrdersPage() {
  const [page, setPage] = useState(1)
  const [status, setStatus] = useState('')
  const query = useQuery({ queryKey: ['orders', page, status], queryFn: async () => (await http.get<Page<Order>>('/orders', { params: { page, page_size: 10, status: status || undefined, sort: '-placed_at' } })).data })
  return (
    <>
      <PageHeader title="Orders" actions={<Select aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }}><option value="">All statuses</option>{['PENDING', 'PROCESSING', 'SHIPPED', 'DELIVERED', 'CANCELLED', 'REFUNDED'].map((s) => <option key={s}>{s}</option>)}</Select>} />
      <QueryBoundary query={query}>{(d) => d.items.length === 0 ? <EmptyState title="No orders found" /> : (
        <>
          <DataTable rows={d.items} rowKey={(o) => o.id} columns={[
            { header: 'Order', cell: (o) => <span className="font-medium">{o.number}</span> },
            { header: 'Items', cell: (o) => o.items.map((i) => `${i.quantity} × ${i.product_name}`).join(', ') },
            { header: 'Placed', cell: (o) => fmtDate(o.placed_at) },
            { header: 'Tracking', cell: (o) => o.tracking_number ?? '—' },
            { header: 'Total', cell: (o) => `${o.total} ${o.currency}` },
            { header: 'Status', cell: (o) => <StatusBadge value={o.status} /> },
          ]} />
          <div className="mt-3 flex justify-between text-sm text-slate-500"><span>{d.total} orders</span><div className="flex gap-2"><Button variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button><Button variant="secondary" disabled={page * 10 >= d.total} onClick={() => setPage(page + 1)}>Next</Button></div></div>
        </>)}</QueryBoundary>
    </>
  )
}

const ticketSchema = z.object({ subject: z.string().trim().min(3, 'Add a short subject').max(200), description: z.string().trim().min(10, 'Describe the problem in a few words').max(4000), priority: z.enum(['LOW', 'MEDIUM', 'HIGH', 'URGENT']) })

export function CustomerTickets() {
  const qc = useQueryClient()
  const [creating, setCreating] = useState(false)
  const [serverError, setServerError] = useState('')
  const form = useForm({ resolver: zodResolver(ticketSchema), defaultValues: { subject: '', description: '', priority: 'MEDIUM' as const } })
  return (
    <>
      <PageHeader title="Support tickets" actions={<Button onClick={() => setCreating((v) => !v)}><Plus className="size-4" />New ticket</Button>} />
      {creating && (
        <Card className="mb-6 p-5">
          <form className="space-y-4" noValidate onSubmit={form.handleSubmit(async (v) => {
            setServerError('')
            try { await http.post('/tickets', v, { headers: { 'Idempotency-Key': crypto.randomUUID() } }); form.reset(); setCreating(false); await qc.invalidateQueries({ queryKey: ['tickets'] }) } catch (e) { setServerError(errorOf(e).message) }
          })}>
            <Field label="Subject" htmlFor="subject" error={form.formState.errors.subject?.message}><Input id="subject" {...form.register('subject')} /></Field>
            <Field label="Description" htmlFor="description" error={form.formState.errors.description?.message}><Textarea id="description" rows={4} {...form.register('description')} /></Field>
            <Field label="Priority" htmlFor="priority"><Select id="priority" {...form.register('priority')}>{['LOW', 'MEDIUM', 'HIGH', 'URGENT'].map((p) => <option key={p}>{p}</option>)}</Select></Field>
            {serverError && <p role="alert" className="text-sm text-red-600">{serverError}</p>}
            <Button type="submit" loading={form.formState.isSubmitting}>Submit ticket</Button>
          </form>
        </Card>
      )}
      <TicketList base="/app/tickets" />
    </>
  )
}

export function Profile() {
  const qc = useQueryClient()
  const { user } = useAuth()
  const [saved, setSaved] = useState(false)
  const [serverError, setServerError] = useState('')
  const form = useForm({
    resolver: zodResolver(z.object({ full_name: z.string().trim().min(1, 'Enter your name').max(200), phone: z.string().max(40), company: z.string().max(200) })),
    defaultValues: { full_name: user?.full_name ?? '', phone: user?.phone ?? '', company: user?.company ?? '' },
  })
  return (
    <>
      <PageHeader title="Profile" description={user?.email} />
      <Card className="max-w-xl p-6">
        <form className="space-y-4" noValidate onSubmit={form.handleSubmit(async (v) => {
          setSaved(false); setServerError('')
          try { const { data } = await http.patch<Me>('/auth/me', v); qc.setQueryData(['me'], data); setSaved(true) } catch (e) { setServerError(errorOf(e).message) }
        })}>
          <Field label="Full name" htmlFor="full_name" error={form.formState.errors.full_name?.message}><Input id="full_name" {...form.register('full_name')} /></Field>
          {user?.role === 'CUSTOMER' && <>
            <Field label="Phone" htmlFor="phone"><Input id="phone" {...form.register('phone')} /></Field>
            <Field label="Company" htmlFor="company"><Input id="company" {...form.register('company')} /></Field></>}
          {serverError && <p role="alert" className="text-sm text-red-600">{serverError}</p>}
          {saved && <p role="status" className="text-sm text-emerald-700">Saved.</p>}
          <Button type="submit" loading={form.formState.isSubmitting}>Save changes</Button>
        </form>
      </Card>
    </>
  )
}
