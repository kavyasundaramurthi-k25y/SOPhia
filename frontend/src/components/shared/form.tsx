import { CircleCheck, X } from 'lucide-react'
import { useEffect, useId, useRef, type InputHTMLAttributes, type ReactNode } from 'react'

export function Field({ label, hint, className, ...rest }: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: string }) {
  const id = useId()
  return (
    <div className={className}>
      <label htmlFor={id} className="block text-[13px] font-medium text-ink">{label}</label>
      <input {...rest} id={id} aria-describedby={hint && `${id}-hint`}
        className="mt-1 h-10 w-full rounded-lg border border-line px-3 text-sm focus:outline-none focus:ring-2 focus:ring-brand/30 disabled:bg-slate-50 disabled:text-muted" />
      {hint && <p id={`${id}-hint`} className="mt-1 text-[12px] text-subtle">{hint}</p>}
    </div>
  )
}

export function SelectField<T extends string>({ label, value, onChange, options, disabled }: { label: string; value: T; onChange: (v: T) => void; options: { value: T; label: string }[]; disabled?: boolean }) {
  return (
    <label className="block text-[13px] font-medium text-ink">
      {label}
      <select value={value} disabled={disabled} onChange={(e) => onChange(e.target.value as T)}
        className="mt-1 h-10 w-full rounded-lg border border-line bg-white px-2.5 text-sm font-normal focus:outline-none focus:ring-2 focus:ring-brand/30 disabled:bg-slate-50 disabled:text-muted">
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </label>
  )
}

export function SuccessBanner({ children }: { children: ReactNode }) {
  return (
    <div role="status" className="flex items-start gap-2 rounded-lg border border-teal-200 bg-verify-soft px-3 py-2.5 text-sm text-verify">
      <CircleCheck className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  )
}

export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    ref.current?.querySelector<HTMLElement>('input, select, button')?.focus()
    return () => before?.focus?.()
  }, [])
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4" onKeyDown={(e) => e.key === 'Escape' && onClose()}>
      <div ref={ref} role="dialog" aria-modal="true" aria-label={title} className="max-h-full w-full max-w-lg overflow-y-auto rounded-2xl border border-line bg-white p-5">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-base font-semibold text-ink">{title}</h2>
          <button type="button" aria-label="Close" onClick={onClose} className="rounded-md p-1 text-subtle hover:bg-slate-100 hover:text-ink"><X className="h-4 w-4" /></button>
        </div>
        {children}
      </div>
    </div>
  )
}
