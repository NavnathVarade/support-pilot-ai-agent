import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { QueryBoundary } from '@/components/app/QueryBoundary'
import { Card, DataTable, EmptyState, Input, MetricCard, PageHeader, Pager, Select, StatusBadge } from '@/components/ui'
import { http } from '@/lib/api'
import { fmtDate } from '@/lib/utils'
import type { Conversation, Customer, CustomerDetail, Page } from '@/lib/types'
import { Thread } from './Thread'
import { TicketList } from './TicketPages'

export function Customers() {
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const query = useQuery({ queryKey: ['customers', page, q], queryFn: async () => (await http.get<Page<Customer>>('/customers', { params: { page, page_size: 10, q: q || undefined } })).data })
  return (
    <>
      <PageHeader title="Customers" actions={<Input aria-label="Search customers" placeholder="Search name, email or company" className="w-72" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} />} />
      <QueryBoundary query={query}>{(d) => d.items.length === 0 ? <EmptyState title="No customers found" /> : (
        <><DataTable rows={d.items} rowKey={(c) => c.id} onRowClick={(c) => navigate(`/staff/customers/${c.id}`)} columns={[
          { header: 'Name', cell: (c) => <span className="font-medium">{c.full_name}</span> }, { header: 'Email', cell: (c) => c.email },
          { header: 'Company', cell: (c) => c.company ?? '—' }, { header: 'Joined', cell: (c) => fmtDate(c.created_at) },
        ]} /><Pager page={page} pageSize={10} total={d.total} onPage={setPage} /></>)}</QueryBoundary>
    </>
  )
}

export function CustomerDetailPage() {
  const { id = '' } = useParams()
  const customer = useQuery({ queryKey: ['customer', id], queryFn: async () => (await http.get<CustomerDetail>(`/customers/${id}`)).data })
  const conversations = useQuery({ queryKey: ['conversations', 'customer', id], queryFn: async () => (await http.get<Page<Conversation>>('/conversations', { params: { customer_id: id, page_size: 10 } })).data })
  return (
    <QueryBoundary query={customer}>{(c) => (
      <>
        <PageHeader title={c.full_name} description={`${c.email}${c.phone ? ' · ' + c.phone : ''}${c.company ? ' · ' + c.company : ''}`} />
        <div className="mb-6 grid gap-4 sm:grid-cols-3"><MetricCard label="Orders" value={c.orders.length} /><MetricCard label="Tickets" value={c.ticket_count} /><MetricCard label="Conversations" value={c.conversation_count} /></div>
        <h2 className="mb-2 font-medium">Orders</h2>
        {c.orders.length === 0 ? <EmptyState title="No orders" /> : <DataTable rows={c.orders} rowKey={(o) => o.id} columns={[
          { header: 'Order', cell: (o) => o.number }, { header: 'Items', cell: (o) => o.items.map((i) => i.product_name).join(', ') },
          { header: 'Total', cell: (o) => `${o.total} ${o.currency}` }, { header: 'Status', cell: (o) => <StatusBadge value={o.status} /> }]} />}
        <h2 className="mb-2 mt-8 font-medium">Conversations</h2>
        <QueryBoundary query={conversations} rows={2}>{(d) => d.items.length === 0 ? <EmptyState title="No conversations" /> : <div className="space-y-2">{d.items.map((x) => (
          <Link key={x.id} to={`/staff/conversations/${x.id}`}><Card className="mb-2 flex items-center justify-between p-4 hover:border-brand-500"><span>{x.title}</span><StatusBadge value={x.status} /></Card></Link>))}</div>}</QueryBoundary>
        <h2 className="mb-2 mt-8 font-medium">Tickets</h2>
        <TicketList base="/staff/tickets" staff />
      </>)}</QueryBoundary>
  )
}

export function Conversations() {
  const navigate = useNavigate()
  const [status, setStatus] = useState('HANDOFF')
  const [page, setPage] = useState(1)
  const query = useQuery({ queryKey: ['conversations', 'staff', status, page], refetchInterval: 8000, queryFn: async () => (await http.get<Page<Conversation>>('/conversations', { params: { status: status || undefined, page, page_size: 10 } })).data })
  return (
    <>
      <PageHeader title="Conversations" description="Customers waiting for a person appear under Handoff." actions={<Select aria-label="Status" className="w-auto" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }}><option value="HANDOFF">Handoff</option><option value="ACTIVE">Assistant active</option><option value="CLOSED">Closed</option><option value="">All</option></Select>} />
      <QueryBoundary query={query}>{(d) => d.items.length === 0 ? <EmptyState title="Nothing here" description="No conversations match this filter." /> : (
        <><DataTable rows={d.items} rowKey={(c) => c.id} onRowClick={(c) => navigate(`/staff/conversations/${c.id}`)} columns={[
          { header: 'Customer', cell: (c) => <span className="font-medium">{c.customer_name}</span> }, { header: 'Topic', cell: (c) => c.title },
          { header: 'Status', cell: (c) => <StatusBadge value={c.status} /> }, { header: 'Updated', cell: (c) => fmtDate(c.updated_at) }]} />
          <Pager page={page} pageSize={10} total={d.total} onPage={setPage} /></>)}</QueryBoundary>
    </>
  )
}

export function ConversationPage() {
  const { id = '' } = useParams()
  return (<><PageHeader title="Conversation" /><Thread key={id} id={id} staff /></>)
}
