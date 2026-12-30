import { ArrowLeft, ChevronLeft, ChevronRight, ExternalLink, GitCompare, Table2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { PageView } from '../../components/documents/PageView'
import { Badge, Button, Card, ErrorBanner, Spinner, StatusBadge, cx } from '../../components/shared/ui'
import { api, errorMessage } from '../../services/api'
import type { ChunkData, DocumentInfo, PageData } from '../../types'

type Tab = 'preview' | 'chunks'

export default function DocumentExplorer() {
  const { id = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const [doc, setDoc] = useState<DocumentInfo | null>(null)
  const [pages, setPages] = useState<PageData[] | null>(null)
  const [chunks, setChunks] = useState<ChunkData[]>([])
  const [versions, setVersions] = useState<Awaited<ReturnType<typeof api.versions>>>([])
  const [related, setRelated] = useState<Awaited<ReturnType<typeof api.related>>>([])
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>('preview')
  const [section, setSection] = useState<string | null>(null)
  const page = Number(params.get('page') ?? 1)
  const chunkId = params.get('chunk')

  useEffect(() => {
    setError(null)
    Promise.all([api.document(id), api.pages(id), api.chunks(id), api.versions(id), api.related(id)])
      .then(([d, p, c, v, r]) => {
        setDoc(d)
        setPages(p)
        setChunks(c)
        setVersions(v)
        setRelated(r)
      })
      .catch((e) => setError(errorMessage(e)))
  }, [id])

  const sections = useMemo(() => {
    const out: { section: string; page: number; level: number }[] = []
    pages?.forEach((p) => p.blocks.forEach((b) => {
      if (b.type === 'heading' && b.level > 0 && !out.some((s) => s.section === b.section)) out.push({ section: b.section, page: p.page_number, level: b.level })
    }))
    return out
  }, [pages])

  const openOriginal = async () => {
    // opened before the request so that pop-up blockers allow it
    const tab = doc?.file_type === 'pdf' ? window.open('', '_blank') : null
    try {
      const url = URL.createObjectURL(await api.downloadFile(id))
      if (tab) tab.location.href = url
      else {
        const a = document.createElement('a')
        a.href = url
        a.download = doc?.filename ?? id
        a.click()
      }
      setTimeout(() => URL.revokeObjectURL(url), 60_000)
    } catch (e) {
      tab?.close()
      setError(errorMessage(e))
    }
  }

  const focusChunk = chunks.find((c) => c.id === chunkId)
  const setPage = (n: number) => setParams((p) => { p.set('page', String(n)); return p })
  const current = pages?.find((p) => p.page_number === page)

  if (error) return <div className="mx-auto max-w-5xl px-6 py-6"><ErrorBanner message={error} /></div>
  if (!doc || !pages) return <div className="px-6 py-6"><Spinner label="Loading document…" /></div>

  const stats = doc.extraction_stats as Record<string, unknown>
  const warnings = [...((stats.metadata_warnings as string[]) ?? []), ...((stats.version_warnings as string[]) ?? [])]

  return (
    <div className="mx-auto max-w-7xl px-6 py-5">
      <Link to="/knowledge-base" className="mb-3 inline-flex items-center gap-1 text-[13px] text-muted hover:text-ink"><ArrowLeft className="h-3.5 w-3.5" /> Knowledge Base</Link>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">{doc.title}</h1>
          <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[13px] text-muted">
            <Badge mono>{doc.policy_id}</Badge>
            <Badge mono color="slate">v{doc.version}</Badge>
            <StatusBadge status={doc.status} />
            {doc.visibility === 'restricted' && <Badge color="amber">Restricted · {doc.department}</Badge>}
            <span>Effective {doc.effective_date ?? 'unknown'}</span>
            <span>·</span>
            <span>{doc.department}</span>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
        <Button icon={<ExternalLink className="h-4 w-4" />} onClick={openOriginal}>{doc.file_type === 'pdf' ? 'Open original' : 'Download original'}</Button>
        {versions.length > 1 && (
          <Link to={`/compare?policy=${encodeURIComponent(doc.policy_id)}`} className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line bg-white px-3 text-sm font-medium hover:bg-slate-50">
            <GitCompare className="h-4 w-4" /> Compare versions
          </Link>
        )}
        </div>
      </div>
      {doc.status === 'superseded' && (
        <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[13px] text-amber-900">
          This version is superseded. {versions.find((v) => v.status === 'active') && (
            <>The current version is <Link className="font-medium underline" to={`/documents/${encodeURIComponent(versions.find((v) => v.status === 'active')!.id)}`}>v{versions.find((v) => v.status === 'active')!.version}</Link>.</>
          )}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-[220px_1fr_280px]">
        <Card className="h-fit p-3">
          <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-subtle">Sections</div>
          <ul className="space-y-0.5">
            {sections.map((s) => (
              <li key={s.section}>
                <button
                  onClick={() => { setPage(s.page); setSection(s.section); setTab('preview') }}
                  className={cx('w-full truncate rounded px-1.5 py-1 text-left text-[12.5px] hover:bg-slate-50', s.level > 1 && 'pl-4 text-subtle', section === s.section ? 'text-brand' : 'text-muted')}
                  title={s.section}
                >
                  {s.section.split(' > ').pop()}
                </button>
              </li>
            ))}
          </ul>
        </Card>

        <Card className="min-w-0">
          <div className="flex items-center justify-between border-b border-line px-4 py-2">
            <div className="flex gap-1" role="tablist">
              {(['preview', 'chunks'] as Tab[]).map((t) => (
                <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
                  className={cx('rounded-md px-2.5 py-1 text-[13px] font-medium', tab === t ? 'bg-brand-soft text-brand' : 'text-muted hover:text-ink')}>
                  {t === 'preview' ? 'Extracted content' : `Chunks (${chunks.length})`}
                </button>
              ))}
            </div>
            {tab === 'preview' && (
              <div className="flex items-center gap-1">
                <button aria-label="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)} className="rounded p-1 text-muted hover:bg-slate-100 disabled:opacity-40"><ChevronLeft className="h-4 w-4" /></button>
                <span className="text-xs text-muted">Page {page} / {pages.length}</span>
                <button aria-label="Next page" disabled={page >= pages.length} onClick={() => setPage(page + 1)} className="rounded p-1 text-muted hover:bg-slate-100 disabled:opacity-40"><ChevronRight className="h-4 w-4" /></button>
              </div>
            )}
          </div>
          <div className="max-h-[calc(100vh-260px)] overflow-y-auto px-5 py-4">
            {tab === 'preview' && current && (
              <PageView blocks={current.blocks} passage={focusChunk && page >= focusChunk.page_number && page <= focusChunk.page_end ? focusChunk.text : undefined} scrollToSection={section} />
            )}
            {tab === 'chunks' && (
              <ol className="space-y-3">
                {chunks.map((c) => (
                  <li key={c.id} className={cx('rounded-lg border px-3 py-2.5', c.id === chunkId ? 'border-brand/40 bg-brand-soft/40' : 'border-line')}>
                    <div className="mb-1.5 flex flex-wrap items-center gap-2 text-[11px] text-subtle">
                      <span className="policy-id text-ink">#{c.position}</span>
                      <span>p.{c.page_number}{c.page_end !== c.page_number && `–${c.page_end}`}</span>
                      <span className="truncate">{c.section}</span>
                      {!!c.clause_ids?.length && <span>clause {c.clause_ids.join(', ')}</span>}
                      <span className="score-badge">{c.token_count} tokens</span>
                      {c.has_table && <span className="inline-flex items-center gap-0.5"><Table2 className="h-3 w-3" /> table</span>}
                      <span className="policy-id ml-auto hidden text-[10px] md:inline" title="Qdrant point ID">{c.qdrant_point_id.slice(0, 8)}</span>
                    </div>
                    <pre className="whitespace-pre-wrap font-sans text-[12.5px] leading-relaxed text-ink">{c.text}</pre>
                  </li>
                ))}
              </ol>
            )}
          </div>
        </Card>

        <div className="space-y-4">
          <Card className="p-4">
            <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-subtle">Metadata</div>
            <dl className="space-y-1.5 text-[12.5px]">
              {([
                ['Owner', doc.owner], ['Category', doc.category], ['Supersedes', doc.supersedes], ['File', `${doc.filename} (${doc.file_type})`],
                ['Pages', doc.page_count], ['Chunks', doc.chunk_count], ['Tables found', stats.tables as number],
                ['Header/footer lines removed', stats.header_footer_lines_removed as number],
                ['Indexed', doc.indexed_at ? new Date(doc.indexed_at.endsWith('Z') || doc.indexed_at.includes('+') ? doc.indexed_at : `${doc.indexed_at}Z`).toLocaleString() : '—'],
              ] as [string, unknown][]).filter(([, v]) => v !== undefined && v !== null).map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3"><dt className="shrink-0 text-subtle">{k}</dt><dd className="min-w-0 break-words text-right text-ink">{String(v)}</dd></div>
              ))}
            </dl>
            {warnings.length > 0 && (
              <ul className="mt-3 space-y-1 rounded-md bg-amber-50 px-2.5 py-2 text-[12px] text-amber-900">{warnings.map((w) => <li key={w}>{w}</li>)}</ul>
            )}
          </Card>
          <Card className="p-4">
            <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-subtle">Versions</div>
            <ul className="space-y-1">
              {versions.map((v) => (
                <li key={v.id}>
                  <Link to={`/documents/${encodeURIComponent(v.id)}`} className={cx('flex items-center justify-between rounded px-1.5 py-1 text-[12.5px] hover:bg-slate-50', v.id === doc.id && 'bg-slate-50')}>
                    <span className="policy-id">v{v.version}</span>
                    <span className="text-subtle">{v.effective_date}</span>
                    <StatusBadge status={v.status} />
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
          {related.length > 0 && (
            <Card className="p-4">
              <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-subtle">Related documents</div>
              <ul className="space-y-1.5">
                {related.map((r) => (
                  <li key={r.id}>
                    <Link to={`/documents/${encodeURIComponent(r.id)}`} className="block rounded px-1.5 py-1 hover:bg-slate-50">
                      <div className="text-[12.5px] text-ink">{r.title}</div>
                      <div className="text-[11px] text-subtle"><span className="policy-id">{r.policy_id}</span> · {r.relation}</div>
                    </Link>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}
