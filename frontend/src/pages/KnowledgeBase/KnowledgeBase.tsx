import { Download, FileText, GitCompare, Lock, RefreshCw, Search, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { PipelineSteps, UploadPanel } from '../../components/documents/UploadPanel'
import { Badge, Button, Card, EmptyState, ErrorBanner, PageHeader, Select, Spinner, StatusBadge } from '../../components/shared/ui'
import { useAuth } from '../../hooks/useAuth'
import { useWorkspace } from '../../hooks/useWorkspace'
import { api, errorMessage } from '../../services/api'
import type { DocumentInfo } from '../../types'

export default function KnowledgeBase() {
  const { user } = useAuth()
  const { department } = useWorkspace()
  const navigate = useNavigate()
  const [docs, setDocs] = useState<DocumentInfo[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const [category, setCategory] = useState('all')
  const [status, setStatus] = useState('all')
  const [confirm, setConfirm] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const isAdmin = user?.role === 'admin'

  const load = useCallback(() => {
    api.documents().then(setDocs).catch((e) => setError(errorMessage(e)))
  }, [])
  useEffect(load, [load])

  // keep polling while something is being processed (e.g. after re-index)
  useEffect(() => {
    if (!docs?.some((d) => !['ready', 'failed'].includes(d.processing_status))) return
    const t = setTimeout(load, 1000)
    return () => clearTimeout(t)
  }, [docs, load])

  const categories = useMemo(() => Array.from(new Set(docs?.map((d) => d.category) ?? [])).sort(), [docs])
  const versionsByPolicy = useMemo(() => {
    const m = new Map<string, DocumentInfo[]>()
    docs?.forEach((d) => m.set(d.policy_id, [...(m.get(d.policy_id) ?? []), d]))
    return m
  }, [docs])

  const filtered = (docs ?? []).filter((d) =>
    (department === 'All' || d.department === department) &&
    (category === 'all' || d.category === category) &&
    (status === 'all' || d.status === status) &&
    (!q || `${d.title} ${d.policy_id} ${d.filename}`.toLowerCase().includes(q.toLowerCase())))

  const act = async (id: string, fn: () => Promise<unknown>) => {
    setBusy(id)
    try {
      await fn()
      load()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(null)
      setConfirm(null)
    }
  }

  const download = async (d: DocumentInfo) => {
    try {
      const blob = await api.downloadFile(d.id)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = d.filename
      a.click()
      URL.revokeObjectURL(url)
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  return (
    <div className="mx-auto max-w-7xl px-6 py-6">
      <PageHeader
        title="Knowledge Base"
        description={`${docs?.length ?? '…'} documents you can access · ${docs?.filter((d) => d.status === 'active').length ?? '…'} active policies`}
      />
      {isAdmin ? <div className="mb-5"><UploadPanel onChanged={load} /></div> : (
        <p className="mb-4 rounded-lg border border-line bg-white px-3 py-2 text-[13px] text-muted">
          You are viewing the knowledge base as an employee. Uploading and managing documents requires the administrator role.
        </p>
      )}
      {error && <div className="mb-4"><ErrorBanner message={error} onRetry={() => { setError(null); load() }} /></div>}

      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3">
          <div className="relative min-w-[220px] flex-1">
            <Search className="absolute left-2.5 top-2 h-4 w-4 text-subtle" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search by title, policy ID or file name"
              aria-label="Search documents"
              className="h-8 w-full rounded-lg border border-line pl-8 pr-2 text-[13px] focus:outline-none focus:ring-2 focus:ring-brand/30"
            />
          </div>
          <Select label="Category" value={category} onChange={setCategory} options={[{ value: 'all', label: 'All categories' }, ...categories.map((c) => ({ value: c, label: c }))]} />
          <Select label="Version status" value={status} onChange={setStatus} options={[
            { value: 'all', label: 'All versions' }, { value: 'active', label: 'Active' }, { value: 'superseded', label: 'Superseded' }, { value: 'scheduled', label: 'Scheduled' }]} />
          {department !== 'All' && <Badge color="blue">{department}</Badge>}
        </div>

        {!docs && !error && <div className="p-6"><Spinner label="Loading documents…" /></div>}
        {docs && filtered.length === 0 && (
          <div className="p-6"><EmptyState icon={<FileText className="h-6 w-6" />} title="No documents match these filters">Try another department, category or search term.</EmptyState></div>
        )}
        {filtered.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead className="border-b border-line bg-slate-50/70 text-[12px] text-subtle">
                <tr>
                  <th className="px-4 py-2 font-medium">Document</th>
                  <th className="px-3 py-2 font-medium">Policy ID</th>
                  <th className="px-3 py-2 font-medium">Department</th>
                  <th className="px-3 py-2 font-medium">Version</th>
                  <th className="px-3 py-2 font-medium">Effective</th>
                  <th className="px-3 py-2 text-right font-medium">Pages</th>
                  <th className="px-3 py-2 text-right font-medium">Chunks</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                  <th className="px-3 py-2" />
                </tr>
              </thead>
              <tbody>
                {filtered.map((d) => {
                  const processing = !['ready', 'failed'].includes(d.processing_status)
                  return (
                    <tr key={d.id} className="border-b border-line last:border-0 hover:bg-slate-50/60">
                      <td className="px-4 py-2.5">
                        <Link to={`/documents/${encodeURIComponent(d.id)}`} className="flex items-center gap-2 font-medium text-ink hover:text-brand">
                          <FileText className="h-4 w-4 shrink-0 text-subtle" />
                          <span>{d.title}</span>
                          {d.visibility === 'restricted' && <Lock className="h-3.5 w-3.5 text-amber-600" aria-label="Restricted" />}
                        </Link>
                        <div className="ml-6 text-[11px] text-subtle">{d.filename} · {d.category}</div>
                        {processing && <div className="ml-6 mt-1.5"><PipelineSteps doc={d} /></div>}
                        {d.processing_status === 'failed' && <div className="ml-6 mt-1 text-[12px] text-red-700">{d.processing_error}</div>}
                      </td>
                      <td className="px-3 py-2.5"><span className="policy-id whitespace-nowrap text-[12px]">{d.policy_id}</span></td>
                      <td className="px-3 py-2.5 text-muted">{d.department}</td>
                      <td className="px-3 py-2.5"><span className="policy-id text-[12px]">v{d.version}</span></td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-muted">{d.effective_date ?? '—'}</td>
                      <td className="px-3 py-2.5 text-right text-muted">{d.page_count}</td>
                      <td className="px-3 py-2.5 text-right text-muted">{d.chunk_count}</td>
                      <td className="px-3 py-2.5"><StatusBadge status={d.processing_status === 'failed' ? 'failed' : processing ? 'processing' : d.status} /></td>
                      <td className="px-3 py-2.5">
                        <div className="flex items-center justify-end gap-1">
                          {(versionsByPolicy.get(d.policy_id)?.length ?? 0) > 1 && (
                            <IconBtn label="Compare versions" onClick={() => navigate(`/compare?policy=${encodeURIComponent(d.policy_id)}`)}><GitCompare className="h-4 w-4" /></IconBtn>
                          )}
                          <IconBtn label="Download original" onClick={() => download(d)}><Download className="h-4 w-4" /></IconBtn>
                          {isAdmin && (
                            <>
                              <IconBtn label="Re-index" disabled={busy === d.id || processing} onClick={() => act(d.id, () => api.reindex(d.id))}><RefreshCw className="h-4 w-4" /></IconBtn>
                              {confirm === d.id ? (
                                <>
                                  <Button size="sm" variant="danger" loading={busy === d.id} onClick={() => act(d.id, () => api.remove(d.id))}>Confirm delete</Button>
                                  <Button size="sm" variant="ghost" disabled={busy === d.id} onClick={() => setConfirm(null)}>Cancel</Button>
                                </>
                              ) : (
                                <IconBtn label="Delete" onClick={() => setConfirm(d.id)}><Trash2 className="h-4 w-4" /></IconBtn>
                              )}
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}

function IconBtn({ label, onClick, children, disabled }: { label: string; onClick: () => void; children: React.ReactNode; disabled?: boolean }) {
  return (
    <button aria-label={label} title={label} disabled={disabled} onClick={onClick} className="rounded-md p-1.5 text-subtle hover:bg-slate-100 hover:text-ink disabled:opacity-40">
      {children}
    </button>
  )
}
