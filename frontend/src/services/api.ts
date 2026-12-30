import axios, { AxiosError } from 'axios'
import type {
  ChatResponse,
  ChunkData,
  Department,
  DepartmentScope,
  DocumentInfo,
  Health,
  HistoryItem,
  PageData,
  Role,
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

/** Raised when a session ends on the server (expired token, deactivated account). */
export const SESSION_ENDED = 'sophia:session-ended'
function endSession() {
  if (!token) return
  setToken(null)
  window.dispatchEvent(new Event(SESSION_ENDED))
}
http.interceptors.response.use(undefined, (err) => {
  if (err instanceof AxiosError && err.response?.status === 401 && !err.config?.url?.startsWith('/auth/login')) endSession()
  return Promise.reject(err)
})

export type AskStage = 'retrieving' | 'selecting' | 'generating' | 'verifying'

/** Ask over server-sent events: progress stages first, then the verified answer. */
async function askStream(question: string, department: DepartmentScope, version_scope: VersionScope, onStage?: (s: AskStage) => void): Promise<ChatResponse> {
  let res: Response
  try {
    res = await fetch(`${http.defaults.baseURL}/chat/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: JSON.stringify({ question, department, version_scope }),
    })
  } catch {
    throw new Error('Cannot reach the SOPhia server.')
  }
  if (!res.ok || !res.body) {
    if (res.status === 401) endSession()
    const body = (await res.json().catch(() => null)) as { message?: string } | null
    throw new Error(body?.message ?? `Request failed (${res.status})`)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    buffer += decoder.decode(value, { stream: !done })
    let end: number
    while ((end = buffer.indexOf('\n\n')) >= 0) {
      const lines = buffer.slice(0, end).split('\n')
      buffer = buffer.slice(end + 2)
      const event = lines.find((l) => l.startsWith('event: '))?.slice(7)
      const data = lines.find((l) => l.startsWith('data: '))?.slice(6)
      if (!event || !data) continue
      const parsed = JSON.parse(data)
      if (event === 'stage') onStage?.(parsed.stage)
      else if (event === 'answer') return parsed as ChatResponse
      else if (event === 'error') throw new Error(parsed.message)
    }
    if (done) throw new Error('The connection closed before the answer was complete.')
  }
}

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
  authConfig: () => http.get<{ mode: 'demo' | 'password' }>('/auth/config').then((r) => r.data),
  login: (username: string, password?: string) => http.post<{ token: string; user: User }>('/auth/login', { username, password }).then((r) => r.data),
  me: () => http.get<User>('/auth/me').then((r) => r.data),
  users: () => http.get<User[]>('/auth/users').then((r) => r.data),

  accounts: () => http.get<Account[]>('/auth/accounts').then((r) => r.data),
  createAccount: (body: { username: string; display_name: string; password: string; role: Role; department: Department; departments: Department[] }) =>
    http.post<Account>('/auth/accounts', body).then((r) => r.data),
  updateAccount: (username: string, body: { active?: boolean; password?: string }) =>
    http.patch<Account>(`/auth/accounts/${encodeURIComponent(username)}`, body).then((r) => r.data),

  ask: askStream,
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
  evaluation: (split: EvalSplit, source: EvalSource = 'reference') =>
    http.get<EvalResults>('/retrieval/evaluation', { params: { split, source } }).then((r) => r.data),
  runEvaluation: (split: 'golden' | 'holdout') =>
    http.post<EvalResults>('/retrieval/evaluate', { split, with_answers: true }, { timeout: 600_000 }).then((r) => r.data),

  dashboard: () => http.get<DashboardData>('/analytics/dashboard').then((r) => r.data),
  analytics: () => http.get<AnalyticsOverview>('/analytics/overview').then((r) => r.data),
  retrievalActivity: () => http.get<RetrievalActivity>('/analytics/retrieval').then((r) => r.data),
  health: () => http.get<Health>('/system/health').then((r) => r.data),
  metrics: () => http.get<SystemMetrics>('/system/metrics').then((r) => r.data),
}

export interface Account extends User {
  active: boolean
}

export type EvalSplit = 'golden' | 'holdout' | 'holdout_v2' | 'holdout_v3'
export type EvalSource = 'reference' | 'live' | 'offline'

export interface DailyUsage {
  date: string
  queries: number
  answered: number
  abstained: number
  avg_latency_ms: number | null
}

export interface DashboardData {
  scope: 'system' | 'personal'
  documents: { total: number; active: number; superseded: number; scheduled: number; failed: number; chunks: number; by_department: Record<string, number> }
  queries: { total: number; answered: number; verified: number; answer_rate: number | null; avg_latency_ms: number | null; p95_latency_ms: number | null; daily: DailyUsage[] }
  recent_activity: { type: 'query' | 'document'; id: string; title: string; at: string; status: string }[]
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
    daily: DailyUsage[]
  }
  top_policies: { policy_id: string; title: string; count: number }[]
  departments: { department: string; count: number }[]
  asking_departments: { department: string; count: number }[]
  citations: { answers: number; fully_verified_rate: number | null; claims_checked: number; claims_supported_rate: number | null; answers_with_invalid_citations_removed: number }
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
