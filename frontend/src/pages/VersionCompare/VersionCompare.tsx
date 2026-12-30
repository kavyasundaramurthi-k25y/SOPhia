import { ArrowRight, GitCompare, Minus, PenLine, Plus } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Badge, Card, EmptyState, ErrorBanner, PageHeader, Select, Spinner, StatusBadge, cx } from '../../components/shared/ui'
import { api, errorMessage, type CompareResult } from '../../services/api'
import type { DocumentInfo } from '../../types'

export default function VersionCompare() {
  const [params, setParams] = useSearchParams()
  const [docs, setDocs] = useState<DocumentInfo[] | null>(null)
  const [result, setResult] = useState<CompareResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [view, setView] = useState<'changes' | 'side'>('changes')
  const [onDate, setOnDate] = useState('')
  const [filter, setFilter] = useState('')
  const policy = params.get('policy') ?? ''

  useEffect(() => {
    api.documents().then(setDocs).catch((e) => setError(errorMessage(e)))
  }, [])

  const multi = useMemo(() => {
    const m = new Map<string, DocumentInfo[]>()
    docs?.forEach((d) => m.set(d.policy_id, [...(m.get(d.policy_id) ?? []), d]))
    return [...m.entries()].filter(([, v]) => v.length > 1).map(([k, v]) => [k, v.sort((a, b) => (a.effective_date ?? '').localeCompare(b.effective_date ?? ''))] as const)
  }, [docs])

  const versions = multi.find(([k]) => k === policy)?.[1] ?? []
  const oldId = params.get('old') ?? versions[versions.length - 2]?.id ?? ''
  const newId = params.get('new') ?? versions[versions.length - 1]?.id ?? ''

  useEffect(() => {
    if (!policy && multi.length) setParams({ policy: multi[0][0] }, { replace: true })
  }, [policy, multi, setParams])

  useEffect(() => {
    if (!oldId || !newId || oldId === newId) return
    setLoading(true)
    setError(null)
    api.compare(oldId, newId).then(setResult).catch((e) => setError(errorMessage(e))).finally(() => setLoading(false))
  }, [oldId, newId])

  // the version in effect on a day: the newest one whose effective date is not later
  const inEffect = onDate ? versions.filter((v) => ['active', 'superseded', 'scheduled'].includes(v.status) && (v.effective_date ?? '') <= onDate).pop() : undefined
  const needle = filter.trim().toLowerCase()
  const changes = (result?.changes ?? []).filter((c) => !needle || `${c.section} ${c.old_text ?? ''} ${c.new_text ?? ''}`.toLowerCase().includes(needle))

  const set = (k: string, v: string) => setParams((p) => { p.set(k, v); return p })

  return (
    <div className="mx-auto max-w-6xl px-6 py-6">
      <PageHeader title="Policy Version Comparison" description="Clause-level differences between two versions of the same policy." />
      {error && <div className="mb-4"><ErrorBanner message={error} /></div>}
      {!docs && <Spinner label="Loading policies…" />}
      {docs && multi.length === 0 && <EmptyState icon={<GitCompare className="h-6 w-6" />} title="No policy has more than one version yet" />}
      {multi.length > 0 && (
        <Card className="mb-4 flex flex-wrap items-center gap-3 px-4 py-3">
          <Select label="Policy" value={policy} onChange={(v) => setParams({ policy: v })}
            options={multi.map(([k, v]) => ({ value: k, label: `${k} — ${v[0].title}` }))} />
          <Select label="Older version" value={oldId} onChange={(v) => set('old', v)} options={versions.map((v) => ({ value: v.id, label: `v${v.version} (${v.effective_date ?? 'no date'}, ${v.status})` }))} />
          <ArrowRight className="h-4 w-4 text-subtle" />
          <Select label="Newer version" value={newId} onChange={(v) => set('new', v)} options={versions.map((v) => ({ value: v.id, label: `v${v.version} (${v.effective_date ?? 'no date'}, ${v.status})` }))} />
          <div className="ml-auto flex gap-1">
            {(['changes', 'side'] as const).map((v) => (
              <button key={v} onClick={() => setView(v)} className={cx('rounded-md px-2.5 py-1 text-[13px] font-medium', view === v ? 'bg-brand-soft text-brand' : 'text-muted hover:text-ink')}>
                {v === 'changes' ? 'Changes' : 'Side by side'}
              </button>
            ))}
          </div>
        </Card>
      )}
      {versions.length > 0 && (
        <Card className="mb-4 px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-[13px] font-semibold">Version history</h2>
            <label className="flex items-center gap-2 text-[12.5px] text-muted">Which version applied on
              <input type="date" value={onDate} onChange={(e) => setOnDate(e.target.value)} className="h-8 rounded-lg border border-line px-2 text-[12.5px] text-ink" />
            </label>
          </div>
          <ol className="mt-3 flex flex-wrap gap-2">
            {versions.map((v) => (
              <li key={v.id}>
                <Link to={`/documents/${encodeURIComponent(v.id)}`} className={cx('flex items-center gap-2 rounded-lg border px-3 py-1.5 text-[12.5px] hover:border-brand/50', inEffect?.id === v.id ? 'border-brand bg-brand-soft' : 'border-line')}>
                  <span className="policy-id font-medium">v{v.version}</span><span className="text-subtle">from {v.effective_date ?? 'unknown'}</span><StatusBadge status={v.status} />
                </Link>
              </li>
            ))}
          </ol>
          {onDate && <p className="mt-2 text-[12.5px] text-muted" aria-live="polite">{inEffect ? `Version ${inEffect.version} was in effect on ${onDate}.` : `No version of this policy was in effect on ${onDate}.`}</p>}
        </Card>
      )}
      {loading && <Spinner label="Comparing…" />}
      {result && !loading && (
        <>
          <div className="mb-4 grid gap-3 sm:grid-cols-2">
            {[result.old, result.new].map((d, i) => (
              <Card key={d.document_id} className="px-4 py-3">
                <div className="text-[11px] font-medium uppercase tracking-wide text-subtle">{i === 0 ? 'Older' : 'Newer'}</div>
                <div className="mt-1 flex items-center gap-2"><span className="policy-id text-sm font-medium">v{d.version}</span><StatusBadge status={d.status} /></div>
                <div className="mt-0.5 text-xs text-muted">Effective {d.effective_date ?? 'unknown'}</div>
              </Card>
            ))}
          </div>
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <Badge color="teal"><Plus className="h-3 w-3" /> {result.summary.added} added</Badge>
            <Badge color="red"><Minus className="h-3 w-3" /> {result.summary.removed} removed</Badge>
            <Badge color="amber"><PenLine className="h-3 w-3" /> {result.summary.modified} modified</Badge>
            {view === 'changes' && <input value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Search changes" placeholder="Search changed clauses" className="ml-auto h-8 w-full rounded-lg border border-line px-2.5 text-[13px] sm:w-60" />}
          </div>
          {view === 'changes' ? (
            <Card>
              <ul className="divide-y divide-line">
                {changes.length === 0 && <li className="px-4 py-6 text-center text-[13px] text-subtle">{needle ? 'No changed clause matches this search.' : 'These versions have the same clauses.'}</li>}
                {changes.map((c, i) => (
                  <li key={i} className="px-4 py-3">
                    <div className="mb-1 flex items-center gap-2 text-[11px] text-subtle">
                      <Badge color={c.type === 'added' ? 'teal' : c.type === 'removed' ? 'red' : 'amber'}>{c.type}</Badge>
                      <span>{c.section}</span>
                      <span>· p.{c.new_page ?? c.old_page}</span>
                    </div>
                    {c.type === 'modified' && c.diff ? (
                      <p className="text-[13.5px] leading-relaxed">
                        {c.diff.map((d, j) => (
                          <span key={j} className={d.op === 'insert' ? 'rounded bg-teal-50 px-0.5 text-teal-800' : d.op === 'delete' ? 'rounded bg-red-50 px-0.5 text-red-700 line-through' : ''}>{d.text} </span>
                        ))}
                      </p>
                    ) : (
                      <p className={cx('text-[13.5px] leading-relaxed', c.type === 'removed' ? 'text-red-700 line-through' : 'text-teal-800')}>{c.new_text ?? c.old_text}</p>
                    )}
                  </li>
                ))}
              </ul>
            </Card>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {[result.old_sections, result.new_sections].map((secs, i) => (
                <Card key={i} className="max-h-[70vh] overflow-y-auto px-4 py-3">
                  <div className="mb-2 text-[11px] font-medium uppercase tracking-wide text-subtle">v{i === 0 ? result.old.version : result.new.version}</div>
                  {secs.map((s) => (
                    <div key={s.section} className="mb-3">
                      <div className="text-[13px] font-semibold text-ink">{s.section}</div>
                      <pre className="mt-1 whitespace-pre-wrap font-sans text-[12.5px] leading-relaxed text-muted">{s.text}</pre>
                    </div>
                  ))}
                </Card>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  )
}
