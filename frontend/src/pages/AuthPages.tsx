import { zodResolver } from '@hookform/resolvers/zod'
import { useState, type ReactNode } from 'react'
import { useForm } from 'react-hook-form'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { z } from 'zod'
import { Button, Card, Field, Input } from '@/components/ui'
import { homeFor, useAuth } from '@/features/auth'
import { errorOf, http } from '@/lib/api'

function AuthLayout({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer: ReactNode }) {
  return (
    <div className="grid min-h-screen place-items-center bg-gradient-to-br from-brand-50 to-slate-100 p-4">
      <div className="w-full max-w-md">
        <div className="mb-6 flex items-center justify-center gap-2"><div className="grid size-9 place-items-center rounded-lg bg-brand-600 font-bold text-white">SP</div><span className="text-lg font-semibold">SupportPilot AI</span></div>
        <Card className="p-6 sm:p-8">
          <h1 className="text-xl font-semibold">{title}</h1><p className="mb-6 mt-1 text-sm text-slate-500">{subtitle}</p>
          {children}
        </Card>
        <p className="mt-4 text-center text-sm text-slate-600">{footer}</p>
      </div>
    </div>
  )
}

const emailField = z.string().min(1, 'Enter your email').email('Enter a valid email address')
const strong = z.string().min(10, 'At least 10 characters').regex(/[a-z]/, 'Add a lowercase letter').regex(/[A-Z]/, 'Add an uppercase letter').regex(/\d/, 'Add a number')

export function Login() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from
  const [serverError, setServerError] = useState('')
  const form = useForm({ resolver: zodResolver(z.object({ email: emailField, password: z.string().min(1, 'Enter your password') })), defaultValues: { email: '', password: '' } })
  if (user) return <Navigate to={from ?? homeFor(user.role)} replace />
  return (
    <AuthLayout title="Welcome back" subtitle="Sign in to your account" footer={<>New here? <Link className="font-medium text-brand-700" to="/register">Create an account</Link></>}>
      <form className="space-y-4" noValidate onSubmit={form.handleSubmit(async (v) => {
        setServerError('')
        try { const me = await login(v.email, v.password); navigate(from ?? homeFor(me.role), { replace: true }) } catch (e) { setServerError(errorOf(e).message) }
      })}>
        <Field label="Email" htmlFor="email" error={form.formState.errors.email?.message}><Input id="email" type="email" autoComplete="email" {...form.register('email')} /></Field>
        <Field label="Password" htmlFor="password" error={form.formState.errors.password?.message}><Input id="password" type="password" autoComplete="current-password" {...form.register('password')} /></Field>
        {serverError && <p role="alert" className="text-sm text-red-600">{serverError}</p>}
        <Button type="submit" className="w-full" loading={form.formState.isSubmitting}>Sign in</Button>
        <div className="text-center text-sm"><Link className="text-brand-700" to="/forgot-password">Forgot password?</Link></div>
      </form>
    </AuthLayout>
  )
}

export function Register() {
  const { user, register } = useAuth()
  const navigate = useNavigate()
  const [serverError, setServerError] = useState('')
  const schema = z.object({ full_name: z.string().trim().min(1, 'Enter your name'), email: emailField, password: strong })
  const form = useForm({ resolver: zodResolver(schema), defaultValues: { full_name: '', email: '', password: '' } })
  if (user) return <Navigate to={homeFor(user.role)} replace />
  return (
    <AuthLayout title="Create your account" subtitle="Get help from our AI assistant any time" footer={<>Already registered? <Link className="font-medium text-brand-700" to="/login">Sign in</Link></>}>
      <form className="space-y-4" noValidate onSubmit={form.handleSubmit(async (v) => {
        setServerError('')
        try { const me = await register(v); navigate(homeFor(me.role), { replace: true }) } catch (e) { setServerError(errorOf(e).message) }
      })}>
        <Field label="Full name" htmlFor="full_name" error={form.formState.errors.full_name?.message}><Input id="full_name" autoComplete="name" {...form.register('full_name')} /></Field>
        <Field label="Email" htmlFor="email" error={form.formState.errors.email?.message}><Input id="email" type="email" autoComplete="email" {...form.register('email')} /></Field>
        <Field label="Password" htmlFor="password" error={form.formState.errors.password?.message}><Input id="password" type="password" autoComplete="new-password" {...form.register('password')} /></Field>
        {serverError && <p role="alert" className="text-sm text-red-600">{serverError}</p>}
        <Button type="submit" className="w-full" loading={form.formState.isSubmitting}>Create account</Button>
      </form>
    </AuthLayout>
  )
}

export function ForgotPassword() {
  const [sent, setSent] = useState(false)
  const [serverError, setServerError] = useState('')
  const form = useForm({ resolver: zodResolver(z.object({ email: emailField })), defaultValues: { email: '' } })
  return (
    <AuthLayout title="Reset your password" subtitle="We'll email you a link that works for 30 minutes" footer={<Link className="font-medium text-brand-700" to="/login">Back to sign in</Link>}>
      {sent ? <p role="status" className="text-sm text-slate-700">If that account exists, a reset link is on its way.</p> : (
        <form className="space-y-4" noValidate onSubmit={form.handleSubmit(async (v) => {
          try { await http.post('/auth/password-reset/request', v); setSent(true) } catch (e) { setServerError(errorOf(e).message) }
        })}>
          <Field label="Email" htmlFor="email" error={form.formState.errors.email?.message}><Input id="email" type="email" autoComplete="email" {...form.register('email')} /></Field>
          {serverError && <p role="alert" className="text-sm text-red-600">{serverError}</p>}
          <Button type="submit" className="w-full" loading={form.formState.isSubmitting}>Send reset link</Button>
        </form>
      )}
    </AuthLayout>
  )
}

export function ResetPassword() {
  const navigate = useNavigate()
  const [serverError, setServerError] = useState('')
  const token = new URLSearchParams(location.hash.slice(1)).get('token') ?? ''
  const form = useForm({ resolver: zodResolver(z.object({ password: strong })), defaultValues: { password: '' } })
  return (
    <AuthLayout title="Choose a new password" subtitle="You will be signed out everywhere else" footer={<Link className="font-medium text-brand-700" to="/login">Back to sign in</Link>}>
      {!token ? <p role="alert" className="text-sm text-red-600">This reset link is incomplete. Request a new one.</p> : (
        <form className="space-y-4" noValidate onSubmit={form.handleSubmit(async (v) => {
          try { await http.post('/auth/password-reset/confirm', { token, password: v.password }); navigate('/login', { replace: true }) } catch (e) { setServerError(errorOf(e).message) }
        })}>
          <Field label="New password" htmlFor="password" error={form.formState.errors.password?.message}><Input id="password" type="password" autoComplete="new-password" {...form.register('password')} /></Field>
          {serverError && <p role="alert" className="text-sm text-red-600">{serverError}</p>}
          <Button type="submit" className="w-full" loading={form.formState.isSubmitting}>Update password</Button>
        </form>
      )}
    </AuthLayout>
  )
}
