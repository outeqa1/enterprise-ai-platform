import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'

afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); history.replaceState(null, "", "/") })

describe('workspace interface', () => {
  it('switches sections and languages', () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: /Documents/ }))
    expect(screen.getAllByText('Upload and manage the documents in your workspace.').length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('button', { name: 'Change language' }))
    expect(screen.getByRole('button', { name: /Документы/ })).toBeTruthy()
    expect(screen.getAllByText('Загружайте документы и управляйте ими.').length).toBeGreaterThan(0)
  })

  it('toggles the theme and shows the chat form', () => {
    const { container } = render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Dark theme' }))
    expect(container.querySelector('.app')?.classList.contains('dark')).toBe(true)
    expect(screen.getByLabelText('Message')).toBeTruthy()
    expect((screen.getByRole('button', { name: /Send/ }) as HTMLButtonElement).disabled).toBe(true)
  })

  it('confirms authentication only after the API accepts the token', async () => {
    vi.stubGlobal('fetch', vi.fn().mockImplementation((path: string) => Promise.resolve(path.endsWith('/auth/session') ? new Response('{}', { status: 401 }) : new Response('[]'))))
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Account' }))
    fireEvent.change(screen.getByLabelText('Access token'), { target: { value: 'token' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Authenticated')).toBeTruthy()
  })

  it('only offers logout for an authenticated user', () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Account' }))
    expect(screen.getByRole('dialog', { name: 'Your account' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Log out' })).toBeNull()
  })

  it('opens account accessibly and closes with Escape', () => {
    render(<App />)
    const trigger = screen.getByRole('button', { name: 'Account' })
    fireEvent.click(trigger)
    const dialog = screen.getByRole('dialog', { name: 'Your account' })
    fireEvent.keyDown(dialog, { key: 'Escape' })
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('offers logout when a session is restored', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{}')))
    render(<App />)
    expect(await screen.findByText('Authenticated')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Account' }))
    expect(screen.getByRole('button', { name: 'Log out' })).toBeTruthy()
  })

  it('restores language and theme preferences without storing credentials', () => {
    localStorage.setItem('ui-language', 'ru')
    localStorage.setItem('ui-theme', 'dark')
    const { container } = render(<App />)
    expect(container.querySelector('.app')?.classList.contains('dark')).toBe(true)
    expect(screen.getByRole('button', { name: 'Сменить язык' })).toBeTruthy()
    expect(localStorage.getItem('token')).toBeNull()
  })
})
