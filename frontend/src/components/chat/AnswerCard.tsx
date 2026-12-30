import { motion } from 'framer-motion'
import { AlertTriangle, BadgeCheck, CalendarX2, Check, CircleDashed, Copy, Info, Lock, Scale, RefreshCw, ShieldAlert, ThumbsDown, ThumbsUp } from 'lucide-react'
import { useState } from 'react'
import { fadeUp } from '../../animations/motion'
import { api } from '../../services/api'
import type { AnswerState, ChatResponse, Citation } from '../../types'
import { Badge, cx } from '../shared/ui'
import { AnswerMarkdown } from './AnswerMarkdown'
import { SourcesAccordion } from './SourcesAccordion'

export function VerificationBadge({ r }: { r: ChatResponse }) {
  if (r.status === 'verified')
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-200 bg-verify-soft px-2.5 py-1 text-xs font-medium text-verify">
        <BadgeCheck className="h-3.5 w-3.5" /> {r.verification}
      </span>
    )
  if (r.status === 'partially_verified')
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800">
        <AlertTriangle className="h-3.5 w-3.5" /> Partially verified
      </span>
    )
  return null
}

const STATES: Record<Exclude<AnswerState, 'ANSWERABLE'>, { label: string; icon: typeof Info; tone: string }> = {
  PARTIALLY_ANSWERABLE: { label: 'Partially answered', icon: CircleDashed, tone: 'border-amber-200 bg-amber-50 text-amber-800' },
  CONFLICTED: { label: 'Conflicting policies', icon: Scale, tone: 'border-orange-300 bg-orange-50 text-orange-800' },
  WRONG_VERSION: { label: 'No policy for that date or version', icon: CalendarX2, tone: 'border-blue-200 bg-brand-soft text-brand' },
  UNAUTHORIZED: { label: 'No access', icon: Lock, tone: 'border-red-200 bg-red-50 text-red-700' },
  UNANSWERABLE: { label: 'Insufficient evidence', icon: Info, tone: 'border-line bg-slate-50 text-muted' },
}

/** What kind of answer this is. A full answer needs no label beyond its verification. */
export function StateBadge({ r }: { r: ChatResponse }) {
  const state = r.answerability?.status ?? (r.abstained ? 'UNANSWERABLE' : 'ANSWERABLE')
  if (state === 'ANSWERABLE')
    return <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-200 bg-white px-2.5 py-1 text-xs font-medium text-verify"><Check className="h-3.5 w-3.5" /> Answered</span>
  const { label, icon: Icon, tone } = STATES[state]
  return <span className={cx('inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium', tone)}><Icon className="h-3.5 w-3.5" /> {label}</span>
}

