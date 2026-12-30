import { Component, type ErrorInfo, type ReactNode } from 'react'

export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  componentDidCatch(error: Error, info: ErrorInfo) { console.error('UI error', error.message, info.componentStack) }
  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div role="alert" className="grid min-h-screen place-items-center p-6 text-center">
        <div><h1 className="text-xl font-semibold">Something went wrong</h1><p className="mt-2 text-slate-600">Reload the page to continue.</p>
          <button className="mt-4 rounded-lg bg-brand-600 px-4 py-2 text-white" onClick={() => location.reload()}>Reload</button></div>
      </div>
    )
  }
}
