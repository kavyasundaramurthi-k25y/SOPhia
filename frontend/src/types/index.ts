export type Role = 'employee' | 'admin' | 'developer' | 'demo'
export type Department = 'HR & Benefits' | 'IT Security' | 'Finance' | 'Operations'
export type DepartmentScope = 'All' | Department
export type VersionScope = 'auto' | 'active' | 'all' | 'historical'

export interface User {
  username: string
  display_name: string
  role: Role
  department: Department
  departments: Department[]
  email?: string | null
  must_change_password?: boolean | null
}

export interface DocumentInfo {
  id: string
  title: string
  policy_id: string
  version: string
  effective_date: string | null
  department: Department
  category: string
  owner: string | null
  status: 'active' | 'superseded' | 'scheduled' | 'draft' | 'processing'
  visibility: 'public' | 'restricted'
  supersedes: string | null
  filename: string
  file_type: string
  page_count: number
  chunk_count: number
  processing_status: string
  processing_error: string | null
  processing_log: { stage: string; at: string; ms: number; detail?: string }[]
  extraction_stats: Record<string, unknown>
  uploaded_by: string | null
  created_at: string
  indexed_at: string | null
}

export interface Block {
  type: 'heading' | 'paragraph' | 'list_item' | 'table'
  text: string
  page: number
  level: number
  section: string
}

export interface PageData {
  page_number: number
  text: string
  blocks: Block[]
}

export interface ChunkData {
  id: string
  position: number
  text: string
  page_number: number
  page_end: number
  section: string
  clause_ids?: string[]
  token_count: number
  has_table: boolean
  qdrant_point_id: string
}

export interface Citation {
  n: number
  chunk_id: string
  document_id: string
  title: string
  policy_id: string
  version: string
  status: string
  effective_date: string | null
  department: string
  owner: string | null
  page: number
  page_end: number
  section: string
  subsection?: string | null
  clause_id?: string | null
  text: string
  highlights: string[]
  rerank_score: number | null
  fused_rank: number | null
}

export interface RetrievedHit {
  chunk_id: string
  document_id: string
  title: string
  policy_id: string
  version: string
  status: string
  department: string
  effective_date: string | null
  page: number
  page_end: number
  section: string
  text: string
  score: number
  rank: number
  dense_rank: number | null
  dense_score: number | null
  sparse_rank: number | null
  sparse_score: number | null
  fused_rank: number | null
  fused_score: number | null
  rerank_score: number | null
  rerank_rank: number | null
  n?: number | null
}

export interface Claim {
  text: string
  citations: number[]
  supported: boolean
  factual: boolean
  reason: string
}

export type AnswerState = 'ANSWERABLE' | 'PARTIALLY_ANSWERABLE' | 'UNANSWERABLE' | 'CONFLICTED' | 'WRONG_VERSION' | 'UNAUTHORIZED'

export interface Answerability {
  status: AnswerState
  explanation: string
  supported: string[]
  missing: string[]
  /** The date or version named in the question, in words */
  asked_about?: string | null
}

export interface ChatResponse {
  query_id: string
  question: string
  answer: string
  status: 'verified' | 'partially_verified' | 'unverified' | 'abstained'
  abstained: boolean
  abstain_reason: string | null
  verification: string | null
  /** Missing in answers stored by earlier versions */
  answerability?: Answerability
  evidence_strength?: { level: 'strong' | 'moderate' | 'limited' | 'none'; reason: string }
  citations: Citation[]
  claims: Claim[]
  faithfulness: number
  validation_issues: string[]
  conflicts: { description: string; sources: number[]; statements: string[] }[]
  version_notes: string[]
  safety_notes: string[]
  intent: string
  version_scope: string
  department_scope: string
  sources: RetrievedHit[]
  follow_ups: string[]
  retrieval: {
    timings_ms: Record<string, number>
    config: Record<string, unknown>
    dense_candidates: number
    sparse_candidates: number
    fused_candidates: number
    evidence_tokens: number
    coverage: number
  }
  generation: { mode: string; provider: string; model: string | null; latency_ms: number; fallback_reason?: string }
  latency_ms: number
}

export interface HistoryItem {
  id: string
  question: string
  created_at: string
  abstained: boolean
  verified: boolean
  department_scope: string | null
}

export interface SearchResult {
  query: string
  mode: string
  final: RetrievedHit[]
  dense: RetrievedHit[]
  sparse: RetrievedHit[]
  fused: RetrievedHit[]
  reranked: RetrievedHit[]
  timings_ms: Record<string, number>
  config: Record<string, unknown>
  version_scope: string
}

export interface Health {
  status: string
  version: string
  token_counter: string
  /** "real" when the transformer embedding model and cross-encoder are loaded and passed an inference probe */
  models?: 'real' | 'fallback'
  components: Record<string, { status: string; detail: unknown; latency_ms: number }>
}
