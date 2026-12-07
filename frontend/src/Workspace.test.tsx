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
