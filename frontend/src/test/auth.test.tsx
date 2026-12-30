import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { AuthProvider } from '../hooks/useAuth'
import { api, getToken, http, SESSION_ENDED, setToken, type Account, type AuthSettings } from '../services/api'
import type { User } from '../types'
import { admin, ana, doc } from './fixtures'

const renderApp = (path = '/') => render(<MemoryRouter initialEntries={[path]}><AuthProvider><App /></AuthProvider></MemoryRouter>)

function signedInAs(user: User) {
  vi.spyOn(api, 'refresh').mockResolvedValue({ token: 't', user })
  vi.spyOn(api, 'authConfig').mockResolvedValue({ mode: 'password', demo_access: false, password_reset: 'email' })
  vi.spyOn(api, 'users').mockResolvedValue([])
  vi.spyOn(api, 'history').mockResolvedValue([])
  vi.spyOn(api, 'documents').mockResolvedValue([doc])
  vi.spyOn(api, 'health').mockRejectedValue(new Error('x'))
}
function signedOut(config: Partial<Awaited<ReturnType<typeof api.authConfig>>> = {}) {
  vi.spyOn(api, 'refresh').mockRejectedValue(new Error('no session'))
  vi.spyOn(api, 'authConfig').mockResolvedValue({ mode: 'password', demo_access: false, password_reset: 'email', ...config })
  vi.spyOn(api, 'users').mockResolvedValue([])
}
const account = (o: Partial<Account>): Account => ({ ...ana, uid: 'u-1', email: 'ana@example.com', active: true, must_change_password: false, locked_until: null, last_login_at: null, created_at: '2026-01-02T00:00:00Z', updated_at: '2026-01-02T00:00:00Z', ...o })
const type = async (label: string, text: string) => userEvent.type(await screen.findByLabelText(label), text)

beforeEach(() => { setToken(null); window.location.hash = '' })

describe('sessions', () => {
  const original = http.defaults.adapter
  afterEach(() => { http.defaults.adapter = original })
  const respond = (cfg: InternalAxiosRequestConfig, status: number, data: unknown) => {
    const response = { data, status, statusText: '', headers: {}, config: cfg }
    return status < 400 ? Promise.resolve(response) : Promise.reject(new AxiosError('x', undefined, cfg, null, response))
  }

  it('renews an expired token once for parallel requests and repeats them', async () => {
    setToken('old')
    let refreshes = 0
    http.defaults.adapter = (cfg) => {
      if (cfg.url === '/auth/refresh') { refreshes++; return respond(cfg, 200, { token: 'new', user: ana }) }
      return cfg.headers.Authorization === 'Bearer new' ? respond(cfg, 200, []) : respond(cfg, 401, {})
    }
    expect(await Promise.all([api.history(), api.documents()])).toEqual([[], []])
    expect(refreshes).toBe(1)
    expect(getToken()).toBe('new')
  })

  it('ends the session when the server refuses to renew it, but not when it is unreachable', async () => {
    const ended = vi.fn()
    window.addEventListener(SESSION_ENDED, ended)
    setToken('old')
    http.defaults.adapter = (cfg) => cfg.url === '/auth/refresh' ? Promise.reject(new AxiosError('Network Error')) : respond(cfg, 401, {})
    await expect(api.history()).rejects.toThrow()
    expect(ended).not.toHaveBeenCalled()
    http.defaults.adapter = (cfg) => respond(cfg, 401, {})
    await expect(api.history()).rejects.toThrow()
    expect(ended).toHaveBeenCalledTimes(1)
    expect(getToken()).toBeNull()
    window.removeEventListener(SESSION_ENDED, ended)
  })

  it('restores the session after a reload and never stores the token', async () => {
    signedInAs(ana)
    renderApp()
    expect(await screen.findByText('How can I help you today?')).toBeInTheDocument()
    expect(JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage })).toBe('{}{}')
  })

  it('returns to the sign-in page with an explanation when the session expires', async () => {
    signedInAs(ana)
    renderApp()
    await screen.findByText('How can I help you today?')
    act(() => { window.dispatchEvent(new Event(SESSION_ENDED)) })
    expect(await screen.findByText(/Your session has ended/)).toBeInTheDocument()
  })

  it('signs out on the server', async () => {
    signedInAs(ana)
    const logout = vi.spyOn(api, 'logout').mockResolvedValue(undefined)
    renderApp('/settings')
    await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }))
    expect(logout).toHaveBeenCalled()
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    expect(screen.queryByText(/Your session has ended/)).not.toBeInTheDocument()
  })
})

