import { Copy, Pencil, Search, UserPlus, Users as UsersIcon } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Dialog, Field, SelectField, SuccessBanner } from '../../components/shared/form'
import { Badge, Button, Card, EmptyState, ErrorBanner, PageHeader, Select, Spinner } from '../../components/shared/ui'
import { useAuth } from '../../hooks/useAuth'
import { api, errorMessage, type Account, type AuthConfig } from '../../services/api'
import type { Department, Role } from '../../types'
import { formatDateTime, parseUtc } from '../../utils/format'
import { ALL_DEPARTMENTS, MIN_PASSWORD, ROLE_LABEL } from '../../utils/roles'

const ROLES = (['employee', 'developer', 'admin', 'demo'] as Role[]).map((r) => ({ value: r, label: ROLE_LABEL[r] }))
const DEPARTMENTS = ALL_DEPARTMENTS.map((d) => ({ value: d, label: d }))

/** Account administration. The server checks the administrator role on every request. */
export default function Users() {
  const { user } = useAuth()
  const [mode, setMode] = useState<AuthConfig['mode'] | null>(null)
  const [rows, setRows] = useState<Account[] | null>(null)
  const [q, setQ] = useState('')
  const [department, setDepartment] = useState('')
  const [status, setStatus] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [editing, setEditing] = useState<Account | 'new' | null>(null)
  const latest = useRef(0)

  const load = useCallback(() => {
    const request = ++latest.current // a slow earlier search must not replace a newer result
    api.accounts({ q: q || undefined, department: department || undefined, status: status || undefined })
      .then((r) => { if (request === latest.current) { setRows(r); setError(null) } })
      .catch((e) => { if (request === latest.current) setError(errorMessage(e)) })
  }, [q, department, status])

  useEffect(() => { api.authConfig().then((c) => setMode(c.mode)).catch((e) => setError(errorMessage(e))) }, [])
  useEffect(() => {
    if (mode !== 'password') return
    const t = setTimeout(load, 200)
    return () => clearTimeout(t)
  }, [load, mode])

  const toggle = async (a: Account) => {
    if (a.active && !window.confirm(`Deactivate ${a.display_name}? They are signed out at once and cannot sign in again until you reactivate the account.`)) return
    try {
      await api.updateAccount(a.username, { active: !a.active })
      setNotice(`${a.display_name} has been ${a.active ? 'deactivated' : 'reactivated'}.`)
      load()
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
      <PageHeader title="User Management" description="Who can sign in, and what they can read."
        actions={mode === 'password' && <Button variant="primary" icon={<UserPlus className="h-3.5 w-3.5" />} onClick={() => setEditing('new')}>Add user</Button>} />
      <div className="mb-4 space-y-2">
        {error && <ErrorBanner message={error} onRetry={load} />}
        {notice && <SuccessBanner>{notice}</SuccessBanner>}
      </div>
      {mode === 'demo' && <EmptyState icon={<UsersIcon className="h-6 w-6" />} title="Accounts are off in demo mode">Start the server with SOPHIA_AUTH_MODE=password to create and manage accounts.</EmptyState>}
      {mode === 'password' && (
        <Card>
          <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
            <div className="relative min-w-[200px] flex-1">
              <Search className="absolute left-2.5 top-2 h-4 w-4 text-subtle" />
              <input type="search" aria-label="Search users" placeholder="Search by name or email" value={q} onChange={(e) => setQ(e.target.value)}
                className="h-8 w-full rounded-lg border border-line pl-8 pr-2 text-[13px] focus:outline-none focus:ring-2 focus:ring-brand/30" />
            </div>
            <Select label="Filter by department" value={department} onChange={setDepartment} options={[{ value: '', label: 'All departments' }, ...DEPARTMENTS]} />
            <Select label="Filter by status" value={status} onChange={setStatus} options={[{ value: '', label: 'Any status' }, { value: 'active', label: 'Active' }, { value: 'inactive', label: 'Deactivated' }]} />
          </div>
          {!rows ? !error && <div className="p-4"><Spinner label="Loading users…" /></div> : rows.length === 0 ? <p className="p-4 text-[13px] text-subtle">No user matches.</p> : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[13px]">
                <thead className="bg-slate-50 text-[12px] text-muted">
                  <tr>{['Name', 'Role', 'Department', 'Status', 'Last sign-in', 'Created', ''].map((h) => <th key={h} className="px-3 py-2 font-medium">{h || <span className="sr-only">Actions</span>}</th>)}</tr>
                </thead>
                <tbody>
                  {rows.map((a) => (
                    <tr key={a.username} className="border-t border-line align-top">
                      <td className="px-3 py-2.5"><div className="font-medium text-ink">{a.display_name}</div><div className="text-[12px] text-subtle">{a.email ?? a.username}</div></td>
                      <td className="px-3 py-2.5 text-muted">{ROLE_LABEL[a.role]}</td>
                      <td className="px-3 py-2.5 text-muted">{a.department}{a.departments.length > 0 && <div className="text-[12px] text-subtle">Restricted: {a.departments.join(', ')}</div>}</td>
                      <td className="px-3 py-2.5"><AccountStatus a={a} /></td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-muted">{a.last_login_at ? formatDateTime(a.last_login_at) : 'Never'}</td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-muted">{formatDateTime(a.created_at)}</td>
                      <td className="px-3 py-2">
                        <div className="flex justify-end gap-1.5">
                          <Button size="sm" aria-label={`Edit ${a.display_name}`} icon={<Pencil className="h-3 w-3" />} onClick={() => setEditing(a)}>Edit</Button>
                          {a.username !== user?.username && <Button size="sm" variant={a.active ? 'danger' : 'secondary'} aria-label={`${a.active ? 'Deactivate' : 'Reactivate'} ${a.display_name}`} onClick={() => void toggle(a)}>{a.active ? 'Deactivate' : 'Reactivate'}</Button>}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
      {editing && <AccountDialog account={editing === 'new' ? null : editing} self={editing !== 'new' && editing.username === user?.username}
        onClose={() => setEditing(null)} onSaved={(m) => { setEditing(null); setNotice(m); load() }} />}
    </div>
  )
}

function AccountStatus({ a }: { a: Account }) {
  const [openedAt] = useState(() => Date.now())
  if (!a.active) return <Badge color="red">Deactivated</Badge>
  if (a.locked_until && parseUtc(a.locked_until).getTime() > openedAt) return <Badge color="amber">Locked</Badge>
  if (a.must_change_password) return <Badge color="blue">Must change password</Badge>
  return <Badge color="teal">Active</Badge>
}

function AccountDialog({ account, self, onClose, onSaved }: { account: Account | null; self: boolean; onClose: () => void; onSaved: (message: string) => void }) {
  const [form, setForm] = useState({
    display_name: account?.display_name ?? '', email: account?.email ?? '', role: account?.role ?? ('employee' as Role),
    department: account?.department ?? ('Operations' as Department), departments: account?.departments ?? [],
  })
  const [password, setPassword] = useState('')
  const [link, setLink] = useState<{ link: string; expires_in_hours: number } | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const run = async (fn: () => Promise<void>) => {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      await fn()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    void run(async () => {
      if (account) await api.updateAccount(account.username, form)
      else await api.createAccount({ ...form, password, must_change_password: true })
      onSaved(account ? `${form.display_name} has been updated.` : `${form.display_name} can now sign in with the temporary password.`)
    })
  }
  const copy = () => navigator.clipboard.writeText(link!.link).then(() => setMessage('Link copied.')).catch(() => setError('Copying failed. Select the link and copy it yourself.'))
  // administrators read every document, demo visitors no restricted ones
  const grants = form.role === 'employee' || form.role === 'developer'

  return (
    <Dialog title={account ? `Edit ${account.display_name}` : 'Add user'} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        {error && <ErrorBanner message={error} />}
        {message && <SuccessBanner>{message}</SuccessBanner>}
        <Field label="Full name" required maxLength={128} autoComplete="off" value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} />
        <Field label="Email address" type="email" required autoComplete="off" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        <div className="grid gap-3 sm:grid-cols-2">
          <SelectField label="Role" value={form.role} disabled={self} onChange={(role) => setForm({ ...form, role })} options={ROLES} />
          <SelectField label="Department" value={form.department} onChange={(d) => setForm({ ...form, department: d })} options={DEPARTMENTS} />
        </div>
        {grants && (
          <fieldset>
            <legend className="text-[13px] font-medium text-ink">May read restricted documents of</legend>
            <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1.5">
              {ALL_DEPARTMENTS.map((d) => (
                <label key={d} className="flex items-center gap-1.5 text-[13px] text-muted">
                  <input type="checkbox" checked={form.departments.includes(d)}
                    onChange={(e) => setForm({ ...form, departments: e.target.checked ? [...form.departments, d] : form.departments.filter((x) => x !== d) })} /> {d}
                </label>
              ))}
            </div>
          </fieldset>
        )}
        {!account && <Field label="Temporary password" type="password" required minLength={MIN_PASSWORD} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)}
          hint={`At least ${MIN_PASSWORD} characters. The user must replace it at the first sign-in.`} />}
        <div className="flex justify-end gap-2 pt-1">
          <Button type="button" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" loading={busy}>{account ? 'Save changes' : 'Create account'}</Button>
        </div>
      </form>
      {account && (
        <div className="mt-5 border-t border-line pt-4 text-[13px]">
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-[12.5px]">
            <dt className="text-subtle">Account ID</dt><dd className="policy-id break-all">{account.uid}</dd>
            <dt className="text-subtle">User name</dt><dd className="policy-id break-all">{account.username}</dd>
            <dt className="text-subtle">Last changed</dt><dd>{account.updated_at ? formatDateTime(account.updated_at) : '—'}</dd>
          </dl>
          {!self && (
            <>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button size="sm" disabled={busy || !account.active} onClick={() => run(async () => setLink(await api.resetLink(account.username)))}>Create password reset link</Button>
                <Button size="sm" disabled={busy} onClick={() => run(async () => { await api.signOutAccount(account.username); setMessage(`${account.display_name} has been signed out everywhere.`) })}>Sign out everywhere</Button>
              </div>
              {link && (
                <div className="mt-3 rounded-lg border border-line bg-slate-50 p-3">
                  <p className="text-[12.5px] text-muted">Give this link to {account.display_name} only. It works once and expires in {link.expires_in_hours} hours.</p>
                  <div className="mt-2 flex gap-2">
                    <input readOnly aria-label="Reset link" value={link.link} onFocus={(e) => e.target.select()} className="h-8 min-w-0 flex-1 rounded-lg border border-line bg-white px-2 font-mono text-[11px]" />
                    <Button size="sm" icon={<Copy className="h-3 w-3" />} onClick={copy}>Copy</Button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </Dialog>
  )
}
