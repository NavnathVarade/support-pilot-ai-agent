import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import MockAdapter from 'axios-mock-adapter'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AppRoutes } from '@/App'
import { ApprovalCard, FileUploader } from '@/components/app/Cards'
import { ChatMessage, SourceCitation } from '@/components/app/Chat'
import { DataTable, EmptyState, ErrorState, StatusBadge } from '@/components/ui'
import { http, streamMessage } from '@/lib/api'
import type { Approval, Me } from '@/lib/types'
import { renderApp } from './utils'

const customer: Me = { id: 'u1', email: 'priya@acme.example.com', full_name: 'Priya Sharma', role: 'CUSTOMER', phone: null, company: null, tenant_name: 'Acme' }
let mock: MockAdapter

beforeEach(() => { mock = new MockAdapter(http) })

describe('authentication screens', () => {
  it('validates the login form before calling the API', async () => {
    mock.onGet('/auth/me').reply(401)
    renderApp(<AppRoutes />, '/login')
    await userEvent.click(await screen.findByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Enter your email')).toBeInTheDocument()
    expect(screen.getByText('Enter your password')).toBeInTheDocument()
    expect(mock.history.post).toHaveLength(0)
  })

  it('shows the server error for wrong credentials', async () => {
    mock.onGet('/auth/me').reply(401)
    mock.onPost('/auth/login').reply(401, { error: { code: 'unauthorized', message: 'Incorrect email or password.' } })
    renderApp(<AppRoutes />, '/login')
    await userEvent.type(await screen.findByLabelText('Email'), 'a@b.co')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect email or password.')
  })

  it('signs in and lands on the role home', async () => {
    mock.onGet('/auth/me').reply(401)
    mock.onPost('/auth/login').reply(200, { user: customer, csrf_token: 'x' })
    mock.onGet().reply(200, { items: [], total: 0, page: 1, page_size: 3 })
    renderApp(<AppRoutes />, '/login')
    await userEvent.type(await screen.findByLabelText('Email'), 'priya@acme.example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'DemoPass123!')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Hello, Priya')).toBeInTheDocument()
  })

  it('enforces password strength on registration', async () => {
    mock.onGet('/auth/me').reply(401)
    renderApp(<AppRoutes />, '/register')
    await userEvent.type(await screen.findByLabelText('Full name'), 'Pat')
    await userEvent.type(screen.getByLabelText('Email'), 'pat@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'weak')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('At least 10 characters')).toBeInTheDocument()
  })
})

describe('route protection', () => {
  it('redirects anonymous users to login', async () => {
    mock.onGet('/auth/me').reply(401)
    renderApp(<AppRoutes />, '/admin')
    expect(await screen.findByText('Welcome back')).toBeInTheDocument()
  })

  it('keeps customers out of admin pages and shows only their navigation', async () => {
    mock.onGet('/auth/me').reply(200, customer)
    mock.onGet().reply(200, { items: [], total: 0, page: 1, page_size: 3 })
    renderApp(<AppRoutes />, '/admin/approvals')
    expect(await screen.findByText('Hello, Priya')).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: 'Main' })
    expect(within(nav).queryByText('Approvals')).not.toBeInTheDocument()
    expect(within(nav).getByText('Assistant')).toBeInTheDocument()
  })

  it('shows admin navigation to administrators', async () => {
    mock.onGet('/auth/me').reply(200, { ...customer, role: 'ADMIN' })
    mock.onGet().reply(200, {})
    renderApp(<AppRoutes />, '/admin')
    expect(within(await screen.findByRole('navigation', { name: 'Main' })).getByText('Approvals')).toBeInTheDocument()
  })
})

describe('page states', () => {
  it('shows a loading skeleton, then an error with retry', async () => {
    mock.onGet('/auth/me').reply(200, customer)
    mock.onGet('/orders').reply(500, { error: { code: 'internal_error', message: 'Something went wrong.' } })
    renderApp(<AppRoutes />, '/app/orders')
    expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong.')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('shows the empty state', async () => {
    mock.onGet('/auth/me').reply(200, customer)
    mock.onGet('/orders').reply(200, { items: [], total: 0, page: 1, page_size: 10 })
    renderApp(<AppRoutes />, '/app/orders')
    expect(await screen.findByText('No orders found')).toBeInTheDocument()
  })
})