export function AnswerCard({ r, onCite, onFollowUp, onRegenerate }: { r: ChatResponse; onCite: (c: Citation) => void; onFollowUp: (q: string) => void; onRegenerate: () => void }) {
  const [copied, setCopied] = useState(false)
  const [rating, setRating] = useState<'up' | 'down' | null>(null)

  const copy = async () => {
    const refs = r.citations.map((c) => `[${c.n}] ${c.title} (${c.policy_id} v${c.version}), p. ${c.page}, ${c.section}`).join('\n')
    try {
      await navigator.clipboard.writeText(`${r.answer.replace(/\*\*/g, '')}\n\nSources:\n${refs}`)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      setCopied(false)
    }
  }
  const rate = (v: 'up' | 'down') => {
    setRating(v)
    api.feedback(r.query_id, v).catch(() => setRating(null))
  }
  const unsupported = r.claims.filter((c) => c.factual && !c.supported)

  return (
    <motion.article {...fadeUp} className="rounded-xl border border-line bg-white px-5 py-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <StateBadge r={r} />
        <VerificationBadge r={r} />
        {r.generation.mode === 'extractive' && !r.abstained && (
          <Badge color="slate">Quoted from policy text</Badge>
        )}
        {r.evidence_strength && !r.abstained && (
          <span title={r.evidence_strength.reason}>
            <Badge color={r.evidence_strength.level === 'strong' ? 'teal' : 'amber'}>{r.evidence_strength.level.charAt(0).toUpperCase() + r.evidence_strength.level.slice(1)} evidence</Badge>
          </span>
        )}
        {r.answerability?.asked_about && <Badge color="blue">Asked about {r.answerability.asked_about}</Badge>}
        {r.intent !== 'current' && !r.abstained && <Badge color="blue">{r.intent === 'historical' ? 'Historical versions included' : 'Version comparison'}</Badge>}
      </div>

      <AnswerMarkdown text={r.answer} citations={r.citations} onCite={onCite} />

      {r.abstained && r.abstain_reason && (
        <p className="mt-2 rounded-lg bg-slate-50 px-3 py-2 text-[13px] text-muted">
          <span className="font-medium text-ink">Why: </span>
          {r.abstain_reason}
        </p>
      )}
      {r.version_notes.length > 0 && !r.version_notes.every((n) => r.answer.includes(n)) && (
        <div className="mt-2 flex items-start gap-2 rounded-lg border border-blue-100 bg-brand-soft px-3 py-2 text-[13px] text-ink">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand" />
          <div className="space-y-1">{r.version_notes.map((n) => <p key={n}>{n}</p>)}</div>
        </div>
      )}
      {r.conflicts.length > 0 && !r.answer.includes('Conflicting policies') && (
        <div className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[13px] text-amber-900">
          {r.conflicts.map((c, i) => <div key={i}>{c.description}</div>)}
        </div>
      )}
      {unsupported.length > 0 && (
        <div className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[13px] text-amber-900">
          <div className="font-medium">Not verified against the sources:</div>
          <ul className="mt-1 list-disc pl-5">{unsupported.map((c, i) => <li key={i}>{c.text}</li>)}</ul>
        </div>
      )}
      {r.safety_notes.length > 0 && (
        <div className="mt-2 flex items-start gap-2 rounded-lg border border-line bg-slate-50 px-3 py-2 text-[12px] text-muted">
          <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-subtle" />
          <div>{r.safety_notes.join(' ')}</div>
        </div>
      )}

      {r.citations.length > 0 && (
        <div className="mt-4">
          <div className="mb-1.5 text-xs font-medium text-subtle">Sources</div>
          <div className="flex flex-wrap gap-2">
            {r.citations.map((c) => (
              <button
                key={c.n}
                onClick={() => onCite(c)}
                className="group flex max-w-full items-center gap-2 rounded-lg border border-line bg-white px-2.5 py-1.5 text-left hover:border-verify/50 hover:bg-verify-soft"
              >
                <span className="font-mono text-[11px] font-medium text-verify">[{c.n}]</span>
                <span className="truncate text-[13px] text-ink">{c.title}</span>
                <span className="policy-id shrink-0 text-[11px] text-subtle">{c.policy_id} · v{c.version} · p.{c.page}</span>
                <span className="hidden shrink-0 text-[11px] text-subtle sm:inline">{c.section.split(' > ').pop()}{c.effective_date && ` · from ${c.effective_date}`}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      <SourcesAccordion sources={r.sources} citations={r.citations} onOpen={onCite} abstained={r.abstained} />

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1">
          <ActionButton label={copied ? 'Copied' : 'Copy answer'} onClick={copy} icon={copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />} />
          <ActionButton label="Regenerate" onClick={onRegenerate} icon={<RefreshCw className="h-3.5 w-3.5" />} />
          <ActionButton label="Helpful" active={rating === 'up'} onClick={() => rate('up')} icon={<ThumbsUp className="h-3.5 w-3.5" />} iconOnly />
          <ActionButton label="Not helpful" active={rating === 'down'} onClick={() => rate('down')} icon={<ThumbsDown className="h-3.5 w-3.5" />} iconOnly />
        </div>
        <span className="score-badge text-[11px] text-subtle">
          {Math.round(r.latency_ms)} ms · {r.retrieval.dense_candidates} dense + {r.retrieval.sparse_candidates} BM25 candidates
        </span>
      </div>

      {r.follow_ups.length > 0 && (
        <div className="mt-3 border-t border-line pt-3">
          <div className="mb-1.5 text-xs font-medium text-subtle">Related questions</div>
          <div className="flex flex-wrap gap-2">
            {r.follow_ups.map((q) => (
              <button key={q} onClick={() => onFollowUp(q)} className="rounded-full border border-line bg-white px-3 py-1 text-[13px] text-muted hover:border-brand/40 hover:text-brand">
                {q}
              </button>
            ))}
          </div>
        </div>
      )}
    </motion.article>
  )
}

function ActionButton({ label, onClick, icon, active, iconOnly }: { label: string; onClick: () => void; icon: React.ReactNode; active?: boolean; iconOnly?: boolean }) {
  return (
    <button
      onClick={onClick}
      aria-label={label}
      title={label}
      aria-pressed={active}
      className={cx('inline-flex h-7 items-center gap-1.5 rounded-md px-2 text-xs text-muted hover:bg-slate-100 hover:text-ink', active && 'bg-brand-soft text-brand')}
    >
      {icon}
      {!iconOnly && label}
    </button>
  )
}
