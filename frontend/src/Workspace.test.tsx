import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { Workspace } from './Workspace'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

it('lists and deletes authenticated documents', async () => {
  const fetcher = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify([{ id: '1', title: 'Policy', content: 'Text', source: null }])))
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(new Response('[]'))
  vi.stubGlobal('fetch', fetcher)
  render(<Workspace section="documents" language="en" token="token" />)
  fireEvent.click(screen.getByRole('button', { name: 'Refresh list' }))
  await screen.findByText('Policy')
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
  await waitFor(() => expect(screen.queryByText('Policy')).toBeNull())
  expect(fetcher.mock.calls[1][0]).toBe('/api/documents/1')
})

it('requires a token for agent operations', () => {
  render(<Workspace section="agents" language="ru" token="" />)
  fireEvent.change(screen.getByLabelText('Сообщение'), { target: { value: 'Проверь документ' } })
  expect((screen.getByRole('button', { name: /Отправить/ }) as HTMLButtonElement).disabled).toBe(true)
})
