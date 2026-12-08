import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { Workspace } from './Workspace'

const library = (items: object[] = [], demo_count = 0) => new Response(JSON.stringify({ items, demo_count, has_more: false }))

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

it('lists and deletes authenticated documents', async () => {
  const fetcher = vi.fn()
    .mockResolvedValueOnce(library([{ id: '1', title: 'Policy', content: 'Text', source: null, status: 'indexed' }]))
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(library())
  vi.stubGlobal('fetch', fetcher)
  render(<Workspace section="documents" language="en" token="token" />)
  await screen.findByText('Policy')
  await screen.findByText(/Indexed/)
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete' }))
  await waitFor(() => expect(screen.queryByText('Policy')).toBeNull())
  expect(fetcher.mock.calls[1][0]).toBe('/api/documents/1')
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
  render(<Workspace section="chat" language="en" token="token" />)
  fireEvent.click(await screen.findByRole('button', { name: 'Delete Saved chat' }))
  expect(screen.getByRole('dialog', { name: 'Delete conversation?' })).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(fetcher).toHaveBeenCalledTimes(1)
})

it('renames a conversation through an accessible dialog and closes with Escape', async () => {
  const fetcher = vi.fn().mockImplementation((_path: string, options?: RequestInit) => {
    if (options?.method === 'PATCH') return Promise.resolve(new Response(JSON.stringify({ id: '1', title: 'New title' })))
    return Promise.resolve(new Response(JSON.stringify([{ id: '1', title: 'Saved chat' }])))
  })
  vi.stubGlobal('fetch', fetcher)
  render(<Workspace section="chat" language="en" token="token" />)
  fireEvent.click(await screen.findByRole('button', { name: 'Rename Saved chat' }))
  const dialog = screen.getByRole('dialog', { name: 'Rename conversation' })
  fireEvent.keyDown(dialog, { key: 'Escape' })
  expect(screen.queryByRole('dialog')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Rename Saved chat' }))
  fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'New title' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('button', { name: 'New title' })).toBeTruthy()
})

it('isolates document upload errors when switching sections', async () => {
  vi.stubGlobal('fetch', vi.fn().mockImplementation((path: string) => Promise.resolve(path.includes('/library') ? library() : new Response('{}', { status: 409 }))))
  const { rerender } = render(<Workspace section="documents" language="en" token="token" />)
  fireEvent.change(screen.getByLabelText('File'), { target: { files: [new File(['x'], 'x.txt')] } })
  fireEvent.click(screen.getByRole('button', { name: 'Upload and index' }))
  expect((await screen.findByRole('alert')).textContent).toContain('Document already exists')
  rerender(<Workspace section="chat" language="en" token="token" />)
  expect(screen.queryByRole('alert')).toBeNull()
})

it('keeps late upload errors in documents after navigation', async () => {
  let finish!: (response: Response) => void
  vi.stubGlobal('fetch', vi.fn().mockImplementation((path: string) => path === '/api/rag/documents' ? new Promise<Response>(resolve => { finish = resolve }) : Promise.resolve(path.includes('/library') ? library() : new Response('[]'))))
  const { rerender } = render(<Workspace section="documents" language="en" token="token" />)
  fireEvent.change(screen.getByLabelText('File'), { target: { files: [new File(['x'], 'x.txt')] } })
  fireEvent.click(screen.getByRole('button', { name: 'Upload and index' }))
  rerender(<Workspace section="chat" language="en" token="token" />)
  finish(new Response('{}', { status: 409 }))
  await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
  rerender(<Workspace section="documents" language="en" token="token" />)
  expect((await screen.findByRole('alert')).textContent).toContain('Document already exists')
})

it('supports thinking mode using the keyboard-accessible switch', () => {
  render(<Workspace section="chat" language="en" token="" />)
  const toggle = screen.getByRole('switch', { name: 'Thinking mode' }) as HTMLInputElement
  expect(toggle.checked).toBe(false)
  expect(screen.getByText('Faster responses without extended reasoning')).toBeTruthy()
  fireEvent.click(toggle)
  expect(toggle.checked).toBe(true)
  expect(screen.getByText('More deliberate responses')).toBeTruthy()
})

