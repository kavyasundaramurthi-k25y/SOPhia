import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { Spinner } from './components/shared/ui'
import { useAuth } from './hooks/useAuth'
import { WorkspaceProvider } from './hooks/useWorkspace'
import { AppLayout } from './layouts/AppLayout'
import { ForcedPasswordChange, ResetPassword } from './pages/Auth/PasswordPages'
import LandingPage from './pages/LandingPage/LandingPage'
import Workspace from './pages/Workspace/Workspace'
import type { Role } from './types'

const Dashboard = lazy(() => import('./pages/Dashboard/Dashboard'))
const KnowledgeBase = lazy(() => import('./pages/KnowledgeBase/KnowledgeBase'))
const DocumentExplorer = lazy(() => import('./pages/DocumentExplorer/DocumentExplorer'))
const VersionCompare = lazy(() => import('./pages/VersionCompare/VersionCompare'))
const Evaluation = lazy(() => import('./pages/Evaluation/Evaluation'))
const Analytics = lazy(() => import('./pages/Analytics/Analytics'))
const System = lazy(() => import('./pages/System/System'))
const Settings = lazy(() => import('./pages/Settings/Settings'))
const Users = lazy(() => import('./pages/Users/Users'))

function RequireRole({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { user } = useAuth()
  if (!user || !roles.includes(user.role)) return <Navigate to="/" replace />
  return <>{children}</>
}

const page = (el: ReactNode) => <Suspense fallback={<div className="p-6"><Spinner label="Loading…" /></div>}>{el}</Suspense>

export default function App() {
  const { user, loading } = useAuth()
  const { pathname } = useLocation()
  if (pathname === '/reset-password') return <ResetPassword />
  if (loading) return <div className="flex h-full items-center justify-center"><Spinner label="Signing in…" /></div>
  if (!user) return <LandingPage />
  if (user.must_change_password) return <ForcedPasswordChange />
  return (
    <WorkspaceProvider>
      <Routes>
        <Route element={<AppLayout />}>
          <Route index element={<Workspace />} />
          <Route path="dashboard" element={page(<Dashboard />)} />
          <Route path="knowledge-base" element={page(<KnowledgeBase />)} />
          <Route path="documents/:id" element={page(<DocumentExplorer />)} />
          <Route path="compare" element={page(<VersionCompare />)} />
          <Route path="evaluation" element={page(<RequireRole roles={['admin', 'developer']}><Evaluation /></RequireRole>)} />
          <Route path="analytics" element={page(<RequireRole roles={['admin']}><Analytics /></RequireRole>)} />
          <Route path="system" element={page(<RequireRole roles={['admin', 'developer']}><System /></RequireRole>)} />
          <Route path="users" element={page(<RequireRole roles={['admin']}><Users /></RequireRole>)} />
          <Route path="settings" element={page(<Settings />)} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </WorkspaceProvider>
  )
}
