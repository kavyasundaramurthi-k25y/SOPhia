import { FlaskConical, Play, Search } from 'lucide-react'
import { Fragment, useEffect, useState, type FormEvent } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Badge, Button, Card, EmptyState, ErrorBanner, PageHeader, ScoreBar, Select, Spinner, cx } from '../../components/shared/ui'
import { api, errorMessage, type EvalResults, type EvalSource, type EvalSplit } from '../../services/api'
import type { RetrievedHit, SearchResult } from '../../types'

// Categorical slots 1-4 in fixed order (validated default palette)
const CONFIG_COLORS: Record<string, string> = {
  A_vector_only: '#257de0',
  B_bm25_only: '#f47230',
  C_hybrid_rrf: '#00b894',
  D_hybrid_rerank: '#f2a600',
}
const CONFIG_LABEL: Record<string, string> = {
  A_vector_only: 'A · Vector-only',
  B_bm25_only: 'B · BM25-only',
  C_hybrid_rrf: 'C · Hybrid (RRF)',
  D_hybrid_rerank: 'D · Hybrid + Reranker',
}

export default function Evaluation() {
  const [tab, setTab] = useState<'inspect' | 'bench'>('inspect')
  return (
    <div className="mx-auto max-w-7xl px-6 py-6">
      <PageHeader
        title="Retrieval Evaluation Playground"
        description="Inspect every retrieval stage for a question, and review measured benchmark results on the golden datasets."
        actions={
          <div className="flex gap-1 rounded-lg border border-line bg-white p-0.5" role="tablist">
            {(['inspect', 'bench'] as const).map((t) => (
              <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
                className={cx('rounded-md px-3 py-1 text-[13px] font-medium', tab === t ? 'bg-brand text-white' : 'text-muted hover:text-ink')}>
                {t === 'inspect' ? 'Query inspector' : 'Benchmark results'}
              </button>
            ))}
          </div>
        }
      />
      {tab === 'inspect' ? <Inspector /> : <Benchmark />}
    </div>
  )
}