it('shows duplicate upload error and does not index the duplicate', async () => {
  const fetcher = vi.fn().mockImplementation((path: string) => Promise.resolve(path.includes('/library') ? library() : new Response('{}', { status: 409 })))
  vi.stubGlobal('fetch', fetcher)
  render(<Workspace section="documents" language="en" token="token" />)
  fireEvent.change(screen.getByLabelText('File'), { target: { files: [new File(['x'], 'x.txt')] } })
  fireEvent.click(screen.getByRole('button', { name: 'Upload and index' }))
  expect((await screen.findByRole('alert')).textContent).toContain('Document already exists')
  expect(fetcher.mock.calls.map(call => call[0]).sort()).toEqual(['/api/documents/library?offset=0', '/api/rag/documents'])
})

it('accepts a dropped file and shows its name', () => {
  const { container } = render(<Workspace section="documents" language="ru" token="token" />)
  const zone = container.querySelector('.upload-zone')!
  fireEvent.dragEnter(zone, { dataTransfer: { files: [] } })
  expect(zone.classList.contains('is-dragging')).toBe(true)
  fireEvent.drop(zone, { dataTransfer: { files: [new File(['test'], 'договор.pdf')] } })
  expect(screen.getByText('договор.pdf')).toBeTruthy()
  expect(screen.getByText('PDF · DOCX · TXT · Markdown')).toBeTruthy()
})

it('shows readable Russian labels for chat history', () => {
  render(<Workspace section="chat" language="ru" token="" />)
  expect(screen.getByRole('complementary', { name: 'История диалогов' })).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Новый чат' })).toBeTruthy()
  expect(screen.getByText('Здесь появятся ваши диалоги')).toBeTruthy()
})

it('edits a document and preserves its source', async () => {
  const fetcher = vi.fn()
    .mockResolvedValueOnce(library([{ id: '1', title: 'Policy', content: 'Old', source: 'policy.txt', status: 'indexed' }]))
    .mockResolvedValueOnce(new Response('{}'))
    .mockResolvedValueOnce(library())
  vi.stubGlobal('fetch', fetcher)
  render(<Workspace section="documents" language="en" token="token" />)
  await screen.findByText(/Indexed/)
  fireEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  fireEvent.change(screen.getByLabelText('Content'), { target: { value: 'New' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(3))
  expect(fetcher.mock.calls[1][1].method).toBe('PUT')
  expect(JSON.parse(fetcher.mock.calls[1][1].body as string)).toEqual({ title: 'Policy', content: 'New', source: 'policy.txt' })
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

it('loads demo documents and reports duplicates in the documents section', async () => {
  const fetcher = vi.fn()
    .mockResolvedValueOnce(library())
    .mockResolvedValueOnce(new Response(JSON.stringify({ imported: 19, indexed: 19, skipped_personal_duplicates: 1 })))
    .mockResolvedValueOnce(library())
  vi.stubGlobal('fetch', fetcher)
  render(<Workspace section="documents" language="en" token="token" />)
  await screen.findByText('Loaded: 0 of 20')
  fireEvent.click(screen.getByRole('button', { name: 'Load Demo Workspace' }))
  expect(await screen.findByText(/personal duplicates skipped: 1/)).toBeTruthy()
  expect(fetcher.mock.calls[1][0]).toBe('/api/demo/workspace')
})


it('shows the server retry interval without retrying a deletion', async () => {
  const fetcher = vi.fn((path: string) => Promise.resolve(path.includes('/library')
    ? library([{ id: '1', title: 'Policy', status: 'indexed' }])
    : new Response(null, { status: 429, headers: { 'Retry-After': '17' } })))
  vi.stubGlobal('fetch', fetcher)
  render(<Workspace section="documents" language="en" token="token" />)
  fireEvent.click(await screen.findByRole('button', { name: 'Delete' }))
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete' }))
  expect((await screen.findByRole('alert')).textContent).toContain('Retry in 17 seconds')
  expect(screen.getByText('Policy')).toBeTruthy()
  expect(fetcher).toHaveBeenCalledTimes(2)
})
