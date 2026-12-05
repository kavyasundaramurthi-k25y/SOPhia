import type { ChatResponse, DocumentInfo, PageData, User } from '../types'

export const ana: User = { username: 'ana.employee', display_name: 'Ana Mehta', role: 'employee', department: 'Operations', departments: ['Operations'] }
export const admin: User = { username: 'admin', display_name: 'Priya Admin', role: 'admin', department: 'Operations', departments: ['HR & Benefits', 'IT Security', 'Finance', 'Operations'] }

export const answer: ChatResponse = {
  query_id: 'q1234567890', question: 'What is the international travel per diem limit?',
  answer: 'International - standard — Per diem (USD per day): **95**. [1]\n\n- Approval is required at least 14 days before departure. [2]',
  status: 'verified', abstained: false, abstain_reason: null, verification: 'Verified from 1 official policy',
  citations: [
    { n: 1, chunk_id: 'FIN-POL-003_v4.0::c0003', document_id: 'FIN-POL-003_v4.0', title: 'Travel and Expense Policy', policy_id: 'FIN-POL-003', version: '4.0', status: 'active', effective_date: '2025-01-01', department: 'Finance', owner: 'Corporate Controller', page: 1, page_end: 1, section: '3. Per Diem Allowances', text: '| Travel type | Per diem |\n|---|---|\n| International - standard | 95 |', highlights: ['| International - standard | 95 |'], rerank_score: 0.64, fused_rank: 1 },
    { n: 2, chunk_id: 'FIN-POL-003_v4.0::c0002', document_id: 'FIN-POL-003_v4.0', title: 'Travel and Expense Policy', policy_id: 'FIN-POL-003', version: '4.0', status: 'active', effective_date: '2025-01-01', department: 'Finance', owner: 'Corporate Controller', page: 1, page_end: 1, section: '2. Travel Approval', text: 'Approval is required at least 14 days before departure.', highlights: ['Approval is required at least 14 days before departure.'], rerank_score: 0.49, fused_rank: 2 },
  ],
  claims: [], faithfulness: 1, validation_issues: [], conflicts: [], version_notes: [], safety_notes: [],
  intent: 'current', version_scope: 'active', department_scope: 'All',
  sources: [{ chunk_id: 'FIN-POL-003_v4.0::c0003', document_id: 'FIN-POL-003_v4.0', title: 'Travel and Expense Policy', policy_id: 'FIN-POL-003', version: '4.0', status: 'active', department: 'Finance', effective_date: '2025-01-01', page: 1, page_end: 1, section: '3. Per Diem Allowances', text: 'Per diem table', score: 0.64, rank: 1, dense_rank: 1, dense_score: 0.7, sparse_rank: 1, sparse_score: 18.5, fused_rank: 1, fused_score: 0.033, rerank_score: 0.64, rerank_rank: 1 }],
  follow_ups: ['What does the Travel and Expense Policy say about air travel?'],
  retrieval: { timings_ms: { total: 30 }, config: {}, dense_candidates: 30, sparse_candidates: 25, fused_candidates: 20, evidence_tokens: 300, coverage: 1 },
  generation: { mode: 'extractive', provider: 'none', model: null, latency_ms: 5 }, latency_ms: 42,
}

export const pages: PageData[] = [{
  page_number: 1, text: '', blocks: [
    { type: 'heading', text: '3. Per Diem Allowances', page: 1, level: 1, section: '3. Per Diem Allowances' },
    { type: 'table', text: '| Travel type | Per diem |\n|---|---|\n| Domestic | 60 |\n| International - standard | 95 |', page: 1, level: 0, section: '3. Per Diem Allowances' },
  ],
}]

export const doc: DocumentInfo = {
  id: 'FIN-POL-003_v4.0', title: 'Travel and Expense Policy', policy_id: 'FIN-POL-003', version: '4.0', effective_date: '2025-01-01',
  department: 'Finance', category: 'Policy', owner: 'Corporate Controller', status: 'active', visibility: 'public', supersedes: null,
  filename: 'FIN-POL-003.pdf', file_type: 'pdf', page_count: 2, chunk_count: 8, processing_status: 'ready', processing_error: null,
  processing_log: [], extraction_stats: {}, uploaded_by: 'seed', created_at: '2026-01-01T00:00:00Z', indexed_at: '2026-01-01T00:00:00Z',
}
