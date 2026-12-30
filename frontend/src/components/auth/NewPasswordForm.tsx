import { useState, type FormEvent } from 'react'
import { errorMessage } from '../../services/api'
import { MIN_PASSWORD } from '../../utils/roles'
import { Field } from '../shared/form'
import { Button, ErrorBanner } from '../shared/ui'

/** Current password (optional), new password and its confirmation. The server
 * applies the full strength rules; this form catches the simple mistakes. */
export function NewPasswordForm({ askCurrent, submitLabel, onSubmit }: { askCurrent?: boolean; submitLabel: string; onSubmit: (current: string, next: string) => Promise<void> }) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (next.length < MIN_PASSWORD) return setError(`Use at least ${MIN_PASSWORD} characters.`)
    if (next !== confirm) return setError('The two new passwords do not match.')
    setBusy(true)
    setError(null)
    try {
      await onSubmit(current, next)
      setCurrent('')
      setNext('')
      setConfirm('')
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      {error && <ErrorBanner message={error} />}
      {askCurrent && <Field label="Current password" type="password" required autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />}
      <Field label="New password" type="password" required autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)}
        hint={`At least ${MIN_PASSWORD} characters. A few unrelated words work well. Avoid your name and common passwords.`} />
      <Field label="Confirm new password" type="password" required autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
      <Button type="submit" variant="primary" loading={busy}>{submitLabel}</Button>
    </form>
  )
}
