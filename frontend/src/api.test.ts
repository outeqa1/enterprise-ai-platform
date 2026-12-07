import { afterEach, describe, expect, it, vi } from 'vitest'
import { request, streamChat } from './api'

afterEach(() => vi.unstubAllGlobals())

describe('API client', () => {
  it('sends the bearer token and surfaces errors', async () => {
    const fake = vi.fn().mockResolvedValue(new Response('{}', { status: 200 }))
    vi.stubGlobal('fetch', fake)
    await request('/documents', 'test-token')
    expect((fake.mock.calls[0][1].headers as Headers).get('Authorization')).toBe('Bearer test-token')
    fake.mockResolvedValue(new Response('', { status: 401 }))
    await expect(request('/documents', 'wrong')).rejects.toThrow('HTTP 401')
  })

  it('parses tokens split across stream chunks', async () => {
    const encoder = new TextEncoder()
    const body = new ReadableStream({ start(controller) {
      controller.enqueue(encoder.encode('data: {"token":"Hel'))
      controller.enqueue(encoder.encode('lo"}\n\nevent: done\ndata: {}\n\n'))
      controller.close()
    } })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(body)))
    let answer = ''
    await streamChat('Hi', 'test-token', token => { answer += token })
    expect(answer).toBe('Hello')
  })
})
