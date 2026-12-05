import { AlertTriangle, Loader2 } from 'lucide-react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(' ')
}

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg viewBox="0 0 32 32" className="h-7 w-7 shrink-0" aria-hidden>
        <rect width="32" height="32" rx="7" fill="#1E40AF" />
        <path d="M10 9h9l4 4v10a1 1 0 0 1-1 1H10a1 1 0 0 1-1-1V10a1 1 0 0 1 1-1z" fill="#fff" />
        <path d="M12.5 18.2l2.3 2.3 4.7-4.9" stroke="#0D9488" strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {!compact && (
        <div className="leading-tight">
          <div className="brand-title text-[17px] font-semibold tracking-tight text-ink">
            SOP<span className="text-brand">hia</span>
          </div>
          <div className="text-[11px] text-subtle">Policy & SOP Assistant</div>
        </div>
      )}
    </div>
  )
}

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'

export function Button({
  variant = 'secondary',
  size = 'md',
  loading,
  icon,
  className,
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: 'sm' | 'md'; loading?: boolean; icon?: ReactNode }) {
  const styles: Record<Variant, string> = {
    primary: 'bg-brand text-white hover:bg-brand-hover border-transparent',
    secondary: 'bg-white text-ink border-line hover:bg-slate-50',
    ghost: 'bg-transparent text-muted border-transparent hover:bg-slate-100 hover:text-ink',
    danger: 'bg-white text-red-700 border-red-200 hover:bg-red-50',
  }
  return (
    <button
      className={cx(
        'inline-flex items-center justify-center gap-1.5 rounded-lg border font-ui font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50',
        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/40',
        size === 'sm' ? 'h-8 px-2.5 text-[13px]' : 'h-9 px-3.5 text-sm',
        styles[variant],
        className,
      )}
      disabled={loading || rest.disabled}
      {...rest}
    >
      {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : icon}
      {children}
    </button>
  )
}

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cx('rounded-xl border border-line bg-card', className)}>{children}</div>
}

const tone: Record<string, string> = {
  neutral: 'bg-slate-100 text-slate-700 border-slate-200',
  blue: 'bg-brand-soft text-brand border-blue-100',
  teal: 'bg-verify-soft text-verify border-teal-100',
  amber: 'bg-amber-50 text-amber-800 border-amber-200',
  red: 'bg-red-50 text-red-700 border-red-200',
  slate: 'bg-white text-muted border-line',
}

export function Badge({ children, color = 'neutral', mono, className }: { children: ReactNode; color?: keyof typeof tone; mono?: boolean; className?: string }) {
  return (
    <span className={cx('inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap', tone[color], mono && 'policy-id', className)}>
      {children}
    </span>
  )
}

export function StatusBadge({ status }: { status: string }) {
  const map: Record<string, keyof typeof tone> = {
    active: 'teal', superseded: 'slate', scheduled: 'blue', draft: 'amber', processing: 'blue', failed: 'red', ready: 'teal',
  }
  const label = status.charAt(0).toUpperCase() + status.slice(1)
  return <Badge color={map[status] ?? 'neutral'}>{label}</Badge>
}

/** Horizontal bar for an uncalibrated ranking score; `max` is the best score in the list. */
export function ScoreBar({ value, max, min = 0, color = 'brand', label }: { value: number | null | undefined; max: number; min?: number; color?: 'brand' | 'verify' | 'slate'; label?: string }) {
  const pct = value == null || max === min ? 0 : Math.max(4, Math.min(100, ((value - min) / (max - min)) * 100))
  const bar = { brand: 'bg-brand/70', verify: 'bg-verify/80', slate: 'bg-slate-400' }[color]
  return (
    <div className="flex items-center gap-2" title={label}>
      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-slate-100">
        <div className={cx('h-full rounded-full', bar)} style={{ width: `${pct}%` }} />
      </div>
      <span className="score-badge text-[11px] text-muted">{value == null ? '—' : value.toFixed(3)}</span>
    </div>
  )
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 text-sm text-muted">
      <Loader2 className="h-4 w-4 animate-spin text-brand" /> {label}
    </div>
  )
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="flex-1">{message}</div>
      {onRetry && (
        <button className="font-medium underline underline-offset-2" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  )
}

export function EmptyState({ icon, title, children }: { icon: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-line bg-white px-6 py-12 text-center">
      <div className="mb-3 text-subtle">{icon}</div>
      <div className="font-display text-sm font-semibold text-ink">{title}</div>
      {children && <div className="mt-1 max-w-md text-sm text-muted">{children}</div>}
    </div>
  )
}

export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-ink">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  )
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <Card className="px-4 py-3.5">
      <div className="text-xs font-medium text-subtle">{label}</div>
      <div className="mt-1 font-display text-2xl font-semibold text-ink">{value}</div>
      {hint && <div className="mt-0.5 text-xs text-subtle">{hint}</div>}
    </Card>
  )
}

export function Select({ value, onChange, options, label, className }: { value: string; onChange: (v: string) => void; options: { value: string; label: string }[]; label: string; className?: string }) {
  return (
    <label className={cx('flex items-center gap-2 text-[13px] text-muted', className)}>
      <span className="sr-only">{label}</span>
      <select
        aria-label={label}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-8 max-w-[220px] rounded-lg border border-line bg-white px-2 text-[13px] text-ink focus:outline-none focus:ring-2 focus:ring-brand/30"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  )
}

export function MarkdownTable({ md }: { md: string }) {
  const rows = md
    .split('\n')
    .filter((l) => l.trim().startsWith('|') && !/^\|\s*-{2,}/.test(l.trim()))
    .map((l) => l.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim()))
  if (!rows.length) return null
  const [head, ...body] = rows
  return (
    <div className="my-2 overflow-x-auto rounded-lg border border-line">
      <table className="w-full text-left text-[13px]">
        <thead className="bg-slate-50 text-muted">
          <tr>{head.map((h, i) => <th key={i} className="px-3 py-1.5 font-medium">{h}</th>)}</tr>
        </thead>
        <tbody>
          {body.map((r, i) => (
            <tr key={i} className="border-t border-line">
              {r.map((c, j) => <td key={j} className="px-3 py-1.5 text-ink">{c}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
