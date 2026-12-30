import { BarChart3, BookOpen, ClipboardCheck, Headset, LayoutDashboard, LogOut, Menu, MessageSquare, Package, Settings, Ticket, User, Users, X, Activity } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Navigate, NavLink, Outlet, useLocation } from 'react-router-dom'
import { LoadingSkeleton } from '@/components/ui'
import { useAuth } from '@/features/auth'
import { cn } from '@/lib/utils'
import type { Role } from '@/lib/types'

interface NavItem { to: string; label: string; icon: ReactNode; end?: boolean }
const icon = 'size-4'
const NAV: Record<Role, NavItem[]> = {
  CUSTOMER: [
    { to: '/app', label: 'Dashboard', icon: <LayoutDashboard className={icon} />, end: true },
    { to: '/app/chat', label: 'Assistant', icon: <MessageSquare className={icon} /> },
    { to: '/app/orders', label: 'Orders', icon: <Package className={icon} /> },
    { to: '/app/tickets', label: 'Tickets', icon: <Ticket className={icon} /> },
    { to: '/app/profile', label: 'Profile', icon: <User className={icon} /> },
  ],
  SUPPORT_AGENT: [
    { to: '/staff/tickets', label: 'Ticket queue', icon: <Ticket className={icon} /> },
    { to: '/staff/conversations', label: 'Conversations', icon: <Headset className={icon} /> },
    { to: '/staff/customers', label: 'Customers', icon: <Users className={icon} /> },
    { to: '/staff/knowledge', label: 'Knowledge', icon: <BookOpen className={icon} /> },
  ],
  ADMIN: [
    { to: '/admin', label: 'Dashboard', icon: <BarChart3 className={icon} />, end: true },
    { to: '/admin/approvals', label: 'Approvals', icon: <ClipboardCheck className={icon} /> },
    { to: '/staff/tickets', label: 'Tickets', icon: <Ticket className={icon} /> },
    { to: '/staff/conversations', label: 'Conversations', icon: <Headset className={icon} /> },
    { to: '/staff/customers', label: 'Customers', icon: <Users className={icon} /> },
    { to: '/admin/knowledge', label: 'Knowledge base', icon: <BookOpen className={icon} /> },
    { to: '/admin/activity', label: 'Agent activity', icon: <Activity className={icon} /> },
    { to: '/admin/settings', label: 'Settings', icon: <Settings className={icon} /> },
  ],
}

export function Shell() {
  const { user, loading, logout } = useAuth()
  const location = useLocation()
  const [open, setOpen] = useState(false)
  if (loading) return <div className="p-8"><LoadingSkeleton /></div>
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  const links = NAV[user.role].map((item) => (
    <NavLink key={item.to} to={item.to} end={item.end} onClick={() => setOpen(false)}
      className={({ isActive }) => cn('flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium', isActive ? 'bg-brand-50 text-brand-700' : 'text-slate-600 hover:bg-slate-100')}>
      {item.icon}{item.label}
    </NavLink>
  ))
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[16rem_1fr]">
      <aside className={cn('fixed inset-y-0 left-0 z-30 w-64 border-r border-slate-200 bg-white p-4 transition-transform lg:static lg:translate-x-0', open ? 'translate-x-0' : '-translate-x-full')}>
        <div className="mb-6 flex items-center gap-2 px-2">
          <div className="grid size-8 place-items-center rounded-lg bg-brand-600 text-sm font-bold text-white">SP</div>
          <div><div className="text-sm font-semibold leading-tight">SupportPilot</div><div className="text-xs text-slate-500">{user.tenant_name}</div></div>
        </div>
        <nav aria-label="Main" className="space-y-1">{links}</nav>
      </aside>
      {open && <button aria-label="Close menu" className="fixed inset-0 z-20 bg-slate-900/30 lg:hidden" onClick={() => setOpen(false)} />}
      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-10 flex h-14 items-center justify-between border-b border-slate-200 bg-white/90 px-4 backdrop-blur">
          <button className="rounded-lg p-2 hover:bg-slate-100 lg:hidden" aria-label="Open menu" onClick={() => setOpen((v) => !v)}>{open ? <X className="size-5" /> : <Menu className="size-5" />}</button>
          <div className="hidden lg:block" />
          <div className="flex items-center gap-3 text-sm">
            <div className="text-right"><div className="font-medium leading-tight">{user.full_name}</div><div className="text-xs text-slate-500">{user.role.replace('_', ' ').toLowerCase()}</div></div>
            <button onClick={() => void logout()} className="flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-slate-700 hover:bg-slate-50"><LogOut className="size-4" />Sign out</button>
          </div>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 p-4 sm:p-6"><Outlet /></main>
      </div>
    </div>
  )
}
