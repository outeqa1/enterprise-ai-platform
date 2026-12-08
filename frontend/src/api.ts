export type DocumentItem = { status: string; id: string; title: string; content: string; source: string | null }
export type Source = { reference: number; title: string; page: number | null; quotes: string[] }
export type AgentRun = { thread_id: string; status: string; result?: string; error?: string; sources?: Source[]; events?: string[]; approval?: { plan: string; route: string; request: string } }

export class RateLimitError extends Error {
  constructor(response: Response) {
    const seconds = response.headers.get('Retry-After')
    super(seconds && /^\d+$/.test(seconds) ? 'HTTP 429 ' + seconds : 'HTTP 429')
  }
}

export async function request<T>(path: string, token: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (token && token !== 'cookie-session') headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(`/api${path}`, { ...options, headers })
  if (response.status === 429) throw new RateLimitError(response)
  if (!response.ok) {
    if (response.status === 503) {
      const body = await response.json().catch(() => null)
      if (typeof body?.detail === 'string' && body.detail.endsWith('retry Qdrant reconciliation')) {
        throw new Error('Documents removed; search index synchronization pending')
      }
    }
    throw new Error(`HTTP ${response.status}`)
  }
  return response.status === 204 ? undefined as T : await response.json() as T
}

export function jsonBody(value: unknown): RequestInit {
  return { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(value) }
}

export async function streamChat(message: string, token: string, onToken: (token: string) => void, conversationId?: string, thinking = false, signal?: AbortSignal): Promise<void> {
  const options = jsonBody(conversationId ? { message, thinking } : { message })
  const headers = new Headers(options.headers)
  if (token && token !== 'cookie-session') headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(conversationId ? `/api/conversations/${conversationId}/stream` : '/api/chat/stream', { ...options, headers, signal })
  if (response.status === 429) throw new RateLimitError(response)
  if (!response.ok || !response.body) throw new Error(`HTTP ${response.status}`)
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let done = false
  for (;;) {
    const chunk = await reader.read()
    buffer = (buffer + decoder.decode(chunk.value, { stream: !chunk.done })).replace(/\r\n/g, '\n')
    const events = buffer.split('\n\n')
    buffer = events.pop() ?? ''
    for (const event of events) {
      const name = event.split('\n').find(line => line.startsWith('event:'))?.slice(6).trim()
      const data = event.split('\n').filter(line => line.startsWith('data:')).map(line => line.slice(5).trim()).join('\n')
      if (name === 'error') throw new Error('Streaming failed')
      if (name === 'done') done = true
      if (data && !name) {
        const value = JSON.parse(data) as { token?: string }
        if (typeof value.token === 'string') onToken(value.token)
      }
    }
    if (chunk.done) break
  }
  if (!done) throw new Error('Stream ended unexpectedly')
}
