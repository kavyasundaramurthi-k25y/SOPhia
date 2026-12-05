import axios, { AxiosError } from 'axios'
import type {
  ChatResponse,
  ChunkData,
  DepartmentScope,
  DocumentInfo,
  Health,
  HistoryItem,
  PageData,
  SearchResult,
  User,
  VersionScope,
} from '../types'

const TOKEN_KEY = 'sophia.token'

export const http = axios.create({
  baseURL: `${import.meta.env.VITE_API_URL ?? ''}/api/v1`,
  timeout: 120_000,
})

let token: string | null = null
try {
  token = localStorage.getItem(TOKEN_KEY)
} catch {
  token = null
}

export function setToken(t: string | null) {
  token = t
  try {
    if (t) localStorage.setItem(TOKEN_KEY, t)
    else localStorage.removeItem(TOKEN_KEY)
  } catch {
    /* storage unavailable – keep the token in memory */
  }
}

export const getToken = () => token

http.interceptors.request.use((cfg) => {
  if (token) cfg.headers.Authorization = `Bearer ${token}`
  return cfg
})

export function errorMessage(err: unknown): string {
  if (err instanceof AxiosError) {
    const data = err.response?.data as { message?: string; details?: { field: string; message: string }[] } | undefined
    if (data?.details && Array.isArray(data.details) && data.details.length)
      return `${data.message}: ${data.details.map((d) => `${d.field} ${d.message}`).join(', ')}`
    if (data?.message) return data.message
    if (err.code === 'ECONNABORTED') return 'The request timed out.'
    if (!err.response) return 'Cannot reach the SOPhia server.'
    return `Request failed (${err.response.status})`
  }
  return err instanceof Error ? err.message : 'Unexpected error'
}

export const api = {
  login: (username: string) => http.post<{ token: string; user: User }>('/auth/login', { username }).then((r) => r.data),
  me: () => http.get<User>('/auth/me').then((r) => r.data),
  users: () => http.get<User[]>('/auth/users').then((r) => r.data),

  ask: (question: string, department: DepartmentScope, version_scope: VersionScope) =>
    http.post<ChatResponse>('/chat/query', { question, department, version_scope }).then((r) => r.data),
  history: () => http.get<HistoryItem[]>('/chat/history').then((r) => r.data),
  historyItem: (id: string) => http.get<ChatResponse>(`/chat/history/${id}`).then((r) => r.data),
  feedback: (query_id: string, rating: 'up' | 'down', comment?: string) =>
    http.post('/feedback', { query_id, rating, comment }).then((r) => r.data),

  documents: (params: Record<string, string | undefined> = {}) =>
    http.get<DocumentInfo[]>('/documents', { params }).then((r) => r.data),
  document: (id: string) => http.get<DocumentInfo>(`/documents/${encodeURIComponent(id)}`).then((r) => r.data),
  pages: (id: string) => http.get<PageData[]>(`/documents/${encodeURIComponent(id)}/pages`).then((r) => r.data),
  chunks: (id: string) => http.get<ChunkData[]>(`/documents/${encodeURIComponent(id)}/chunks`).then((r) => r.data),
  versions: (id: string) =>
    http
      .get<{ id: string; version: string; effective_date: string | null; status: string; title: string }[]>(
        `/documents/${encodeURIComponent(id)}/versions`,
      )
      .then((r) => r.data),
  related: (id: string) =>
    http
      .get<{ id: string; title: string; policy_id: string; version: string; department: string; relation: string }[]>(
        `/documents/${encodeURIComponent(id)}/related`,
      )
      .then((r) => r.data),
  fileUrl: (id: string) => `${http.defaults.baseURL}/documents/${encodeURIComponent(id)}/file`,
  downloadFile: (id: string) =>
    http.get(`/documents/${encodeURIComponent(id)}/file`, { responseType: 'blob' }).then((r) => r.data as Blob),
  upload: (file: File, onProgress: (pct: number) => void, meta: Record<string, string> = {}) => {
    const fd = new FormData()
    fd.append('file', file)
    Object.entries(meta).forEach(([k, v]) => v && fd.append(k, v))
    return http
      .post<DocumentInfo>('/documents/upload', fd, {
        onUploadProgress: (e) => e.total && onProgress(Math.round((e.loaded / e.total) * 100)),
      })
      .then((r) => r.data)
  },
  reindex: (id: string) => http.post<DocumentInfo>(`/documents/${encodeURIComponent(id)}/reindex`).then((r) => r.data),
  activate: (id: string) => http.post<DocumentInfo>(`/documents/${encodeURIComponent(id)}/activate`).then((r) => r.data),
  remove: (id: string) => http.delete(`/documents/${encodeURIComponent(id)}`),
  compare: (oldId: string, newId: string) =>
    http.get('/documents/compare', { params: { old: oldId, new: newId } }).then((r) => r.data as CompareResult),

  search: (body: Record<string, unknown>) => http.post<SearchResult>('/retrieval/search', body).then((r) => r.data),
  evaluation: (split: 'golden' | 'holdout', source: 'reference' | 'live' = 'reference') =>
    http.get<EvalResults>('/retrieval/evaluation', { params: { split, source } }).then((r) => r.data),
  runEvaluation: (split: 'golden' | 'holdout') =>
    http.post<EvalResults>('/retrieval/evaluate', { split, with_answers: true }, { timeout: 600_000 }).then((r) => r.data),

  analytics: () => http.get<AnalyticsOverview>('/analytics/overview').then((r) => r.data),
  retrievalActivity: () => http.get<RetrievalActivity>('/analytics/retrieval').then((r) => r.data),
  health: () => http.get<Health>('/system/health').then((r) => r.data),
  metrics: () => http.get<SystemMetrics>('/system/metrics').then((r) => r.data),
}