describe('components', () => {
  it('renders citations that expand to the source passage', async () => {
    render_(<ChatMessage message={{ role: 'ASSISTANT', content: 'Refunds take 5 days [1]', citations: [{ index: 1, document_id: 'd', chunk_id: 'c', title: 'Refund policy', page: 2, score: 0.8, snippet: 'Approved refunds are returned' }] }} />)
    await userEvent.click(screen.getByRole('button', { name: /Refund policy, p\. 2/ }))
    expect(screen.getByText(/Approved refunds are returned/)).toBeInTheDocument()
  })

  it('only offers approve and reject on pending approvals', () => {
    const a: Approval = { id: '1', number: 'APR-1001', action: 'REFUND', target: 'ORD-1001', payload: { order_number: 'ORD-1001', amount: '89.00', currency: 'USD' }, status: 'PENDING', customer_id: 'c', customer_name: 'Priya', conversation_id: 'x', approver_name: null, decided_at: null, rejection_reason: null, expires_at: '2030-01-01T00:00:00Z', executed_at: null, completed_at: null, result: null, created_at: '2030-01-01T00:00:00Z' }
    const { rerender } = render_(<ApprovalCard approval={a} />)
    expect(screen.getByRole('button', { name: 'Approve' })).toBeInTheDocument()
    rerender(<ApprovalCard approval={{ ...a, status: 'APPROVED', result: 'done' }} />)
    expect(screen.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument()
  })

  it('passes the chosen file to the uploader callback', async () => {
    const onFile = vi.fn()
    render_(<FileUploader onFile={onFile} />)
    const file = new File(['hello'], 'a.txt', { type: 'text/plain' })
    await userEvent.upload(screen.getByLabelText('Upload document'), file)
    expect(onFile).toHaveBeenCalledWith(file)
  })

  it('renders table, badge, empty and error primitives', () => {
    render_(<><DataTable rows={[{ id: 'a', n: 'One' }]} rowKey={(r) => r.id} columns={[{ header: 'Name', cell: (r) => r.n }]} /><StatusBadge value="IN_PROGRESS" /><EmptyState title="Nothing" /><ErrorState message="Broke" /></>)
    expect(screen.getByRole('columnheader', { name: 'Name' })).toBeInTheDocument()
    expect(screen.getByText('In progress')).toBeInTheDocument()
    expect(screen.getByText('Nothing')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Broke')
  })

  it('SourceCitation is keyboard accessible', async () => {
    render_(<SourceCitation citation={{ index: 1, document_id: 'd', chunk_id: 'c', title: 'T', page: null, score: 1, snippet: 'Body' }} />)
    const button = screen.getByRole('button')
    expect(button).toHaveAttribute('aria-expanded', 'false')
    button.focus(); await userEvent.keyboard('{Enter}')
    expect(button).toHaveAttribute('aria-expanded', 'true')
  })
})

describe('chat streaming client', () => {
  it('parses server-sent events into handler calls', async () => {
    const sse = 'event: accepted\ndata: {"id":"m1"}\n\nevent: status\ndata: {"label":"Searching"}\n\nevent: token\ndata: {"text":"Hi "}\n\nevent: token\ndata: {"text":"there"}\n\nevent: message\ndata: {"id":"m2","content":"Hi there"}\n\nevent: done\ndata: {}\n\n'
    vi.stubGlobal('fetch', vi.fn(async () => new Response(sse, { headers: { 'Content-Type': 'text/event-stream' } })))
    const tokens: string[] = []; const statuses: string[] = []; let final: unknown
    await streamMessage('c1', 'hello', 'k', { onToken: (t) => tokens.push(t), onStatus: (s) => statuses.push(s), onMessage: (m) => { final = m } })
    expect(tokens.join('')).toBe('Hi there'); expect(statuses).toEqual(['Searching']); expect(final).toMatchObject({ id: 'm2' })
    const init = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0]![1] as RequestInit
    expect((init.headers as Record<string, string>).Accept).toBe('text/event-stream')
    expect(init.credentials).toBe('include')
  })

  it('surfaces HTTP errors', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ error: { message: 'Too many requests.' } }), { status: 429 })))
    await expect(streamMessage('c1', 'x', 'k', {})).rejects.toThrow('Too many requests.')
  })
})

import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
function render_(ui: ReactElement) { return render(ui) }
