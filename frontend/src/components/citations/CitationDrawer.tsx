import { AnimatePresence, motion } from 'framer-motion'
import { ChevronLeft, ChevronRight, ExternalLink, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { drawer } from '../../animations/motion'
import { useWorkspace } from '../../hooks/useWorkspace'
import { api, errorMessage } from '../../services/api'
import type { DocumentInfo, PageData } from '../../types'
import { PageView } from '../documents/PageView'
import { Badge, ErrorBanner, Spinner, StatusBadge } from '../shared/ui'

export function CitationDrawer() {
  const { citation, openCitation } = useWorkspace()
  return (
    <AnimatePresence>
      {citation && (
        <>
          <motion.div
            key="backdrop"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-30 bg-slate-900/20 xl:hidden"
            onClick={() => openCitation(null)}
          />
          <motion.aside
            key={citation.chunk_id + citation.n}
            {...drawer}
            role="dialog"
            aria-label="Source document"
            className="fixed inset-y-0 right-0 z-40 flex w-full max-w-[360px] flex-col border-l border-line bg-white shadow-xl xl:static xl:z-auto xl:w-[320px] xl:max-w-none xl:shadow-none"
          >
            <DrawerBody />
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  )
}

function DrawerBody() {
  const { citation, openCitation } = useWorkspace()
  const navigate = useNavigate()
  const [pages, setPages] = useState<PageData[] | null>(null)
  const [doc, setDoc] = useState<DocumentInfo | null>(null)
  const [page, setPage] = useState(citation?.page ?? 1)
  const [section, setSection] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!citation) return
    setPage(citation.page)
    setSection(null)
    setError(null)
    setPages(null)
    Promise.all([api.pages(citation.document_id), api.document(citation.document_id)])
      .then(([p, d]) => {
        setPages(p)
        setDoc(d)
      })
      .catch((e) => setError(errorMessage(e)))
  }, [citation])

  const sections = useMemo(() => {
    const out: { section: string; page: number }[] = []
    pages?.forEach((p) => p.blocks.forEach((b) => {
      if (b.type === 'heading' && b.level > 0 && !out.some((s) => s.section === b.section)) out.push({ section: b.section, page: p.page_number })
    }))
    return out
  }, [pages])

  if (!citation) return null
  const current = pages?.find((p) => p.page_number === page)
  const total = pages?.length ?? 0
  const onCitedPage = page >= citation.page && page <= citation.page_end

  return (
    <>
      <div className="flex items-start justify-between gap-2 border-b border-line px-4 py-3">
        <div className="min-w-0">
          <div className="text-[11px] font-medium uppercase tracking-wide text-verify">Source [{citation.n}]</div>
          <h2 className="mt-0.5 text-[15px] font-semibold leading-snug text-ink">{citation.title}</h2>
        </div>
        <button aria-label="Close source" onClick={() => openCitation(null)} className="rounded-md p-1 text-subtle hover:bg-slate-100 hover:text-ink">
          <X className="h-4 w-4" />
        </button>
      </div>

      <dl className="grid grid-cols-2 gap-x-3 gap-y-2 border-b border-line px-4 py-3 text-[12px]">
        <Meta label="Policy ID"><span className="policy-id">{citation.policy_id}</span></Meta>
        <Meta label="Version"><span className="policy-id">v{citation.version}</span> <StatusBadge status={citation.status} /></Meta>
        <Meta label="Effective">{citation.effective_date ?? '—'}</Meta>
        <Meta label="Department">{citation.department}</Meta>
        <Meta label="Owner">{citation.owner ?? doc?.owner ?? '—'}</Meta>
        <Meta label="Page">{citation.page}{citation.page_end !== citation.page ? `–${citation.page_end}` : ''}</Meta>
        <div className="col-span-2">
          <dt className="text-subtle">Section</dt>
          <dd className="mt-0.5 text-ink">{citation.section}{citation.clause_id && <span className="text-subtle"> · clause <span className="policy-id">{citation.clause_id}</span></span>}</dd>
        </div>
      </dl>

      {citation.highlights.length > 0 && (
        <div className="border-b border-line bg-amber-50/60 px-4 py-2.5">
          <div className="mb-1 text-[11px] font-medium text-amber-900">Supporting text</div>
          {citation.highlights.map((h, i) => (
            <p key={i} className="text-[12.5px] leading-snug text-ink">“{h.replace(/^\|\s*|\s*\|$/g, '').replace(/\s*\|\s*/g, ' · ')}”</p>
          ))}
        </div>
      )}

      <div className="flex items-center justify-between gap-2 border-b border-line px-3 py-2">
        <div className="flex items-center gap-1">
          <button aria-label="Previous page" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="rounded p-1 text-muted hover:bg-slate-100 disabled:opacity-40">
            <ChevronLeft className="h-4 w-4" />
          </button>
          <span className="text-xs text-muted">Page {page} / {total || '…'}</span>
          <button aria-label="Next page" disabled={page >= total} onClick={() => setPage((p) => p + 1)} className="rounded p-1 text-muted hover:bg-slate-100 disabled:opacity-40">
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
        <select
          aria-label="Jump to section"
          value=""
          onChange={(e) => {
            const s = sections.find((x) => x.section === e.target.value)
            if (s) {
              setPage(s.page)
              setSection(s.section)
            }
          }}
          className="h-7 max-w-[150px] rounded-md border border-line bg-white px-1.5 text-[12px] text-muted"
        >
          <option value="">Sections…</option>
          {sections.map((s) => <option key={s.section} value={s.section}>{s.section.split(' > ').pop()}</option>)}
        </select>
      </div>

      <div className="flex-1 overflow-y-auto px-3 py-3">
        {error && <ErrorBanner message={error} />}
        {!pages && !error && <Spinner label="Loading document…" />}
        {current && (
          <PageView
            blocks={current.blocks}
            needles={onCitedPage ? citation.highlights : []}
            passage={onCitedPage ? citation.text : undefined}
            scrollToSection={section}
          />
        )}
      </div>

      <div className="flex items-center justify-between border-t border-line px-4 py-2.5">
        {citation.status !== 'active' ? <Badge color="amber">Superseded version</Badge> : <span />}
        <button
          onClick={() => navigate(`/documents/${encodeURIComponent(citation.document_id)}?page=${citation.page}&chunk=${encodeURIComponent(citation.chunk_id)}`)}
          className="inline-flex items-center gap-1 text-[13px] font-medium text-brand hover:underline"
        >
          Open full document <ExternalLink className="h-3.5 w-3.5" />
        </button>
      </div>
    </>
  )
}

function Meta({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-subtle">{label}</dt>
      <dd className="mt-0.5 flex items-center gap-1 text-ink">{children}</dd>
    </div>
  )
}
