import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { Workspace } from './Workspace'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

it('lists and deletes authenticated documents', async () => {
  const fetcher = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify([{ id: '1', title: 'Policy', content: 'Text', source: null }])))
    .mockResolvedValueOnce(new Response('{"status":"indexed"}'))
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(new Response('[]'))
  vi.stubGlobal('fetch', fetcher)
  render(<Workspace section="documents" language="en" token="token" />)
  fireEvent.click(screen.getByRole('button', { name: 'Refresh list' }))
  await screen.findByText('Policy')
  await screen.findByText(/Indexed/)
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
  await waitFor(() => expect(screen.queryByText('Policy')).toBeNull())
  expect(fetcher.mock.calls[2][0]).toBe('/api/documents/1')
})

it('requires a token for agent operations', () => {
  render(<Workspace section="agents" language="ru" token="" />)
  fireEvent.change(screen.getByLabelText('Сообщение'), { target: { value: 'Проверь документ' } })
  expect((screen.getByRole('button', { name: /Отправить/ }) as HTMLButtonElement).disabled).toBe(true)
})

it('keeps independent drafts when switching sections', () => {
  const { rerender } = render(<Workspace section="classification" language="en" token="" />)
  fireEvent.change(screen.getByLabelText('Document text'), { target: { value: 'invoice draft' } })
  rerender(<Workspace section="rag" language="en" token="" />)
  expect((screen.getByLabelText('Message') as HTMLTextAreaElement).value).toBe('')
  fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'search draft' } })
  rerender(<Workspace section="classification" language="en" token="" />)
  expect((screen.getByLabelText('Document text') as HTMLTextAreaElement).value).toBe('invoice draft')
  rerender(<Workspace section="rag" language="en" token="" />)
  expect((screen.getByLabelText('Message') as HTMLTextAreaElement).value).toBe('search draft')
})

it('does not delete a chat without confirmation', async () => {
  const fetcher = vi.fn().mockResolvedValue(new Response(JSON.stringify([{ id: '1', title: 'Saved chat' }])))
  vi.stubGlobal('fetch', fetcher)
  vi.stubGlobal('confirm', vi.fn().mockReturnValue(false))
  render(<Workspace section="chat" language="en" token="token" />)
  fireEvent.click(await screen.findByRole('button', { name: 'Delete Saved chat' }))
  expect(fetcher).toHaveBeenCalledTimes(1)
})

it('shows duplicate upload error and does not index the duplicate', async () => {
  const fetcher = vi.fn().mockResolvedValue(new Response('{}', { status: 409 }))
  vi.stubGlobal('fetch', fetcher)
  render(<Workspace section="documents" language="en" token="token" />)
  fireEvent.change(screen.getByLabelText('File'), { target: { files: [new File(['x'], 'x.txt')] } })
  fireEvent.click(screen.getByRole('button', { name: 'Upload and index' }))
  expect((await screen.findByRole('alert')).textContent).toContain('Document already exists')
  expect(fetcher).toHaveBeenCalledTimes(1)
})

it('edits a document and preserves its source', async () => {
  const fetcher = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify([{ id: '1', title: 'Policy', content: 'Old', source: 'policy.txt' }])))
    .mockResolvedValueOnce(new Response('{"status":"indexed"}'))
    .mockResolvedValueOnce(new Response('{}'))
    .mockResolvedValueOnce(new Response('[]'))
  vi.stubGlobal('fetch', fetcher)
  render(<Workspace section="documents" language="en" token="token" />)
  fireEvent.click(screen.getByRole('button', { name: 'Refresh list' }))
  await screen.findByText(/Indexed/)
  fireEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  fireEvent.change(screen.getByLabelText('Content'), { target: { value: 'New' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(4))
  expect(fetcher.mock.calls[2][1].method).toBe('PUT')
  expect(JSON.parse(fetcher.mock.calls[2][1].body as string)).toEqual({ title: 'Policy', content: 'New', source: 'policy.txt' })
})

