import { AnimatePresence, motion } from 'framer-motion'
import { ArrowRight, ClipboardCheck, Laptop, Plane, Siren } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { fadeUp } from '../../animations/motion'
import { AnswerCard } from '../../components/chat/AnswerCard'
import { QuestionBox } from '../../components/chat/QuestionBox'
import { ErrorBanner } from '../../components/shared/ui'
import { useAuth } from '../../hooks/useAuth'
import { useWorkspace, type Turn } from '../../hooks/useWorkspace'
import { api, errorMessage } from '../../services/api'
import type { VersionScope } from '../../types'

const SAMPLES = [
  { q: 'What is the international travel per diem limit?', icon: Plane, tag: 'Finance' },
  { q: 'What are the steps for production incident escalation?', icon: Siren, tag: 'Operations' },
  { q: 'How many paid leave days are available?', icon: ClipboardCheck, tag: 'HR & Benefits' },
  { q: 'What is the equipment purchase approval process?', icon: Laptop, tag: 'Finance' },
]

const STAGE_TEXT = {
  retrieving: 'Searching policies…',
  selecting: 'Selecting the best evidence…',
  evaluating: 'Checking whether the evidence answers the question…',
  generating: 'Writing the answer…',
  verifying: 'Checking every statement against its source…',
}

export default function Workspace() {
  const { user } = useAuth()
  const { department, setDepartment, turns, setTurns, openCitation, bumpHistory } = useWorkspace()
  const [versionScope, setVersionScope] = useState<VersionScope>('auto')
  const endRef = useRef<HTMLDivElement>(null)
  const busy = turns.some((t) => t.pending)

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'end' })
  }, [turns])

  const ask = async (question: string) => {
    const id = `t-${Date.now()}`
    setTurns((ts) => [...ts, { id, question, pending: true }])
    try {
      const response = await api.ask(question, department, versionScope, (stage) =>
        setTurns((ts) => ts.map((t) => (t.id === id ? { ...t, stage } : t))))
      setTurns((ts) => ts.map((t) => (t.id === id ? { ...t, response, pending: false } : t)))
      bumpHistory()
    } catch (e) {
      setTurns((ts) => ts.map((t) => (t.id === id ? { ...t, error: errorMessage(e), pending: false } : t)))
    }
  }

  const box = (
    <QuestionBox
      onSubmit={ask}
      busy={busy}
      department={department}
      onDepartment={setDepartment}
      versionScope={versionScope}
      onVersionScope={setVersionScope}
      compact={turns.length > 0}
    />
  )

  if (turns.length === 0) {
    return (
      <div className="mx-auto flex min-h-full max-w-3xl flex-col justify-center px-6 py-12">
        <motion.div {...fadeUp}>
          <p className="text-sm font-medium text-brand">Good to see you, {user?.display_name.split(' ')[0]}</p>
          <h1 className="mt-1 text-[28px] font-semibold tracking-tight text-ink">How can I help you today?</h1>
          <p className="mt-2 text-[15px] text-muted">Find answers across your company's policies, procedures and internal guidelines.</p>
          <div className="mt-7">{box}</div>
          <div className="mt-8">
            <div className="mb-2.5 text-xs font-medium text-subtle">Common questions</div>
            <div className="grid gap-2.5 sm:grid-cols-2">
              {SAMPLES.filter((s) => user?.role !== 'demo' || s.tag === user.department).map((s) => (
                <button
                  key={s.q}
                  onClick={() => ask(s.q)}
                  className="group flex items-start gap-3 rounded-xl border border-line bg-white px-4 py-3 text-left hover:border-brand/40 hover:shadow-sm"
                >
                  <s.icon className="mt-0.5 h-4 w-4 shrink-0 text-subtle group-hover:text-brand" />
                  <span className="flex-1">
                    <span className="block text-[14px] text-ink">{s.q}</span>
                    <span className="mt-0.5 block text-[11px] text-subtle">{s.tag}</span>
                  </span>
                  <ArrowRight className="mt-0.5 h-4 w-4 text-transparent group-hover:text-brand" />
                </button>
              ))}
            </div>
          </div>
          <p className="mt-8 text-xs text-subtle">
            Answers are drawn only from indexed policies and cite the exact page and section. When the policies don't cover a question, SOPhia says so.
          </p>
        </motion.div>
      </div>
    )
  }

  return (
    <div className="flex min-h-full flex-col">
      <div className="mx-auto w-full max-w-3xl flex-1 space-y-6 px-4 py-6 sm:px-6">
        <AnimatePresence initial={false}>
          {turns.map((t) => (
            <TurnView key={t.id} t={t} onCite={openCitation} onAsk={ask} />
          ))}
        </AnimatePresence>
        <div ref={endRef} />
      </div>
      <div className="sticky bottom-0 border-t border-line bg-canvas/90 backdrop-blur">
        <div className="mx-auto max-w-3xl px-6 py-3">{box}</div>
      </div>
    </div>
  )
}

function TurnView({ t, onCite, onAsk }: { t: Turn; onCite: Parameters<typeof AnswerCard>[0]['onCite']; onAsk: (q: string) => void }) {
  return (
    <motion.section {...fadeUp} className="space-y-3" aria-label={`Question: ${t.question}`}>
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-brand px-4 py-2.5 text-[15px] text-white">{t.question}</div>
      </div>
      {t.pending && (
        <div className="rounded-xl border border-line bg-white px-5 py-4" aria-live="polite">
          <div className="flex items-center gap-2 text-sm text-muted">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-brand/40" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-brand" />
            </span>
            {STAGE_TEXT[t.stage ?? 'retrieving']}
          </div>
          <div className="mt-3 space-y-2">
            <div className="h-3 w-4/5 animate-pulse rounded bg-slate-100" />
            <div className="h-3 w-3/5 animate-pulse rounded bg-slate-100" />
          </div>
        </div>
      )}
      {t.error && <ErrorBanner message={t.error} onRetry={() => onAsk(t.question)} />}
      {t.response && <AnswerCard r={t.response} onCite={onCite} onFollowUp={onAsk} onRegenerate={() => onAsk(t.question)} />}
    </motion.section>
  )
}
