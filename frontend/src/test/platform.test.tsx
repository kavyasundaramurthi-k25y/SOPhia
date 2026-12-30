import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { AuthProvider } from '../hooks/useAuth'
import { api, setToken, type DashboardData } from '../services/api'
import type { User } from '../types'
import { ana, answer, doc } from './fixtures'

function renderApp(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  )
}

function signedInAs(user: User) {
  setToken('test-token')
  vi.spyOn(api, 'me').mockResolvedValue(user)
  vi.spyOn(api, 'history').mockResolvedValue([])
  vi.spyOn(api, 'documents').mockResolvedValue([doc])
  vi.spyOn(api, 'health').mockResolvedValue({ status: 'ok', version: '1', token_counter: 'heuristic', components: {
    llm: { status: 'not_configured', detail: 'No LLM key', latency_ms: 0 } } })
}

/** A streamed response whose events are cut at arbitrary byte positions. */
function streamOf(...parts: string[]) {
  const enc = new TextEncoder()
  return new Response(new ReadableStream({
    start(c) {
      parts.forEach((p) => c.enqueue(enc.encode(p)))
      c.close()
    },
  }), { status: 200 })
}

beforeEach(() => setToken(null))
afterEach(() => vi.unstubAllGlobals())

describe('streamed answers', () => {
  it('reports the stages and returns the answer, also when events are split', async () => {
    const body = `event: stage\ndata: {"stage":"retrieving"}\n\nevent: stage\ndata: {"stage":"generating"}\n\nevent: answer\ndata: ${JSON.stringify(answer)}\n\n`
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(streamOf(body.slice(0, 20), body.slice(20, 75), body.slice(75))))
    const stages: string[] = []
    const r = await api.ask('per diem?', 'All', 'auto', (s) => stages.push(s))
    expect(stages).toEqual(['retrieving', 'generating'])
    expect(r.answer).toBe(answer.answer)
  })

  it('fails clearly on an error event and on a cut connection', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce(streamOf('event: error\ndata: {"message":"Search is unavailable."}\n\n'))
      .mockResolvedValueOnce(streamOf('event: stage\ndata: {"stage":"retrieving"}\n\n')))
    await expect(api.ask('per diem?', 'All', 'auto')).rejects.toThrow('Search is unavailable.')
    await expect(api.ask('per diem?', 'All', 'auto')).rejects.toThrow('closed before the answer was complete')
  })
})

describe('pages', () => {
  it('signs in with a username and password in password mode', async () => {
    vi.spyOn(api, 'authConfig').mockResolvedValue({ mode: 'password' })
    vi.spyOn(api, 'users').mockResolvedValue([])
    const login = vi.spyOn(api, 'login').mockRejectedValue(new Error('Incorrect username or password'))
    renderApp()
    await userEvent.type(await screen.findByLabelText('Email or username'), 'maria')
    await userEvent.type(screen.getByLabelText('Password'), 'not-the-password')
    await userEvent.click(screen.getByRole('button', { name: /Sign in/ }))
    expect(login).toHaveBeenCalledWith('maria', 'not-the-password')
    expect(await screen.findByText('Incorrect username or password')).toBeInTheDocument()
  })

  it('shows dashboard numbers from the API and an unconfigured LLM as not configured', async () => {
    signedInAs(ana)
    const data: DashboardData = {
      scope: 'personal',
      documents: { total: 17, active: 12, superseded: 4, scheduled: 1, failed: 0, chunks: 108, by_department: { Finance: 5 } },
      queries: { total: 0, answered: 0, verified: 0, answer_rate: null, avg_latency_ms: null, p95_latency_ms: null, daily: [] },
      recent_activity: [],
    }
    vi.spyOn(api, 'dashboard').mockResolvedValue(data)
    renderApp('/dashboard')
    expect(await screen.findByText('108 searchable passages', {}, { timeout: 8000 })).toBeInTheDocument()
    expect(screen.getByText('No questions yet')).toBeInTheDocument()
    expect(await screen.findByRole('img', { name: 'Not configured' })).toBeInTheDocument()
  })

  it.each([
    ['ANSWERABLE', 'Answered'], ['PARTIALLY_ANSWERABLE', 'Partially answered'], ['CONFLICTED', 'Conflicting policies'],
    ['WRONG_VERSION', 'No policy for that date or version'], ['UNAUTHORIZED', 'No access'], ['UNANSWERABLE', 'Insufficient evidence'],
  ] as const)('labels %s answers', async (status, label) => {
    signedInAs(ana)
    const refused = ['WRONG_VERSION', 'UNAUTHORIZED', 'UNANSWERABLE'].includes(status)
    vi.spyOn(api, 'ask').mockResolvedValue({ ...answer, abstained: refused, status: refused ? 'abstained' : 'verified', abstain_reason: refused ? 'Because.' : null,
      citations: refused ? [] : answer.citations, answerability: { status, explanation: '', supported: [], missing: [], asked_about: '1 March 2019' } })
    renderApp()
    await userEvent.type(await screen.findByLabelText('Ask a question'), 'per diem?{Enter}')
    expect(await screen.findByText(label)).toBeInTheDocument()
    expect(screen.getByText('Asked about 1 March 2019')).toBeInTheDocument()
  })

  it('opens the closest passages when it refuses to answer', async () => {
    signedInAs(ana)
    vi.spyOn(api, 'ask').mockResolvedValue({ ...answer, answer: 'I could not find enough evidence.', status: 'abstained', abstained: true, abstain_reason: 'Key terms are missing.', verification: null, citations: [], follow_ups: [] })
    renderApp()
    await userEvent.type(await screen.findByLabelText('Ask a question'), 'Can I bring my dog?{Enter}')
    const toggle = await screen.findByRole('button', { name: /Closest passages found \(not a confirmed answer\)/ })
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    await waitFor(() => expect(screen.getByText('Per diem table')).toBeInTheDocument())
    expect(screen.queryByText(/^Verified from/)).not.toBeInTheDocument()
  })
})
