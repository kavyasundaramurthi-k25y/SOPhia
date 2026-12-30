import { UserPlus } from 'lucide-react'
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Badge, Button, Card, ErrorBanner, Select } from '../../components/shared/ui'
import { useAuth } from '../../hooks/useAuth'
import { api, errorMessage, type Account } from '../../services/api'
import type { Department, Role } from '../../types'

const DEPARTMENTS: Department[] = ['HR & Benefits', 'IT Security', 'Finance', 'Operations']
const EMPTY = { username: '', display_name: '', password: '', role: 'employee' as Role, department: 'Operations' as Department }
const input = 'h-9 w-full rounded-lg border border-line px-2.5 text-[13px] focus:outline-none focus:ring-2 focus:ring-brand/30'

/** Account administration; only shown to administrators in password mode. */
export function Accounts() {
  const { user } = useAuth()
  const [rows, setRows] = useState<Account[]>([])
  const [form, setForm] = useState(EMPTY)
  const [restricted, setRestricted] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => { api.accounts().then(setRows).catch((e) => setError(errorMessage(e))) }, [])
  useEffect(load, [load])

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await fn()
      load()
      return true
    } catch (e) {
      setError(errorMessage(e))
      return false
    } finally {
      setBusy(false)
    }
  }
  const create = async (e: FormEvent) => {
    e.preventDefault()
    if (await run(() => api.createAccount({ ...form, departments: restricted ? [form.department] : [] }))) {
      setForm(EMPTY)
      setRestricted(false)
    }
  }

  return (
    <Card className="mt-4 p-5">
      <h2 className="text-[13px] font-semibold">Accounts</h2>
      {error && <div className="mt-3"><ErrorBanner message={error} /></div>}
      <ul className="mt-3 divide-y divide-line">
        {rows.map((a) => (
          <li key={a.username} className="flex flex-wrap items-center gap-2 py-2 text-[13px]">
            <span className="font-medium">{a.display_name}</span>
            <span className="policy-id text-[11px] text-subtle">{a.username}</span>
            <Badge>{a.role}</Badge>
            <span className="text-[12px] text-subtle">{a.department}</span>
            {!a.active && <Badge color="red">Deactivated</Badge>}
            {a.username !== user?.username && (
              <Button size="sm" className="ml-auto" disabled={busy} onClick={() => run(() => api.updateAccount(a.username, { active: !a.active }))}>
                {a.active ? 'Deactivate' : 'Reactivate'}
              </Button>
            )}
          </li>
        ))}
      </ul>
      <form onSubmit={create} className="mt-4 grid gap-2 border-t border-line pt-4 sm:grid-cols-2">
        <input required aria-label="Full name" placeholder="Full name" className={input} value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} />
        <input required minLength={3} pattern="[A-Za-z0-9._@\-]+" aria-label="New username" placeholder="Username" autoComplete="off" className={input} value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} />
        <input required minLength={12} type="password" aria-label="New password" placeholder="Password (12 or more characters)" autoComplete="new-password" className={input} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        <div className="flex gap-2">
          <Select label="Role" value={form.role} onChange={(v) => setForm({ ...form, role: v as Role })} options={['employee', 'developer', 'admin'].map((r) => ({ value: r, label: r }))} />
          <Select label="Account department" value={form.department} onChange={(v) => setForm({ ...form, department: v as Department })} options={DEPARTMENTS.map((d) => ({ value: d, label: d }))} />
        </div>
        <label className="flex items-center gap-2 text-[12.5px] text-muted">
          <input type="checkbox" checked={restricted} onChange={(e) => setRestricted(e.target.checked)} /> May read restricted {form.department} documents
        </label>
        <Button type="submit" variant="primary" loading={busy} icon={<UserPlus className="h-3.5 w-3.5" />}>Create account</Button>
      </form>
    </Card>
  )
}