describe('passwords', () => {
  it('asks for a reset link', async () => {
    signedOut()
    const forgot = vi.spyOn(api, 'forgotPassword').mockResolvedValue({ message: 'If an account uses this address, a reset link is on its way.' })
    renderApp()
    await userEvent.click(await screen.findByRole('button', { name: 'Forgot your password?' }))
    await type('Email address', 'ana@example.com')
    await userEvent.click(screen.getByRole('button', { name: 'Send reset link' }))
    expect(forgot).toHaveBeenCalledWith('ana@example.com')
    expect(await screen.findByRole('status')).toHaveTextContent('If an account uses this address')
  })

  it('points to the administrator when the server cannot send mail', async () => {
    signedOut({ password_reset: 'admin' })
    renderApp()
    await userEvent.click(await screen.findByRole('button', { name: 'Forgot your password?' }))
    expect(await screen.findByText(/Ask your administrator for a reset link/)).toBeInTheDocument()
  })

  it('resets with the token from the link and removes it from the address bar', async () => {
    signedOut()
    window.location.hash = '#token=abc123'
    const reset = vi.spyOn(api, 'resetPassword').mockResolvedValue(undefined)
    renderApp('/reset-password')
    await type('New password', 'copper-lantern-river')
    expect(window.location.hash).toBe('')
    await type('Confirm new password', 'something-else-entirely')
    await userEvent.click(screen.getByRole('button', { name: 'Set new password' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('do not match')
    expect(reset).not.toHaveBeenCalled()
    await userEvent.clear(screen.getByLabelText('Confirm new password'))
    await type('Confirm new password', 'copper-lantern-river')
    await userEvent.click(screen.getByRole('button', { name: 'Set new password' }))
    expect(reset).toHaveBeenCalledWith('abc123', 'copper-lantern-river')
    expect(await screen.findByText('Password changed')).toBeInTheDocument()
  })

  it('requires a new password before anything else after an administrator set one', async () => {
    signedInAs({ ...ana, must_change_password: true })
    const change = vi.spyOn(api, 'changePassword').mockResolvedValue(undefined)
    vi.spyOn(api, 'me').mockResolvedValue({ ...ana, must_change_password: false })
    renderApp('/dashboard')
    expect(await screen.findByText('Choose your own password')).toBeInTheDocument()
    expect(screen.queryByRole('complementary', { name: 'Sidebar' })).not.toBeInTheDocument()
    await type('Current password', 'temporary')
    await type('New password', 'copper-lantern-river')
    await type('Confirm new password', 'copper-lantern-river')
    vi.spyOn(api, 'dashboard').mockRejectedValue(new Error('not needed'))
    await userEvent.click(screen.getByRole('button', { name: 'Save and continue' }))
    expect(change).toHaveBeenCalledWith('temporary', 'copper-lantern-river')
    expect(await screen.findByRole('complementary', { name: 'Sidebar' })).toBeInTheDocument()
  })
})

describe('demo access', () => {
  it('is offered only when enabled', async () => {
    signedOut({ demo_access: true })
    const demo = vi.spyOn(api, 'demoLogin').mockResolvedValue({ token: 't', user: { ...ana, username: 'guest-1', display_name: 'Demo visitor', role: 'demo', department: 'HR & Benefits' } })
    vi.spyOn(api, 'history').mockResolvedValue([])
    vi.spyOn(api, 'documents').mockResolvedValue([])
    vi.spyOn(api, 'health').mockRejectedValue(new Error('x'))
    renderApp()
    await userEvent.click(await screen.findByRole('button', { name: 'Continue as a demo visitor' }))
    expect(demo).toHaveBeenCalled()
    const nav = await screen.findByRole('complementary', { name: 'Sidebar' })
    for (const hidden of ['User Management', 'Analytics', 'System Health', 'Retrieval Evaluation']) expect(within(nav).queryByText(hidden)).not.toBeInTheDocument()
    // no suggestions a demo visitor may not read
    expect(screen.getByRole('button', { name: /How many paid leave days/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /international travel per diem/ })).not.toBeInTheDocument()
  })
})

describe('user management', () => {
  it('is not reachable for employees', async () => {
    signedInAs(ana)
    const accounts = vi.spyOn(api, 'accounts')
    renderApp('/users')
    expect(await screen.findByText('How can I help you today?')).toBeInTheDocument()
    expect(accounts).not.toHaveBeenCalled()
  })

  it('lists, filters, creates, edits, deactivates and resets', async () => {
    signedInAs(admin)
    const accounts = vi.spyOn(api, 'accounts').mockResolvedValue([account({}), account({ username: 'admin', display_name: 'Priya Admin', role: 'admin' }), account({ username: 'old', display_name: 'Old User', active: false })])
    renderApp('/users')
    const table = await screen.findByRole('table')
    expect(within(table).getAllByText('Never')).toHaveLength(3)
    expect(within(table).getByText('Deactivated')).toBeInTheDocument()
    expect(within(table).queryByRole('button', { name: 'Deactivate Priya Admin' })).not.toBeInTheDocument()

    await userEvent.selectOptions(screen.getByLabelText('Filter by department'), 'Finance')
    await userEvent.selectOptions(screen.getByLabelText('Filter by status'), 'active')
    await type('Search users', 'an')
    await waitFor(() => expect(accounts).toHaveBeenLastCalledWith({ q: 'an', department: 'Finance', status: 'active' }))

    const create = vi.spyOn(api, 'createAccount').mockRejectedValueOnce(new Error('An account with this email address already exists')).mockResolvedValue(account({}))
    await userEvent.click(screen.getByRole('button', { name: 'Add user' }))
    const dialog = await screen.findByRole('dialog', { name: 'Add user' })
    await type('Full name', 'Nora Lind')
    await type('Email address', 'nora@example.com')
    await userEvent.selectOptions(within(dialog).getByLabelText('Department'), 'Finance')
    await userEvent.click(within(dialog).getByLabelText('Finance'))
    await type('Temporary password', 'violet-tractor-moon')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Create account' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('already exists')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Create account' }))
    expect(create).toHaveBeenLastCalledWith({ display_name: 'Nora Lind', email: 'nora@example.com', role: 'employee', department: 'Finance', departments: ['Finance'], password: 'violet-tractor-moon', must_change_password: true })
    expect(await screen.findByRole('status')).toHaveTextContent('Nora Lind can now sign in')

    const update = vi.spyOn(api, 'updateAccount').mockResolvedValue(account({}))
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    await userEvent.click(screen.getByRole('button', { name: 'Deactivate Ana Mehta' }))
    expect(update).toHaveBeenCalledWith('ana.employee', { active: false })

    vi.spyOn(api, 'resetLink').mockResolvedValue({ link: 'http://localhost/reset-password#token=xyz', expires_in_hours: 24 })
    await userEvent.click(screen.getByRole('button', { name: 'Edit Ana Mehta' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Create password reset link' }))
    expect(await screen.findByLabelText('Reset link')).toHaveValue('http://localhost/reset-password#token=xyz')
    await userEvent.selectOptions(screen.getByLabelText('Role'), 'developer')
    await userEvent.click(screen.getByRole('button', { name: 'Save changes' }))
    expect(update).toHaveBeenLastCalledWith('ana.employee', expect.objectContaining({ role: 'developer', email: 'ana@example.com' }))
  })

  it('saves the sign-in settings', async () => {
    signedInAs(admin)
    const settings: AuthSettings = { demo_access: false, demo_department: 'HR & Benefits', session_days: 7, lockout_attempts: 5, disclose_restricted_matches: false, departments: ['HR & Benefits', 'Finance'], access_token_minutes: 15, lockout_minutes: 15, password_reset: 'admin' }
    vi.spyOn(api, 'authSettings').mockResolvedValue(settings)
    const save = vi.spyOn(api, 'updateAuthSettings').mockImplementation(async (b) => ({ ...settings, ...b }))
    renderApp('/settings')
    await userEvent.click(await screen.findByLabelText(/Allow demo visitors/))
    await userEvent.click(screen.getByRole('button', { name: 'Save settings' }))
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ demo_access: true, demo_department: 'HR & Benefits', session_days: 7 }))
    expect(await screen.findByText('Settings saved.')).toBeInTheDocument()
  })
})