// ---------------------------------------------------------------- inspector
function Inspector() {
  const [query, setQuery] = useState('What is the international travel per diem limit?')
  const [mode, setMode] = useState('hybrid_rerank')
  const [rrfK, setRrfK] = useState(60)
  const [topK, setTopK] = useState(30)
  const [res, setRes] = useState<SearchResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const run = async (e?: FormEvent) => {
    e?.preventDefault()
    setLoading(true)
    setError(null)
    try {
      setRes(await api.search({ query, mode, rrf_k: rrfK, dense_k: topK, sparse_k: topK, fused_limit: 20, rerank_top_n: 5 }))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <Card className="mb-4 p-4">
        <form onSubmit={run} className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-[280px] flex-1">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-subtle" />
            <input aria-label="Test question" value={query} onChange={(e) => setQuery(e.target.value)}
              className="h-9 w-full rounded-lg border border-line pl-8 pr-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand/30" />
          </div>
          <Select label="Mode" value={mode} onChange={setMode} options={[
            { value: 'dense', label: 'Vector-only' }, { value: 'sparse', label: 'BM25-only' },
            { value: 'hybrid', label: 'Hybrid (RRF)' }, { value: 'hybrid_rerank', label: 'Hybrid + Reranker' }]} />
          <label className="flex items-center gap-1 text-[12px] text-muted">top-k
            <input type="number" min={1} max={100} value={topK} onChange={(e) => setTopK(Number(e.target.value))} className="score-badge h-8 w-14 rounded-md border border-line px-1.5 text-[12px]" />
          </label>
          <label className="flex items-center gap-1 text-[12px] text-muted">RRF k
            <input type="number" min={1} max={500} value={rrfK} onChange={(e) => setRrfK(Number(e.target.value))} className="score-badge h-8 w-14 rounded-md border border-line px-1.5 text-[12px]" />
          </label>
          <Button variant="primary" type="submit" loading={loading} icon={<Play className="h-3.5 w-3.5" />}>Run</Button>
        </form>
        {res && (
          <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-subtle">
            <span>version scope: <span className="score-badge text-ink">{res.version_scope}</span></span>
            {Object.entries(res.timings_ms).map(([k, v]) => <span key={k}>{k}: <span className="score-badge text-ink">{v} ms</span></span>)}
            <span>dense: <span className="policy-id text-ink">{String(res.config.dense_model)}</span></span>
            <span>sparse: <span className="policy-id text-ink">{String(res.config.sparse_model)}</span></span>
            {res.config.reranker ? <span>reranker: <span className="policy-id text-ink">{String(res.config.reranker)}</span></span> : null}
          </div>
        )}
      </Card>
      {error && <ErrorBanner message={error} />}
      {!res && !error && <EmptyState icon={<FlaskConical className="h-6 w-6" />} title="Run a question to inspect each retrieval stage">Dense and BM25 results are shown side by side with the RRF fusion and the reranked order.</EmptyState>}
      {res && (
        <div className="grid gap-3 lg:grid-cols-2 2xl:grid-cols-4">
          <Stage title="1 · Dense (vector)" hits={res.dense} score="dense_score" note="cosine similarity" />
          <Stage title="2 · BM25 (sparse)" hits={res.sparse} score="sparse_score" note="BM25 score (Qdrant IDF)" />
          <Stage title="3 · RRF fused" hits={res.fused} score="fused_score" note="Σ 1/(k + rank)" showRanks />
          <Stage title="4 · Reranked" hits={res.reranked} score="rerank_score" note="reranker score (uncalibrated)" showRanks highlightTop={5} />
        </div>
      )}
      {res && res.final.length > 0 && (
        <Card className="mt-4 p-4">
          <div className="mb-2 text-sm font-semibold">5 · Final selected chunks ({res.mode})</div>
          <ol className="space-y-2">
            {res.final.map((h) => (
              <li key={h.chunk_id} className="rounded-lg border border-line px-3 py-2">
                <div className="flex flex-wrap items-center gap-2 text-[12px]">
                  <span className="font-medium text-ink">#{h.rank} {h.title}</span>
                  <Badge mono>{h.policy_id} v{h.version}</Badge>
                  <span className="text-subtle">p.{h.page} · {h.section}</span>
                </div>
                <p className="mt-1 line-clamp-2 text-[12.5px] text-muted">{h.text}</p>
              </li>
            ))}
          </ol>
        </Card>
      )}
    </>
  )
}

function Stage({ title, hits, score, note, showRanks, highlightTop }: { title: string; hits: RetrievedHit[]; score: keyof RetrievedHit; note: string; showRanks?: boolean; highlightTop?: number }) {
  const vals = hits.map((h) => (h[score] as number | null) ?? 0)
  const max = Math.max(...vals, 0)
  const min = Math.min(...vals, 0)
  return (
    <Card className="flex min-w-0 flex-col">
      <div className="border-b border-line px-3 py-2">
        <div className="text-[13px] font-semibold">{title}</div>
        <div className="text-[11px] text-subtle">{hits.length ? `${hits.length} results · ${note}` : 'not executed in this mode'}</div>
      </div>
      <ol className="max-h-[520px] divide-y divide-line overflow-y-auto">
        {hits.slice(0, 15).map((h, i) => (
          <li key={h.chunk_id} className={cx('px-3 py-2', highlightTop && i < highlightTop && 'bg-verify-soft/50')}>
            <div className="flex items-center gap-1.5 text-[12px]">
              <span className="score-badge w-5 text-subtle">{i + 1}</span>
              <span className="policy-id truncate text-ink">{h.policy_id} v{h.version}</span>
              {h.status !== 'active' && <Badge color="amber">{h.status}</Badge>}
            </div>
            <div className="ml-6 truncate text-[11px] text-subtle" title={h.section}>p.{h.page} · {h.section}</div>
            <div className="ml-6 mt-1"><ScoreBar value={h[score] as number | null} max={max} min={min} /></div>
            {showRanks && (
              <div className="score-badge ml-6 mt-0.5 text-[10.5px] text-subtle">
                dense #{h.dense_rank ?? '—'} · bm25 #{h.sparse_rank ?? '—'}{h.fused_rank && score === 'rerank_score' ? ` · rrf #${h.fused_rank}` : ''}
              </div>
            )}
          </li>
        ))}
      </ol>
    </Card>
  )
}

// ---------------------------------------------------------------- benchmark
function Benchmark() {
  const [split, setSplit] = useState<EvalSplit>('golden')
  const [source, setSource] = useState<EvalSource>('reference')
  const [res, setRes] = useState<EvalResults | null>(null)
  const [error, setError] = useState<string | null>(null)
  const frozen = split !== 'golden' && split !== 'holdout' // published results only
  const [running, setRunning] = useState(false)
  const [config, setConfig] = useState('D_hybrid_rerank')
  const [open, setOpen] = useState<string | null>(null)

  useEffect(() => {
    setRes(null)
    setError(null)
    let current = true // ignore a slow response for a selection that has changed
    api.evaluation(split, source).then((r) => { if (current) setRes(r) }).catch((e) => { if (current) setError(errorMessage(e)) })
    return () => { current = false }
  }, [split, source])

  const runLive = async () => {
    if (split !== 'golden' && split !== 'holdout') return
    setRunning(true)
    setError(null)
    try {
      setRes(await api.runEvaluation(split))
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setRunning(false)
    }
  }

  const configs = res ? Object.keys(res.retrieval) : []
  const metrics = ['hit@1', 'hit@5', 'mrr', 'recall@5', 'precision@5', 'ndcg@5', 'ndcg@10']
  const chartData = ['mrr', 'ndcg@5', 'hit@1', 'recall@5'].map((m) => ({
    metric: m.toUpperCase().replace('NDCG', 'nDCG'),
    ...Object.fromEntries(configs.map((c) => [c, res!.retrieval[c].aggregate[m]])),
  }))
  const env = res?.environment as Record<string, unknown> | undefined

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Select label="Dataset" value={split} onChange={(v) => { setSplit(v as EvalSplit); setSource('reference') }} options={[
          { value: 'golden', label: 'Golden set (45 q, development)' }, { value: 'holdout', label: 'Held-out set (18 q, partly tuned)' },
          { value: 'holdout_v2', label: 'Held-out set v2 (27 q, development since)' },
          { value: 'holdout_v3', label: 'Held-out set v3 (40 q, never tuned on)' },
          { value: 'semantic_dev', label: 'Semantic set (88 q, development)' }]} />
        <Select label="Run" value={source} onChange={(v) => setSource(v as EvalSource)} options={[
          { value: 'reference', label: 'Published run (transformer models)' },
          ...(frozen ? [] : [{ value: 'offline', label: 'Baseline (lightweight offline models)' }, { value: 'live', label: 'Latest run on this server' }])]} />
        <Button onClick={runLive} disabled={frozen} title={frozen ? 'Only published results are available for this set' : undefined} loading={running} icon={<Play className="h-3.5 w-3.5" />}>Run on live index</Button>
        {res && <span className="text-[12px] text-subtle">{res.source ?? 'reference run'} · {new Date(res.run_at).toLocaleString()} · {res.duration_s}s</span>}
      </div>
      {error && <div className="mb-4"><ErrorBanner message={error} /></div>}
      {!res && !error && <Spinner label="Loading results…" />}
      {res && (
        <div className="space-y-4">
          <Card className="px-4 py-3 text-[12.5px] text-muted">
            <span className="font-medium text-ink">{res.n_questions} questions</span> ({res.n_retrieval_questions} with answer-bearing passages) ·
            corpus {res.corpus.documents} documents / {res.corpus.chunks} chunks · dense <span className="policy-id">{String(env?.dense_model)}</span> ·
            sparse <span className="policy-id">{String(env?.sparse_model)}</span> · reranker <span className="policy-id">{String(env?.reranker)}</span>
            {env?.evidence_check != null && <> · evidence check <span className="policy-id">{String(env.evidence_check)}</span></>}
            {env?.reranker_is_cross_encoder === false && <Badge color="amber" className="ml-2">fallback reranker, not a cross-encoder</Badge>}
            {res.label_problems.length > 0 && <div className="mt-1 text-amber-800">Label problems: {res.label_problems.join('; ')}</div>}
          </Card>

          <div className="grid gap-4 xl:grid-cols-[1.25fr_1fr]">
            <Card className="overflow-x-auto">
              <table className="w-full text-[12.5px]">
                <thead className="border-b border-line bg-slate-50 text-subtle">
                  <tr>
                    <th className="px-3 py-2 text-left font-medium">Configuration</th>
                    {metrics.map((m) => <th key={m} className="px-2 py-2 text-right font-medium">{m.replace('ndcg', 'nDCG').replace('mrr', 'MRR')}</th>)}
                    <th className="px-3 py-2 text-right font-medium">Latency (ms)</th>
                  </tr>
                </thead>
                <tbody>
                  {configs.map((c) => {
                    const a = res.retrieval[c].aggregate
                    return (
                      <tr key={c} className="border-b border-line last:border-0">
                        <td className="px-3 py-2"><span className="mr-2 inline-block h-2.5 w-2.5 rounded-sm align-middle" style={{ background: CONFIG_COLORS[c] }} />{CONFIG_LABEL[c] ?? c}</td>
                        {metrics.map((m) => {
                          const best = Math.max(...configs.map((x) => res.retrieval[x].aggregate[m]))
                          return <td key={m} className={cx('score-badge px-2 py-2 text-right', a[m] === best ? 'font-semibold text-ink' : 'text-muted')}>{a[m].toFixed(3)}</td>
                        })}
                        <td className="score-badge px-3 py-2 text-right text-muted">{a.latency_ms_mean.toFixed(1)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
              <p className="border-t border-line px-3 py-2 text-[11px] text-subtle">
                Hit/MRR/Recall/Precision count only grade-2 (answer-bearing) passages; nDCG uses graded labels (2 / 1). Bold = best per metric.
              </p>
            </Card>
            <Card className="p-3">
              <div className="mb-1 px-1 text-[13px] font-semibold">Ranking quality by configuration</div>
              <div className="h-[230px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} barGap={2} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                    <CartesianGrid vertical={false} stroke="#E2E8F0" />
                    <XAxis dataKey="metric" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
                    <YAxis domain={[0, 1]} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
                    <Tooltip formatter={(v, name) => [Number(v).toFixed(3), CONFIG_LABEL[String(name)] ?? String(name)]} contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: '#E2E8F0' }} cursor={{ fill: '#F1F5F9' }} />
                    <Legend formatter={(v) => <span className="text-[11px] text-muted">{CONFIG_LABEL[String(v)] ?? String(v)}</span>} iconSize={8} />
                    {configs.map((c) => <Bar key={c} dataKey={c} fill={CONFIG_COLORS[c]} radius={[3, 3, 0, 0]} maxBarSize={18} stroke="#fff" strokeWidth={1} />)}
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>

          {configs.every((c) => res.retrieval[c].aggregate.latency_ms_rerank_mean != null) && (
            <Card className="p-3">
              <div className="mb-1 px-1 text-[13px] font-semibold">Mean latency per question (ms)</div>
              <div className="h-[190px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart layout="vertical" margin={{ top: 4, right: 24, left: 40, bottom: 0 }}
                    data={configs.map((c) => ({ name: CONFIG_LABEL[c] ?? c, retrieval: res.retrieval[c].aggregate.latency_ms_retrieval_mean, rerank: res.retrieval[c].aggregate.latency_ms_rerank_mean }))}>
                    <CartesianGrid horizontal={false} stroke="#E2E8F0" />
                    <XAxis type="number" tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
                    <YAxis type="category" dataKey="name" width={110} tick={{ fontSize: 11, fill: '#64748B' }} axisLine={false} tickLine={false} />
                    <Tooltip formatter={(v, name) => [`${Number(v).toFixed(1)} ms`, String(name)]} contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: '#E2E8F0' }} cursor={{ fill: '#F1F5F9' }} />
                    <Legend iconSize={8} formatter={(v) => <span className="text-[11px] text-muted">{String(v)}</span>} />
                    <Bar dataKey="retrieval" name="Encoding + search" stackId="t" fill="#257de0" stroke="#fff" strokeWidth={1} maxBarSize={18} />
                    <Bar dataKey="rerank" name="Reranking" stackId="t" fill="#f47230" stroke="#fff" strokeWidth={1} maxBarSize={18} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}

          <Card>
            <div className="border-b border-line px-4 py-2 text-[13px] font-semibold">Measured differences</div>
            <div className="grid gap-x-6 px-4 py-2 text-[12.5px] md:grid-cols-2">
              {res.improvements.filter((d) => ['mrr', 'ndcg@5', 'hit@5'].includes(d.metric)).map((d, i) => (
                <div key={i} className="flex justify-between border-b border-line/60 py-1.5 last:border-0">
                  <span className="text-muted">{d.comparison.replace(/_/g, ' ')} · {d.metric}</span>
                  <span className={cx('score-badge', d.abs_delta > 0 ? 'text-verify' : d.abs_delta < 0 ? 'text-red-700' : 'text-subtle')}>
                    {d.abs_delta >= 0 ? '+' : ''}{d.abs_delta.toFixed(3)}{d.rel_delta_pct != null && ` (${d.rel_delta_pct >= 0 ? '+' : ''}${d.rel_delta_pct.toFixed(1)}%)`}
                  </span>
                </div>
              ))}
            </div>
          </Card>

          {res.answers && (
            <Card>
              <div className="border-b border-line px-4 py-2 text-[13px] font-semibold">End-to-end answer quality (configuration D + context management + citation validation)</div>
              <div className="grid grid-cols-2 gap-px bg-line sm:grid-cols-3 lg:grid-cols-5">
                {Object.entries(res.answers.summary).filter(([k, v]) => k !== 'n_questions' && (v === null || typeof v === 'number')).map(([k, v]) => (
                  <div key={k} className="bg-white px-3 py-2.5">
                    <div className="text-[11px] text-subtle">{k.replace(/_/g, ' ')}</div>
                    <div className="score-badge mt-0.5 text-[15px] text-ink">{v == null ? 'n/a' : k.startsWith('latency') ? `${Number(v).toFixed(0)} ms` : /_rate$|accuracy|precision|recall|faithfulness/.test(k) ? Number(v).toFixed(3) : String(v)}</div>
                  </div>
                ))}
              </div>
            </Card>
          )}

          <Card>
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2">
              <div className="text-[13px] font-semibold">Per-query results</div>
              <Select label="Configuration" value={config} onChange={setConfig} options={configs.map((c) => ({ value: c, label: CONFIG_LABEL[c] ?? c }))} />
            </div>
            <div className="max-h-[560px] overflow-y-auto">
              <table className="w-full text-[12.5px]">
                <thead className="sticky top-0 bg-slate-50 text-subtle">
                  <tr>
                    <th className="px-3 py-1.5 text-left font-medium">ID</th>
                    <th className="px-3 py-1.5 text-left font-medium">Question</th>
                    <th className="px-2 py-1.5 text-left font-medium">Category</th>
                    <th className="px-2 py-1.5 text-right font-medium">1st relevant</th>
                    <th className="px-2 py-1.5 text-right font-medium">MRR</th>
                    <th className="px-2 py-1.5 text-right font-medium">nDCG@5</th>
                    <th className="px-2 py-1.5 text-right font-medium">Answer</th>
                  </tr>
                </thead>
                <tbody>
                  {res.retrieval[config]?.per_query.map((p) => {
                    const ans = res.answers?.per_query.find((a) => a.id === p.id)
                    return (
                      <Fragment key={p.id}>
                        <tr onClick={() => setOpen(open === p.id ? null : p.id)} className={cx('cursor-pointer border-t border-line hover:bg-slate-50', p.metrics['hit@5'] === 0 && 'bg-red-50/50')}>
                          <td className="policy-id px-3 py-1.5">{p.id}</td>
                          <td className="px-3 py-1.5 text-ink">{p.query}</td>
                          <td className="px-2 py-1.5 text-subtle">{p.category}</td>
                          <td className="score-badge px-2 py-1.5 text-right">{p.first_relevant_rank ?? '—'}</td>
                          <td className="score-badge px-2 py-1.5 text-right">{p.metrics.mrr.toFixed(2)}</td>
                          <td className="score-badge px-2 py-1.5 text-right">{p.metrics['ndcg@5'].toFixed(2)}</td>
                          <td className="px-2 py-1.5 text-right">{ans ? <Badge color={ans.abstention_correct && (ans.key_fact_recall ?? 1) === 1 ? 'teal' : 'amber'}>{ans.answered ? 'answered' : 'abstained'}</Badge> : '—'}</td>
                        </tr>
                        {open === p.id && (
                          <tr className="bg-slate-50/60">
                            <td colSpan={7} className="px-4 py-2.5">
                              <div className="mb-1 text-[11px] text-subtle">Top 5 (grade 2 = answer-bearing, 1 = supporting)</div>
                              <ol className="space-y-0.5">
                                {p.top5.map((t, i) => (
                                  <li key={t.chunk_id} className="flex gap-2 text-[12px]">
                                    <span className="score-badge w-4 text-subtle">{i + 1}</span>
                                    <Badge color={t.grade === 2 ? 'teal' : t.grade === 1 ? 'blue' : 'slate'}>g{t.grade}</Badge>
                                    <span className="policy-id">{t.policy_id} v{t.version}</span>
                                    <span className="truncate text-muted">{t.section}</span>
                                  </li>
                                ))}
                              </ol>
                              {ans && <pre className="mt-2 whitespace-pre-wrap rounded-md border border-line bg-white p-2 font-sans text-[12px] text-ink">{ans.answer}</pre>}
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}
    </>
  )
}
