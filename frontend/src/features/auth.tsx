import { useQuery, useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, type ReactNode } from 'react'
import { http, setSessionLostHandler } from '@/lib/api'
import type { Me, Role } from '@/lib/types'

interface AuthValue {
  user: Me | null
  loading: boolean
  login: (email: string, password: string) => Promise<Me>
  register: (body: { email: string; password: string; full_name: string }) => Promise<Me>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient()
  // Forget every cached server response (it belongs to the previous user) but keep the auth query itself.
  const dropData = useCallback(() => qc.removeQueries({ predicate: (q) => q.queryKey[0] !== 'me' }), [qc])
  const { data, isPending } = useQuery({
    queryKey: ['me'],
    queryFn: async () => {
      try { return (await http.get<Me>('/auth/me')).data } catch { return null }
    },
    staleTime: Infinity,
    retry: false,
  })

  useEffect(() => {
    setSessionLostHandler(() => { dropData(); qc.setQueryData(['me'], null) })
  }, [qc, dropData])

  const login = useCallback(async (email: string, password: string) => {
    const { data: session } = await http.post<{ user: Me }>('/auth/login', { email, password })
    dropData(); qc.setQueryData(['me'], session.user)
    return session.user
  }, [qc, dropData])
  const register = useCallback(async (body: { email: string; password: string; full_name: string }) => {
    const { data: session } = await http.post<{ user: Me }>('/auth/register', body)
    dropData(); qc.setQueryData(['me'], session.user)
    return session.user
  }, [qc, dropData])
  const logout = useCallback(async () => {
    try { await http.post('/auth/logout') } finally { dropData(); qc.setQueryData(['me'], null) }
  }, [qc, dropData])

  const value = useMemo(() => ({ user: data ?? null, loading: isPending, login, register, logout }), [data, isPending, login, register, logout])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside AuthProvider')
  return value
}

export const homeFor = (role: Role) => (role === 'ADMIN' ? '/admin' : role === 'SUPPORT_AGENT' ? '/staff/tickets' : '/app')
