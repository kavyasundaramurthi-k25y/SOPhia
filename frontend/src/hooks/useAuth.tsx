import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, getToken, SESSION_ENDED, setToken } from '../services/api'
import type { User } from '../types'

interface AuthState {
  user: User | null
  loading: boolean
  /** The session ended on its own (not by signing out); shown on the sign-in page. */
  expired: boolean
  signIn: (username: string, password?: string) => Promise<void>
  signInDemo: () => Promise<void>
  signOut: () => Promise<void>
  /** Read the profile again, e.g. after a password change. */
  reload: () => Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const [expired, setExpired] = useState(false)

  useEffect(() => {
    // The access token lives in memory only. After a page load the HttpOnly
    // session cookie supplies a new one.
    const restore = getToken() ? api.me() : api.refresh().then((r) => { setToken(r.token); return r.user })
    restore.then(setUser).catch(() => setToken(null)).finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    const ended = () => {
      setUser(null)
      setExpired(true)
    }
    window.addEventListener(SESSION_ENDED, ended)
    return () => window.removeEventListener(SESSION_ENDED, ended)
  }, [])

  const start = useCallback((res: { token: string; user: User }) => {
    setToken(res.token)
    setExpired(false)
    setUser(res.user)
  }, [])
  const signIn = useCallback(async (username: string, password?: string) => start(await api.login(username, password)), [start])
  const signInDemo = useCallback(async () => start(await api.demoLogin()), [start])
  const reload = useCallback(async () => setUser(await api.me()), [])

  const signOut = useCallback(async () => {
    try {
      await api.logout()
    } finally {
      setToken(null)
      setExpired(false)
      setUser(null)
    }
  }, [])

  const value = useMemo(() => ({ user, loading, expired, signIn, signInDemo, signOut, reload }), [user, loading, expired, signIn, signInDemo, signOut, reload])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
