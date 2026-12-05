import { ArrowUp, Search } from 'lucide-react'
import { useMemo, useState, type FormEvent, type KeyboardEvent } from 'react'
import type { DepartmentScope, VersionScope } from '../../types'
import { Select, cx } from '../shared/ui'

const SUGGESTIONS = [
  'What is the international travel per diem limit?',
  'What are the steps for production incident escalation?',
  'How many paid leave days are available?',
  'What is the equipment purchase approval process?',
  'What is the work-from-home policy?',
  'What documents are required during employee onboarding?',
  'Has the leave policy changed in the latest version?',
  'Within how many days must I submit a travel expense claim?',
  'How long can an unpaid leave of absence last?',
  'Who approves emergency changes?',
]

export const DEPARTMENTS: DepartmentScope[] = ['All', 'HR & Benefits', 'IT Security', 'Finance', 'Operations']

export function QuestionBox({
  onSubmit,
  department,
  onDepartment,
  versionScope,
  onVersionScope,
  busy,
  compact,
}: {
  onSubmit: (q: string) => void
  department: DepartmentScope
  onDepartment: (d: DepartmentScope) => void
  versionScope: VersionScope
  onVersionScope: (v: VersionScope) => void
  busy: boolean
  compact?: boolean
}) {
  const [q, setQ] = useState('')
  const [focused, setFocused] = useState(false)
  const matches = useMemo(() => {
    const t = q.trim().toLowerCase()
    if (t.length < 2) return []
    return SUGGESTIONS.filter((s) => s.toLowerCase().includes(t) && s.toLowerCase() !== t).slice(0, 4)
  }, [q])

  const submit = (text = q) => {
    const v = text.trim()
    if (v.length < 3 || busy) return
    onSubmit(v)
    setQ('')
  }
  const onForm = (e: FormEvent) => {
    e.preventDefault()
    submit()
  }
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      submit()
    }
  }

  return (
    <form onSubmit={onForm} className="relative">
      <div className={cx('rounded-xl border bg-white shadow-[0_1px_3px_rgba(15,23,42,0.06)] transition-colors', focused ? 'border-brand/50 ring-4 ring-brand/5' : 'border-line')}>
        <div className="flex items-start gap-2 px-3.5 pt-3">
          <Search className="mt-1 h-4 w-4 shrink-0 text-subtle" />
          <textarea
            aria-label="Ask a question"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={onKey}
            onFocus={() => setFocused(true)}
            onBlur={() => setTimeout(() => setFocused(false), 150)}
            rows={compact ? 1 : 2}
            maxLength={1000}
            placeholder="Ask a question about company policies, expense limits, or SOPs..."
            className="min-h-[28px] w-full resize-none bg-transparent text-[15px] leading-6 text-ink placeholder:text-slate-400 focus:outline-none"
          />
        </div>
        <div className="flex items-end justify-between gap-2 px-3 pb-2.5 pt-1.5">
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <Select label="Department scope" value={department} onChange={(v) => onDepartment(v as DepartmentScope)}
              options={DEPARTMENTS.map((d) => ({ value: d, label: d === 'All' ? 'All departments' : d }))} />
            <Select label="Policy version" value={versionScope} onChange={(v) => onVersionScope(v as VersionScope)}
              options={[
                { value: 'auto', label: 'Current (auto-detect history)' },
                { value: 'active', label: 'Active versions only' },
                { value: 'all', label: 'Include superseded' },
                { value: 'historical', label: 'Superseded only' },
              ]} />
          </div>
          <button
            type="submit"
            aria-label="Submit question"
            disabled={busy || q.trim().length < 3}
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand text-white hover:bg-brand-hover disabled:bg-slate-200 disabled:text-slate-400"
          >
            <ArrowUp className="h-4 w-4" />
          </button>
        </div>
      </div>
      {focused && matches.length > 0 && (
        <ul role="listbox" className="absolute left-0 right-0 top-full z-20 mt-1 overflow-hidden rounded-lg border border-line bg-white shadow-lg">
          {matches.map((m) => (
            <li key={m}>
              <button type="button" onMouseDown={() => submit(m)} className="flex w-full items-center gap-2 px-3.5 py-2 text-left text-sm text-muted hover:bg-slate-50 hover:text-ink">
                <Search className="h-3.5 w-3.5 text-slate-400" /> {m}
              </button>
            </li>
          ))}
        </ul>
      )}
    </form>
  )
}