it('rejects a pending agent action', async () => {
  const fetcher = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify({ thread_id: 'run-1', status: 'awaiting_approval', approval: { route: 'tool', plan: 'Count words', request: 'hello' } })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ thread_id: 'run-1', status: 'rejected', result: 'Execution was not approved.' })))
  vi.stubGlobal('fetch', fetcher)
  render(<Workspace section="agents" language="en" token="token" />)
  fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'hello' } })
  fireEvent.click(screen.getByRole('button', { name: /Send/ }))
  expect(await screen.findByRole('list', { name: 'Completed agent stages' })).toBeTruthy()
  fireEvent.click(await screen.findByRole('button', { name: 'Reject' }))
  await screen.findByText('Execution was not approved.')
  expect(JSON.parse(fetcher.mock.calls[1][1].body as string)).toEqual({ approved: false })
})

it('shows citations returned by the RAG agent', async () => {
  const fetcher = vi.fn().mockResolvedValue(new Response(JSON.stringify({ thread_id: 'run-2', status: 'completed', result: 'Answer [1]', sources: [{ reference: 1, title: 'Policy.pdf', page: 4, quotes: ['Verified quotation'] }] })))
  vi.stubGlobal('fetch', fetcher)
  render(<Workspace section="agents" language="en" token="token" />)
  fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Question about the document' } })
  fireEvent.click(screen.getByRole('button', { name: /Send/ }))
  expect(await screen.findByText('Verified quotation')).toBeTruthy()
  expect(screen.getByText(/Policy.pdf/)).toBeTruthy()
})

it('renders markdown and mathematics without injecting raw HTML', async () => {
  const content = '| A | B |\n|---|---|\n| 1 | 2 |\n\n$x^2$\n\n<img src=x onerror=alert(1)>'
  vi.stubGlobal('fetch', vi.fn().mockImplementation((path: string, options?: RequestInit) => {
    if (path === '/api/conversations' && options?.method === 'POST') return Promise.resolve(new Response(JSON.stringify({ id: 'chat-1', title: 'New chat' })))
    if (path === '/api/conversations' || path.endsWith('/messages')) return Promise.resolve(new Response('[]'))
    return Promise.resolve(new Response(`data: ${JSON.stringify({ token: content })}\n\nevent: done\ndata: {}\n\n`))
  }))
  const { container } = render(<Workspace section="chat" language="en" token="token" />)
  fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Render' } })
  fireEvent.click(screen.getByRole('button', { name: /Send/ }))
  expect(await screen.findByRole('table')).toBeTruthy()
  expect(container.querySelector('.katex')).toBeTruthy()
  expect(container.querySelector('img')).toBeNull()
})

it('keeps the visible conversation while streaming replies', async () => {
  const fetcher = vi.fn().mockImplementation((path: string, options?: RequestInit) => {
    if (path === '/api/conversations' && options?.method === 'POST') return Promise.resolve(new Response(JSON.stringify({ id: 'chat-1', title: 'New chat' })))
    if (path === '/api/conversations' || path.endsWith('/messages')) return Promise.resolve(new Response('[]'))
    return Promise.resolve(new Response('data: {"token":"Hello"}\n\nevent: done\ndata: {}\n\n'))
  })
  vi.stubGlobal('fetch', fetcher)
  render(<Workspace section="chat" language="en" token="token" />)
  fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'First' } })
  fireEvent.click(screen.getByRole('button', { name: /Send/ }))
  await screen.findByText('Hello')
  await waitFor(() => expect((screen.getByLabelText('Message') as HTMLTextAreaElement).value).toBe(''))
  fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'Second' } })
  fireEvent.click(screen.getByRole('button', { name: /Send/ }))
  await waitFor(() => expect(screen.getAllByText('Hello')).toHaveLength(2))
  expect(screen.getByText('First')).toBeTruthy()
  expect(screen.getByText('Second')).toBeTruthy()
})
