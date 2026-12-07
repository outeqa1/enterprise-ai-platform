import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import App from './App'

afterEach(cleanup)

describe('workspace interface', () => {
  it('switches sections and languages', () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: /Documents/ }))
    expect(screen.getAllByText('Upload and manage the documents in your workspace.').length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('button', { name: 'Change language' }))
    expect(screen.getByRole('button', { name: /Документы/ })).toBeTruthy()
    expect(screen.getAllByText('Загружайте документы и управляйте ими.').length).toBeGreaterThan(0)
  })

  it('toggles the theme and keeps the preview honest', () => {
    const { container } = render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Dark theme' }))
    expect(container.querySelector('.app')?.classList.contains('dark')).toBe(true)
    expect(screen.getByText('Backend integration is coming in the next sub-stage.')).toBeTruthy()
    expect((screen.getByRole('button', { name: /Send/ }) as HTMLButtonElement).disabled).toBe(true)
  })
})
