import { LogOut } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Badge, Button, Card, ErrorBanner, PageHeader } from '../../components/shared/ui'
import { useAuth } from '../../hooks/useAuth'
import { useWorkspace } from '../../hooks/useWorkspace'
import { api, errorMessage } from '../../services/api'
import type { User } from '../../types'
import { Accounts } from './Accounts'

export default function Settings() {
  const { user, signIn, signOut } = useAuth()
  const { newQuery } = useWorkspace()
  const navigate = useNavigate()
  const [users, setUsers] = useState<User[]>([])
  const [mode, setMode] = useState<'demo' | 'password' | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.authConfig().then((c) => setMode(c.mode)).catch((e) => setError(errorMessage(e)))
    api.users().then(setUsers).catch((e) => setError(errorMessage(e)))
  }, [])

  const switchTo = async (u: string) => {
    try {
      await signIn(u)
      newQuery()
      navigate('/')
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  return (
    <div className="mx-auto max-w-3xl px-6 py-6">
      <PageHeader title="Settings" />
      {error && <div className="mb-4"><ErrorBanner message={error} /></div>}
      <Card className="p-5">
        <div className="text-[13px] font-semibold">Your profile</div>
        <dl className="mt-3 grid grid-cols-2 gap-y-2 text-[13px]">
          <dt className="text-subtle">Name</dt><dd>{user?.display_name}</dd>
          <dt className="text-subtle">Username</dt><dd className="policy-id">{user?.username}</dd>
          <dt className="text-subtle">Role</dt><dd className="capitalize">{user?.role}</dd>
          <dt className="text-subtle">Department</dt><dd>{user?.department}</dd>
          <dt className="text-subtle">Restricted access</dt>
          <dd className="flex flex-wrap gap-1">{user?.departments.length ? user.departments.map((d) => <Badge key={d}>{d}</Badge>) : 'None'}</dd>
        </dl>
        <Button className="mt-4" variant="secondary" icon={<LogOut className="h-3.5 w-3.5" />} onClick={signOut}>Sign out</Button>
      </Card>
      {mode === 'password' && user?.role === 'admin' && <Accounts />}
      {mode === 'demo' && <Card className="mt-4 p-5">
        <div className="text-[13px] font-semibold">Switch demo account</div>
        <p className="mt-1 text-[12.5px] text-muted">Each account sees different restricted documents and different admin tools.</p>
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          {users.map((u) => (
            <button key={u.username} disabled={u.username === user?.username} onClick={() => switchTo(u.username)}
              className="rounded-lg border border-line px-3 py-2 text-left hover:border-brand/40 disabled:border-brand disabled:bg-brand-soft/50">
              <div className="text-[13px] font-medium">{u.display_name}</div>
              <div className="text-[11px] capitalize text-subtle">{u.role} · {u.department}</div>
            </button>
          ))}
        </div>
      </Card>}
    </div>
  )
}
