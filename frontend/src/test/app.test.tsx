import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { AuthProvider } from '../hooks/useAuth'
import { api, setToken } from '../services/api'
import type { User } from '../types'
import { admin, ana, answer, doc, pages } from './fixtures'

function signedInAs(user: User) {
  setToken('test-token')
  vi.spyOn(api, 'me').mockResolvedValue(user)
  vi.spyOn(api, 'history').mockResolvedValue([])
  vi.spyOn(api, 'health').mockResolvedValue({ status: 'ok', version: '1', token_counter: 'heuristic', components: {
    qdrant: { status: 'ok', detail: 'embedded', latency_ms: 1 }, reranker: { status: 'ok', detail: { backend: 'cross-encoder', is_cross_encoder: true }, latency_ms: 0 } } })
  vi.spyOn(api, 'documents').mockResolvedValue([doc])
}

function renderApp(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  )
}

beforeEach(() => setToken(null))

describe('SOPhia UI', () => {
  it('shows the sign-in screen and signs in', async () => {
    vi.spyOn(api, 'users').mockResolvedValue([ana])
    vi.spyOn(api, 'login').mockResolvedValue({ token: 't', user: ana })
    vi.spyOn(api, 'history').mockResolvedValue([])
    vi.spyOn(api, 'health').mockRejectedValue(new Error('x'))
    vi.spyOn(api, 'documents').mockResolvedValue([])
    renderApp()
    await userEvent.click(await screen.findByRole('button', { name: /Ana Mehta/ }))
    expect(await screen.findByText('How can I help you today?')).toBeInTheDocument()
  })

  it('navigates and hides admin pages from employees', async () => {
    signedInAs(ana)
    renderApp()
    expect(await screen.findByText('How can I help you today?')).toBeInTheDocument()
    const nav = screen.getByRole('complementary', { name: 'Sidebar' })
    expect(within(nav).queryByText('Analytics')).not.toBeInTheDocument()
    await userEvent.click(within(nav).getByText('Knowledge Base'))
    expect(await screen.findByRole('heading', { name: 'Knowledge Base' })).toBeInTheDocument()
    expect(await screen.findByText('Travel and Expense Policy')).toBeInTheDocument()
    expect(screen.getByText(/requires the administrator role/)).toBeInTheDocument()
  })

  it('submits a question and renders a verified answer with citations', async () => {
    signedInAs(ana)
    const ask = vi.spyOn(api, 'ask').mockResolvedValue(answer)
    renderApp()
    const box = await screen.findByLabelText('Ask a question')
    await userEvent.type(box, 'What is the international travel per diem limit?{Enter}')
    expect(ask).toHaveBeenCalledWith('What is the international travel per diem limit?', 'All', 'auto', expect.any(Function))
    expect(await screen.findByText('Verified from 1 official policy')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Open source 1/ })).toBeInTheDocument()
  })

  it('sample prompt cards execute the query with the department filter', async () => {
    signedInAs(ana)
    const ask = vi.spyOn(api, 'ask').mockResolvedValue(answer)
    renderApp()
    await userEvent.click(await screen.findByRole('button', { name: 'Finance' }))
    await userEvent.click(screen.getByRole('button', { name: /What is the international travel per diem limit\?/ }))
    expect(ask).toHaveBeenCalledWith('What is the international travel per diem limit?', 'Finance', 'auto', expect.any(Function))
  })

  it('opens the citation drawer with metadata and highlighted evidence', async () => {
    signedInAs(ana)
    vi.spyOn(api, 'ask').mockResolvedValue(answer)
    vi.spyOn(api, 'pages').mockResolvedValue(pages)
    vi.spyOn(api, 'document').mockResolvedValue(doc)
    renderApp()
    await userEvent.type(await screen.findByLabelText('Ask a question'), 'per diem?{Enter}')
    await userEvent.click(await screen.findByRole('button', { name: /Open source 1/ }))
    const drawer = await screen.findByRole('dialog', { name: 'Source document' })
    expect(within(drawer).getByText('FIN-POL-003')).toBeInTheDocument()
    expect(within(drawer).getAllByText('3. Per Diem Allowances').length).toBeGreaterThan(0)
    await waitFor(() => expect(drawer.querySelector('mark.evidence')).not.toBeNull())
    expect(drawer.querySelector('mark.evidence')!.textContent).toContain('International - standard')
    await userEvent.click(within(drawer).getByRole('button', { name: 'Close source' }))
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Source document' })).not.toBeInTheDocument())
  })

  it('shows an error with retry when the server fails', async () => {
    signedInAs(ana)
    const ask = vi.spyOn(api, 'ask').mockRejectedValueOnce(new Error('Cannot reach the SOPhia server.')).mockResolvedValueOnce(answer)
    renderApp()
    await userEvent.type(await screen.findByLabelText('Ask a question'), 'per diem?{Enter}')
    expect(await screen.findByRole('alert')).toHaveTextContent('Cannot reach the SOPhia server.')
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('Verified from 1 official policy')).toBeInTheDocument()
    expect(ask).toHaveBeenCalledTimes(2)
  })

  it('uploads a document as admin and shows pipeline progress', async () => {
    signedInAs(admin)
    const upload = vi.spyOn(api, 'upload').mockResolvedValue({ ...doc, id: 'NEW_v1.0', policy_id: 'NEW-POL-001', processing_status: 'uploaded' })
    vi.spyOn(api, 'document').mockResolvedValue({ ...doc, id: 'NEW_v1.0', policy_id: 'NEW-POL-001', processing_status: 'ready',
      processing_log: ['uploaded', 'extracting', 'cleaning', 'chunking', 'embedding', 'indexing', 'ready'].map((s) => ({ stage: s, at: '', ms: 1 })) })
    renderApp('/knowledge-base')
    const input = await screen.findByLabelText('Upload files')
    await userEvent.upload(input, new File(['# Policy'], 'policy.md', { type: 'text/markdown' }))
    expect(upload).toHaveBeenCalled()
    const steps = await screen.findByRole('list', { name: 'Processing status' })
    await waitFor(() => expect(within(steps).getByText('Ready')).toBeInTheDocument())
    expect(await screen.findByText('NEW-POL-001 v4.0')).toBeInTheDocument()
  })

  it('shows "Hybrid Search + Reranker Active" only for a real cross-encoder', async () => {
    signedInAs(ana)
    renderApp()
    expect(await screen.findByText('Hybrid Search + Reranker Active')).toBeInTheDocument()
    expect(screen.queryByText(/Fallback/)).not.toBeInTheDocument()
  })

  it('reports the fallback reranker when real models are not loaded', async () => {
    signedInAs(ana)
    vi.spyOn(api, 'health').mockResolvedValue({ status: 'degraded', version: '1', token_counter: 'heuristic', models: 'fallback', components: {
      qdrant: { status: 'ok', detail: 'embedded', latency_ms: 1 },
      reranker: { status: 'degraded', detail: { backend: 'fallback-interaction', is_cross_encoder: false, fallback: true }, latency_ms: 0 } } })
    renderApp()
    expect(await screen.findByText('Hybrid Search + Fallback Reranker Active')).toBeInTheDocument()
  })

  it('rejects unsupported file types before uploading', async () => {
    signedInAs(admin)
    const upload = vi.spyOn(api, 'upload')
    renderApp('/knowledge-base')
    const input = await screen.findByLabelText('Upload files')
    await userEvent.upload(input, new File(['x'], 'tool.exe'), { applyAccept: false })
    expect(await screen.findByText(/Unsupported file type .exe/)).toBeInTheDocument()
    expect(upload).not.toHaveBeenCalled()
  })
})
