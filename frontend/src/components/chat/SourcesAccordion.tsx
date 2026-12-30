import { AnimatePresence, motion } from 'framer-motion'
import { ChevronDown, FileText } from 'lucide-react'
import { useState } from 'react'
import type { Citation, RetrievedHit } from '../../types'
import { Badge, ScoreBar, cx } from '../shared/ui'

/**
 * Shows the actual backend retrieval for this answer: the original hybrid
 * (RRF) rank next to the reranked order, with both scores labelled as
 * ranking scores (not probabilities).
 */
export function SourcesAccordion({ sources, citations, onOpen, abstained = false }: { sources: RetrievedHit[]; citations: Citation[]; onOpen: (c: Citation) => void; abstained?: boolean }) {
  // With no answer, the closest passages are the useful part: show them straight away
  const [open, setOpen] = useState(abstained)
  const top = sources.slice(0, 3)
  if (!top.length) return null
  const maxRerank = Math.max(...sources.map((s) => s.rerank_score ?? 0))
  const minRerank = Math.min(0, ...sources.map((s) => s.rerank_score ?? 0))
  const maxFused = Math.max(...sources.map((s) => s.fused_score ?? 0))
  const cited = new Map(citations.map((c) => [c.chunk_id, c]))

  return (
    <div className="mt-4 rounded-lg border border-line">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center justify-between px-3.5 py-2.5 text-left text-[13px] font-medium text-muted hover:text-ink"
      >
        <span>{abstained ? 'Closest passages found (not a confirmed answer)' : 'Retrieved Sources & Rerank Score'}</span>
        <span className="flex items-center gap-2 text-xs font-normal text-subtle">
          top {top.length} of {sources.length}
          <ChevronDown className={cx('h-4 w-4 transition-transform', open && 'rotate-180')} />
        </span>
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
            <div className="border-t border-line px-3.5 pb-3 pt-1 text-xs text-subtle">
              Hybrid score = Reciprocal Rank Fusion of dense and BM25 ranks. Rerank score = second-stage relevance score. Both are ranking scores, not probabilities.
            </div>
            <ul className="divide-y divide-line">
              {top.map((s) => {
                const c = cited.get(s.chunk_id)
                return (
                  <li key={s.chunk_id} className="px-3.5 py-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <FileText className="h-3.5 w-3.5 text-subtle" />
                      <span className="text-[13px] font-medium text-ink">{s.title}</span>
                      <Badge mono>{s.policy_id}</Badge>
                      <Badge mono color="slate">v{s.version}</Badge>
                      {s.status !== 'active' && <Badge color="amber">{s.status}</Badge>}
                      <span className="text-xs text-subtle">p. {s.page} · {s.section}</span>
                      {c && <Badge color="teal">cited [{c.n}]</Badge>}
                    </div>
                    <p className="mt-1.5 line-clamp-3 text-[13px] leading-relaxed text-muted">{s.text}</p>
                    <div className="mt-2 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                      <div className="flex items-center gap-2 text-[11px] text-subtle">
                        <span className="w-28">Hybrid rank #{s.fused_rank ?? '—'}</span>
                        <ScoreBar value={s.fused_score} max={maxFused} color="slate" label="RRF score" />
                      </div>
                      <div className="flex items-center gap-2 text-[11px] text-subtle">
                        <span className="w-28">Reranked #{s.rerank_rank ?? s.rank}</span>
                        <ScoreBar value={s.rerank_score} max={maxRerank} min={minRerank} color="verify" label="Rerank score" />
                      </div>
                    </div>
                    <div className="mt-1 text-[11px] text-subtle">
                      Dense rank {s.dense_rank ?? '—'} · BM25 rank {s.sparse_rank ?? '—'}
                      {c && (
                        <button className="ml-3 font-medium text-brand hover:underline" onClick={() => onOpen(c)}>
                          View in document
                        </button>
                      )}
                    </div>
                  </li>
                )
              })}
            </ul>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
