import { useState, type FormEvent, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { NewPasswordForm } from '../../components/auth/NewPasswordForm'
import { Field, SuccessBanner } from '../../components/shared/form'
import { Button, ErrorBanner, Logo } from '../../components/shared/ui'
import { useAuth } from '../../hooks/useAuth'
import { api, errorMessage, type AuthConfig } from '../../services/api'

function Shell({ title, intro, children }: { title: string; intro?: string; children: ReactNode }) {
  return (
    <div className="flex min-h-full items-center justify-center bg-canvas px-6 py-12">
      <div className="w-full max-w-md">
        <Logo />
        <div className="mt-6 rounded-2xl border border-line bg-white p-6">
          <h1 className="text-base font-semibold text-ink">{title}</h1>
          {intro && <p className="mt-1 text-sm text-muted">{intro}</p>}
          <div className="mt-4">{children}</div>
        </div>
      </div>
    </div>
  )
}

/** Opened from a reset link. The token is in the URL fragment, which browsers never send to a server. */
export function ResetPassword() {
  const [token] = useState(() => {
    const value = new URLSearchParams(window.location.hash.slice(1)).get('token') ?? ''
    // drop it from the address bar and the history
    if (value) window.history.replaceState(window.history.state, '', window.location.pathname)
    return value
  })
  const [done, setDone] = useState(false)
  if (done)
    return (
      <Shell title="Password changed">
        <SuccessBanner>Your new password works from now on. All earlier sessions have ended.</SuccessBanner>
        <Link to="/" className="mt-4 inline-block text-sm font-medium text-brand hover:underline">Go to sign in</Link>
      </Shell>
    )
  if (!token)
    return (
      <Shell title="Reset link incomplete">
        <ErrorBanner message="This address has no reset code. Open the full link from your message, or ask for a new one." />
        <Link to="/" className="mt-4 inline-block text-sm font-medium text-brand hover:underline">Go to sign in</Link>
      </Shell>
    )
  return (
    <Shell title="Choose a new password" intro="The link works once.">
      <NewPasswordForm submitLabel="Set new password" onSubmit={async (_, next) => { await api.resetPassword(token, next); setDone(true) }} />
    </Shell>
  )
}

/** The administrator set the current password, so it must be replaced before anything else. */
export function ForcedPasswordChange() {
  const { user, reload, signOut } = useAuth()
  return (
    <Shell title="Choose your own password" intro={`Welcome, ${user?.display_name}. Replace the temporary password from your administrator to continue.`}>
      <NewPasswordForm askCurrent submitLabel="Save and continue" onSubmit={async (current, next) => { await api.changePassword(current, next); await reload() }} />
      <button onClick={() => void signOut()} className="mt-4 text-sm font-medium text-muted hover:text-ink hover:underline">Sign out</button>
    </Shell>
  )
}

export function ForgotPasswordForm({ delivery, onBack }: { delivery: AuthConfig['password_reset']; onBack: () => void }) {
  const [email, setEmail] = useState('')
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      setMessage((await api.forgotPassword(email.trim())).message)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }
  const back = <button type="button" onClick={onBack} className="text-sm font-medium text-brand hover:underline">Back to sign in</button>
  if (delivery === 'admin')
    return <div className="space-y-3"><p className="text-sm text-muted">This server does not send email. Ask your administrator for a reset link.</p>{back}</div>
  return (
    <form onSubmit={submit} className="space-y-3">
      {error && <ErrorBanner message={error} />}
      {message ? (
        <SuccessBanner>
          {message}
          {delivery === 'outbox' && <span className="mt-1 block text-[12.5px]">Development server: messages are saved in the server's outbox folder instead of being sent.</span>}
        </SuccessBanner>
      ) : (
        <>
          <Field label="Email address" type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          <Button type="submit" variant="primary" className="w-full" loading={busy}>Send reset link</Button>
        </>
      )}
      {back}
    </form>
  )
}
