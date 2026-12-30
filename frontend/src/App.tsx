import type { ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { Shell } from '@/components/app/Shell'
import { LoadingSkeleton } from '@/components/ui'
import { homeFor, useAuth } from '@/features/auth'
import type { Role } from '@/lib/types'
import { AdminDashboard, AdminSettings, AgentActivity, Approvals, Knowledge } from '@/pages/AdminPages'
import { ForgotPassword, Login, Register, ResetPassword } from '@/pages/AuthPages'
import { ChatPage, CustomerDashboard, CustomerTickets, OrdersPage, Profile } from '@/pages/CustomerPages'
import { ConversationPage, Conversations, CustomerDetailPage, Customers } from '@/pages/StaffPages'
import { StaffTickets, TicketDetailPage } from '@/pages/TicketPages'

/** Client-side guard for navigation only; every API call is authorized again on the server. */
export function Protected({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <div className="p-8"><LoadingSkeleton /></div>
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (!roles.includes(user.role)) return <Navigate to={homeFor(user.role)} replace />
  return <>{children}</>
}

function Root() {
  const { user, loading } = useAuth()
  if (loading) return <div className="p-8"><LoadingSkeleton /></div>
  return <Navigate to={user ? homeFor(user.role) : '/login'} replace />
}

const STAFF: Role[] = ['SUPPORT_AGENT', 'ADMIN']

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Root />} />
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route element={<Shell />}>
        <Route path="/app" element={<Protected roles={['CUSTOMER']}><CustomerDashboard /></Protected>} />
        <Route path="/app/chat/:id?" element={<Protected roles={['CUSTOMER']}><ChatPage /></Protected>} />
        <Route path="/app/orders" element={<Protected roles={['CUSTOMER']}><OrdersPage /></Protected>} />
        <Route path="/app/tickets" element={<Protected roles={['CUSTOMER']}><CustomerTickets /></Protected>} />
        <Route path="/app/tickets/:id" element={<Protected roles={['CUSTOMER']}><TicketDetailPage /></Protected>} />
        <Route path="/app/profile" element={<Protected roles={['CUSTOMER']}><Profile /></Protected>} />
        <Route path="/staff/tickets" element={<Protected roles={STAFF}><StaffTickets /></Protected>} />
        <Route path="/staff/tickets/:id" element={<Protected roles={STAFF}><TicketDetailPage staff /></Protected>} />
        <Route path="/staff/conversations" element={<Protected roles={STAFF}><Conversations /></Protected>} />
        <Route path="/staff/conversations/:id" element={<Protected roles={STAFF}><ConversationPage /></Protected>} />
        <Route path="/staff/customers" element={<Protected roles={STAFF}><Customers /></Protected>} />
        <Route path="/staff/customers/:id" element={<Protected roles={STAFF}><CustomerDetailPage /></Protected>} />
        <Route path="/staff/knowledge" element={<Protected roles={STAFF}><Knowledge readOnly /></Protected>} />
        <Route path="/admin" element={<Protected roles={['ADMIN']}><AdminDashboard /></Protected>} />
        <Route path="/admin/approvals" element={<Protected roles={['ADMIN']}><Approvals /></Protected>} />
        <Route path="/admin/knowledge" element={<Protected roles={['ADMIN']}><Knowledge /></Protected>} />
        <Route path="/admin/activity" element={<Protected roles={['ADMIN']}><AgentActivity /></Protected>} />
        <Route path="/admin/settings" element={<Protected roles={['ADMIN']}><AdminSettings /></Protected>} />
      </Route>
      <Route path="*" element={<div className="grid min-h-screen place-items-center text-slate-600">Page not found</div>} />
    </Routes>
  )
}

export default function App() {
  return <BrowserRouter><AppRoutes /></BrowserRouter>
}
