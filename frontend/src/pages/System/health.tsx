import { AlertTriangle, CheckCircle2, CircleMinus, XCircle } from 'lucide-react'

export const COMPONENT_LABELS: Record<string, string> = {
  api: 'FastAPI backend', database: 'Application database', qdrant: 'Qdrant vector database', embedding_model: 'Dense embedding model',
  sparse_model: 'BM25 sparse encoder', hybrid_retrieval: 'Hybrid retrieval (RRF)', reranker: 'Reranker', evidence_model: 'Evidence model', llm: 'LLM provider',
  indexing: 'Document processing pipeline',
}

export const STATUS_LABELS: Record<string, string> = { ok: 'Healthy', degraded: 'Degraded', error: 'Unavailable', not_configured: 'Not configured' }

export function HealthIcon({ status }: { status: string }) {
  const label = STATUS_LABELS[status] ?? status
  const cls = 'h-4 w-4 shrink-0'
  if (status === 'ok') return <CheckCircle2 role="img" aria-label={label} className={`${cls} text-verify`} />
  if (status === 'degraded') return <AlertTriangle role="img" aria-label={label} className={`${cls} text-amber-600`} />
  if (status === 'not_configured') return <CircleMinus role="img" aria-label={label} className={`${cls} text-slate-400`} />
  return <XCircle role="img" aria-label={label} className={`${cls} text-red-600`} />
}
