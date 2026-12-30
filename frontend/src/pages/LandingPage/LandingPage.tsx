import { ArrowRight, BadgeCheck, FileSearch, ShieldCheck } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Button, ErrorBanner, Logo, Spinner } from '../../components/shared/ui'
import { useAuth } from '../../hooks/useAuth'
import { api, errorMessage } from '../../services/api'
import type { User } from '../../types'

const ROLE_LABEL = { employee: 'Employee', admin: 'Administrator', developer: 'Developer / Reviewer' }

/** Sign-in screen: named demo accounts, or a username and password (SOPHIA_AUTH_MODE). */
export default function LandingPage() {
  const { signIn } = useAuth()
  const [users, setUsers] = useState<User[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [mode, setMode] = useState<'demo' | 'password'>('demo')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')

  useEffect(() => {
    api.authConfig().then((c) => setMode(c.mode)).catch(() => undefined) // the account list below reports connection errors
    api.users().then(setUsers).catch((e) => setError(errorMessage(e)))
  }, [])

  const submit = (e: FormEvent) => {
    e.preventDefault()
    void choose(username.trim(), password)
  }

  const choose = async (u: string, pw?: string) => {
    setBusy(u)
    setError(null)
    try {
      await signIn(u, pw)
    } catch (e) {
      setError(errorMessage(e))
      setBusy(null)
    }
  }

  return (
    <div className="flex min-h-full items-center justify-center bg-canvas px-6 py-12">
      <div className="grid w-full max-w-4xl gap-10 md:grid-cols-[1.1fr_1fr]">
        <div className="flex flex-col justify-center">
          <Logo />
          <h1 className="mt-8 text-[30px] font-semibold leading-tight tracking-tight text-ink">
            Find the right policy. Understand the right procedure. Get an answer you can trust.
          </h1>
          <p className="mt-3 text-[15px] text-muted">
            SOPhia answers questions from Meridian Dynamics' policies, SOPs and handbooks — with the exact document, version, page and section behind every statement.
          </p>
          <ul className="mt-6 space-y-2.5 text-sm text-muted">
            <li className="flex items-center gap-2"><FileSearch className="h-4 w-4 text-brand" /> Searches every indexed policy by meaning and exact wording</li>
            <li className="flex items-center gap-2"><BadgeCheck className="h-4 w-4 text-verify" /> Every answer is checked against its cited sources</li>
            <li className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-subtle" /> Restricted documents stay within their department</li>
          </ul>
        </div>
        <div className="rounded-2xl border border-line bg-white p-6">
          <h2 className="text-base font-semibold text-ink">Sign in</h2>
          <p className="mt-1 text-sm text-muted">{mode === 'password' ? 'Use the account your administrator created for you.' : 'Choose a demo account. Each has a different role and department access.'}</p>
          <div className="mt-4 space-y-2">
            {error && <ErrorBanner message={error} />}
            {mode === 'password' && (
              <form onSubmit={submit} className="space-y-3">
                {([['Username', username, setUsername, 'text', 'username'], ['Password', password, setPassword, 'password', 'current-password']] as const).map(([label, value, set, type, auto]) => (
                  <label key={label} className="block text-[13px] font-medium text-ink">{label}
                    <input required type={type} autoComplete={auto} value={value} onChange={(e) => set(e.target.value)}
                      className="mt-1 h-10 w-full rounded-lg border border-line px-3 text-sm font-normal focus:outline-none focus:ring-2 focus:ring-brand/30" />
                  </label>
                ))}
                <Button type="submit" variant="primary" className="w-full" loading={!!busy}>Sign in</Button>
              </form>
            )}
            {!users && !error && <Spinner label="Loading accounts…" />}
            {mode === 'demo' && users?.map((u) => (
              <button
                key={u.username}
                onClick={() => choose(u.username)}
                disabled={!!busy}
                className="group flex w-full items-center gap-3 rounded-xl border border-line px-3.5 py-3 text-left hover:border-brand/40 hover:bg-brand-soft/40 disabled:opacity-60"
              >
                <div className="flex h-9 w-9 items-center justify-center rounded-full bg-slate-100 text-[13px] font-semibold text-muted">
                  {u.display_name.split(' ').map((p) => p[0]).join('').slice(0, 2)}
                </div>
                <div className="flex-1">
                  <div className="text-sm font-medium text-ink">{u.display_name}</div>
                  <div className="text-xs text-subtle">{ROLE_LABEL[u.role]} · {u.department}</div>
                </div>
                {busy === u.username ? <Spinner /> : <ArrowRight className="h-4 w-4 text-slate-300 group-hover:text-brand" />}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
