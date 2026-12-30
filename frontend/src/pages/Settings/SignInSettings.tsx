import { useEffect, useState, type FormEvent } from 'react'
import { Field, SelectField, SuccessBanner } from '../../components/shared/form'
import { Button, Card, ErrorBanner, Spinner } from '../../components/shared/ui'
import { api, errorMessage, type AuthSettings } from '../../services/api'

const DELIVERY = {
  email: 'Reset links are sent by email.',
  outbox: "Development server: reset messages are saved in the server's outbox folder.",
  admin: 'No mail server is configured. Create reset links in User Management and hand them over yourself.',
}

/** Sign-in rules an administrator can change while the server runs. */
export function SignInSettings() {
  const [form, setForm] = useState<AuthSettings | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)
  useEffect(() => { api.authSettings().then(setForm).catch((e) => setError(errorMessage(e))) }, [])

  const set = (change: Partial<AuthSettings>) => {
    setSaved(false)
    setForm((f) => f && { ...f, ...change })
  }
  const save = async (e: FormEvent) => {
    e.preventDefault()
    if (!form) return
    setBusy(true)
    setError(null)
    try {
      const { demo_access, demo_department, session_days, lockout_attempts, disclose_restricted_matches } = form
      setForm(await api.updateAuthSettings({ demo_access, demo_department, session_days, lockout_attempts, disclose_restricted_matches }))
      setSaved(true)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="mt-4 p-5">
      <h2 className="text-[13px] font-semibold">Sign-in and access</h2>
      <div className="mt-3 space-y-3">
        {error && <ErrorBanner message={error} />}
        {saved && <SuccessBanner>Settings saved.</SuccessBanner>}
      </div>
      {!form ? !error && <Spinner label="Loading settings…" /> : (
        <form onSubmit={save} className="mt-3 space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Stay signed in for (days)" type="number" min={1} max={90} required value={form.session_days} onChange={(e) => set({ session_days: Number(e.target.value) })}
              hint={`Access is checked again every ${form.access_token_minutes} minutes.`} />
            <Field label="Failed sign-ins before a lock" type="number" min={3} max={50} required value={form.lockout_attempts} onChange={(e) => set({ lockout_attempts: Number(e.target.value) })}
              hint={`The account is then locked for ${form.lockout_minutes} minutes.`} />
          </div>
          <label className="flex items-start gap-2 text-[13px] text-ink">
            <input type="checkbox" className="mt-0.5" checked={form.demo_access} onChange={(e) => set({ demo_access: e.target.checked })} />
            <span>Allow demo visitors<span className="block text-[12px] text-subtle">Anyone who can open this site may enter without an account. They see only unrestricted documents of one department.</span></span>
          </label>
          {form.demo_access && <SelectField label="Department shown to demo visitors" value={form.demo_department} onChange={(v) => set({ demo_department: v })} options={form.departments.map((d) => ({ value: d, label: d }))} />}
          <label className="flex items-start gap-2 text-[13px] text-ink">
            <input type="checkbox" className="mt-0.5" checked={form.disclose_restricted_matches} onChange={(e) => set({ disclose_restricted_matches: e.target.checked })} />
            <span>Tell users when a restricted document may hold the answer<span className="block text-[12px] text-subtle">No title or content is shown. Users can still conclude that such a document exists, so this is off by default.</span></span>
          </label>
          <p className="text-[12px] text-subtle">{DELIVERY[form.password_reset]}</p>
          <Button type="submit" variant="primary" loading={busy}>Save settings</Button>
        </form>
      )}
    </Card>
  )
}
