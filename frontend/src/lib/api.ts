import axios, { AxiosError } from 'axios'

export const http = axios.create({ baseURL: '/api/v1', withCredentials: true })

const csrf = () => document.cookie.split('; ').find((c) => c.startsWith('sp_csrf='))?.split('=')[1]

http.interceptors.request.use((config) => {
  const token = csrf()
  if (token && config.method && !['get', 'head', 'options'].includes(config.method)) config.headers['X-CSRF-Token'] = token
  return config
})

let refreshing: Promise<unknown> | null = null
let onSessionLost: () => void = () => {}
export const setSessionLostHandler = (fn: () => void) => { onSessionLost = fn }

http.interceptors.response.use(undefined, async (error: AxiosError) => {
  const original = error.config as (typeof error.config & { _retried?: boolean }) | undefined
  const url = original?.url ?? ''
  if (error.response?.status === 401 && original && !original._retried && !url.startsWith('/auth/')) {
    original._retried = true
    try {
      refreshing ??= http.post('/auth/refresh').finally(() => { refreshing = null })
      await refreshing
      return http(original)
    } catch {
      onSessionLost()
    }
  }
  throw error
})

export interface ApiError { code: string; message: string; details?: { field: string; message: string }[] }

export function errorOf(error: unknown): ApiError {
  const body = (error as AxiosError<{ error?: ApiError }>)?.response?.data?.error
  if (body) return body
  if (axios.isAxiosError(error) && !error.response) return { code: 'network', message: 'Cannot reach the server. Check your connection and try again.' }
  return { code: 'unknown', message: 'Something went wrong. Please try again.' }
}

export interface StreamHandlers {
  onAccepted?: (message: unknown) => void
  onStatus?: (label: string) => void
  onToken?: (text: string) => void
  onMessage?: (message: unknown) => void
  onError?: (message: string) => void
}

/** Sends a chat message and reads the server-sent events. fetch is used because EventSource cannot POST. */
export async function streamMessage(conversationId: string, content: string, clientMessageId: string, h: StreamHandlers) {
  const response = await fetch(`/api/v1/conversations/${conversationId}/messages`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream', 'X-CSRF-Token': csrf() ?? '' },
    body: JSON.stringify({ content, client_message_id: clientMessageId }),
  })
  if (!response.ok || !response.body) {
    const body = await response.json().catch(() => null)
    throw Object.assign(new Error(body?.error?.message ?? 'Message could not be sent'), { status: response.status })
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let end: number
    while ((end = buffer.indexOf('\n\n')) >= 0) {
      const block = buffer.slice(0, end)
      buffer = buffer.slice(end + 2)
      const event = /^event: (.*)$/m.exec(block)?.[1]
      const data = /^data: (.*)$/m.exec(block)?.[1]
      if (!event || !data) continue
      const payload = JSON.parse(data)
      if (event === 'accepted') h.onAccepted?.(payload)
      else if (event === 'status') h.onStatus?.(payload.label)
      else if (event === 'token') h.onToken?.(payload.text)
      else if (event === 'message') h.onMessage?.(payload)
      else if (event === 'error') h.onError?.(payload.message)
    }
  }
}