export interface CompareChange {
  type: 'added' | 'removed' | 'modified'
  section: string
  old_text?: string
  new_text?: string
  old_page?: number
  new_page?: number
  similarity?: number
  diff?: { op: 'equal' | 'insert' | 'delete'; text: string }[]
}

export interface CompareResult {
  old: { document_id: string; title: string; policy_id: string; version: string; effective_date: string | null; status: string }
  new: { document_id: string; title: string; policy_id: string; version: string; effective_date: string | null; status: string }
  summary: { added: number; removed: number; modified: number }
  changes: CompareChange[]
  old_sections: { section: string; text: string }[]
  new_sections: { section: string; text: string }[]
}

export interface EvalAggregate {
  [metric: string]: number
}

export interface EvalPerQuery {
  id: string
  category: string
  query: string
  metrics: Record<string, number>
  latency_ms: number
  first_relevant_rank: number | null
  top5: { chunk_id: string; grade: number; section: string; policy_id: string; version: string; score: number }[]
  relevant: string[]
}

export interface EvalResults {
  run_at: string
  split?: string
  source?: string
  dataset: string
  n_questions: number
  n_retrieval_questions: number
  corpus: { documents: number; chunks: number }
  environment: Record<string, unknown>
  label_problems: string[]
  retrieval: Record<string, { mode: string; aggregate: EvalAggregate; per_query: EvalPerQuery[]; by_category: Record<string, { n: number; mrr: number; 'hit@5': number; 'ndcg@5': number }>; failures: EvalPerQuery[] }>
  improvements: { comparison: string; metric: string; new: number; base: number; abs_delta: number; rel_delta_pct: number | null }[]
  answers: {
    summary: Record<string, number | null>
    per_query: {
      id: string
      category: string
      query: string
      expected: string
      answered: boolean
      status: string
      abstention_correct: boolean
      key_fact_recall: number | null
      missing_facts: string[]
      citation_precision: number | null
      answer: string
      cited: string[]
      abstain_reason: string | null
    }[]
    failures: { id: string; query: string; category: string; expected: string; answered: boolean; missing_facts: string[]; status: string }[]
  } | null
  duration_s: number
}

export interface AnalyticsOverview {
  data_source: string
  documents: { total: number; active: number; superseded: number; processing: number; failed: number; chunks: number; by_department: Record<string, number> }
  queries: {
    total: number
    last_7_days: number
    abstained: number
    verified: number
    with_conflicts: number
    abstention_rate: number | null
    avg_latency_ms: number | null
    daily: { date: string; queries: number; abstained: number }[]
  }
  top_policies: { policy_id: string; title: string; count: number }[]
  departments: { department: string; count: number }[]
  categories: { category: string; count: number }[]
  insufficient_evidence: { question: string; created_at: string; reason: string | null }[]
  feedback: { up: number; down: number; recent_negative: { query_id: string; comment: string | null; created_at: string }[] }
}

export interface RetrievalActivity {
  recent: { id: string; question: string; created_at: string; latency_ms: number; retrieval_ms: number; status: string; coverage: number | null; top_rerank: number | null; n_citations: number }[]
  retrieval_latency_ms: { mean: number | null; p50: number | null; p95: number | null }
  status_breakdown: Record<string, number>
  processing_errors: { document_id: string | null; stage: string; message: string; created_at: string }[]
}

export interface SystemMetrics {
  uptime_s: number
  requests: number
  server_errors: number
  routes: Record<string, { count: number; mean_ms: number; p50_ms: number; p95_ms: number }>
}
