import { AlertTriangle, CheckCircle2, RefreshCw, XCircle } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Badge, Button, Card, ErrorBanner, PageHeader, Spinner, Stat } from '../../components/shared/ui'
import { api, errorMessage, type RetrievalActivity, type SystemMetrics } from '../../services/api'
import type { Health } from '../../types'

const LABELS: Record<string, string> = {
  database: 'Application database', qdrant: 'Qdrant vector database', embedding_model: 'Dense embedding model',
  sparse_model: 'BM25 sparse encoder', reranker: 'Reranker', llm: 'Answer generation', indexing: 'Indexing',
}

export default function System() {
  const [health, setHealth] = useState<Health | null>(null)
  const [metrics, setMetrics] = useState<SystemMetrics | null>(null)
  const [activity, setActivity] = useState<RetrievalActivity | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [checkedAt, setCheckedAt] = useState<Date | null>(null)
  const [loading, setLoading] = useState(false)

  const load = useCallback(() => {
    setLoading(true)
    Promise.all([api.health(), api.metrics(), api.retrievalActivity()])
      .then(([h, m, a]) => { setHealth(h); setMetrics(m); setActivity(a); setCheckedAt(new Date()); setError(null) })
      .catch((e) => setError(errorMessage(e)))
      .finally(() => setLoading(false))
  }, [])
  useEffect(load, [load])

  return (
    <div className="mx-auto max-w-6xl px-6 py-6">
      <PageHeader
        title="System Health"
        description="Measured by the running backend when you load or refresh this page — no simulated telemetry."
        actions={<Button onClick={load} loading={loading} icon={<RefreshCw className="h-3.5 w-3.5" />}>Refresh</Button>}
      />
      {error && <div className="mb-4"><ErrorBanner message={error} onRetry={load} /></div>}
      {!health && !error && <Spinner label="Checking components…" />}
      {health && (
        <>
          <div className="mb-4 flex items-center gap-2 text-sm">
            <Badge color={health.status === 'ok' ? 'teal' : 'amber'}>{health.status === 'ok' ? 'All components operational' : 'Degraded'}</Badge>
            {health.models && <Badge color={health.models === 'real' ? 'teal' : 'amber'}>{health.models === 'real' ? 'sentence-transformers + cross-encoder active' : 'Offline fallback models in use'}</Badge>}
            <span className="text-xs text-subtle">checked {checkedAt?.toLocaleTimeString()} · API v{health.version} · token counter {health.token_counter}</span>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            {Object.entries(health.components).map(([k, c]) => (
              <Card key={k} className="flex items-start gap-3 px-4 py-3">
                {c.status === 'ok' ? <CheckCircle2 className="mt-0.5 h-4 w-4 text-verify" /> : c.status === 'degraded' ? <AlertTriangle aria-label="fallback mode" className="mt-0.5 h-4 w-4 text-amber-600" /> : <XCircle className="mt-0.5 h-4 w-4 text-red-600" />}
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-[13px] font-semibold">{LABELS[k] ?? k}</div>
                    <span className="score-badge text-[11px] text-subtle">{c.latency_ms} ms</span>
                  </div>
                  <Detail value={c.detail} />
                </div>
              </Card>
            ))}
          </div>
        </>
      )}
      {metrics && (
        <>
          <div className="mt-6 grid grid-cols-3 gap-3">
            <Stat label="Process uptime" value={`${Math.floor(metrics.uptime_s / 60)} min`} />
            <Stat label="Requests served" value={metrics.requests} hint="since last restart" />
            <Stat label="Server errors (5xx)" value={metrics.server_errors} />
          </div>
          <Card className="mt-4 overflow-x-auto">
            <div className="border-b border-line px-4 py-2 text-[13px] font-semibold">API latency by route</div>
            <table className="w-full text-[12.5px]">
              <thead className="bg-slate-50 text-subtle"><tr><th className="px-4 py-1.5 text-left font-medium">Route</th><th className="px-2 py-1.5 text-right font-medium">Requests</th><th className="px-2 py-1.5 text-right font-medium">Mean</th><th className="px-2 py-1.5 text-right font-medium">p50</th><th className="px-4 py-1.5 text-right font-medium">p95</th></tr></thead>
              <tbody>
                {Object.entries(metrics.routes).map(([r, v]) => (
                  <tr key={r} className="border-t border-line">
                    <td className="policy-id px-4 py-1.5 text-[11.5px]">{r}</td>
                    <td className="score-badge px-2 py-1.5 text-right">{v.count}</td>
                    <td className="score-badge px-2 py-1.5 text-right">{v.mean_ms} ms</td>
                    <td className="score-badge px-2 py-1.5 text-right">{v.p50_ms} ms</td>
                    <td className="score-badge px-4 py-1.5 text-right">{v.p95_ms} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </>
      )}
      {activity && (
        <Card className="mt-4">
          <div className="border-b border-line px-4 py-2 text-[13px] font-semibold">Processing errors</div>
          {activity.processing_errors.length === 0 ? <p className="px-4 py-3 text-[12.5px] text-subtle">No ingestion errors recorded.</p> : (
            <ul className="divide-y divide-line">
              {activity.processing_errors.map((e, i) => (
                <li key={i} className="px-4 py-2 text-[12.5px]"><span className="policy-id">{e.document_id}</span> · {e.stage}: <span className="text-red-700">{e.message}</span></li>
              ))}
            </ul>
          )}
        </Card>
      )}
    </div>
  )
}

function Detail({ value }: { value: unknown }) {
  if (value && typeof value === 'object')
    return (
      <dl className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-[12px]">
        {Object.entries(value as Record<string, unknown>).map(([k, v]) => (
          <div key={k}><dt className="inline text-subtle">{k}: </dt><dd className="policy-id inline text-[11.5px] text-ink">{String(v)}</dd></div>
        ))}
      </dl>
    )
  return <div className="policy-id mt-1 text-[11.5px] text-muted">{String(value)}</div>
}
