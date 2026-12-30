import {
  Activity,
  BarChart3,
  BookOpen,
  ChevronsLeft,
  ChevronsRight,
  FlaskConical,
  GitCompare,
  LayoutDashboard,
  MessageSquare,
  Plus,
  Settings,
  Users,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { useWorkspace } from '../../hooks/useWorkspace'
import { api, errorMessage } from '../../services/api'
import type { HistoryItem } from '../../types'
import { ROLE_LABEL } from '../../utils/roles'
import { DEPARTMENTS } from '../chat/QuestionBox'
import { Logo, cx } from '../shared/ui'

export function Sidebar({ collapsed, onToggle, onNavigate }: { collapsed: boolean; onToggle: () => void; onNavigate?: () => void }) {
  const { user } = useAuth()
  const { department, setDepartment, newQuery, setTurns, historyVersion } = useWorkspace()
  const navigate = useNavigate()
  const [history, setHistory] = useState<HistoryItem[]>([])
  const [historyError, setHistoryError] = useState<string | null>(null)
  const [loadedAt, setLoadedAt] = useState(0)

  useEffect(() => {
    api
      .history()
      .then((h) => {
        setHistory(h)
        setLoadedAt(Date.now())
      })
      .catch((e) => setHistoryError(errorMessage(e)))
  }, [historyVersion, user?.username])

  const groups = useMemo(() => groupHistory(history, loadedAt), [history, loadedAt])

  const openHistory = async (h: HistoryItem) => {
    onNavigate?.()
    navigate('/')
    setTurns([{ id: h.id, question: h.question, pending: true }])
    try {
      const r = await api.historyItem(h.id)
      setTurns([{ id: h.id, question: h.question, response: r, pending: false }])
    } catch (e) {
      setTurns([{ id: h.id, question: h.question, error: errorMessage(e), pending: false }])
    }
  }

  const staff = user?.role === 'admin' || user?.role === 'developer'
  const nav = [
    { to: '/', label: 'Ask SOPhia', icon: MessageSquare, show: true },
    { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, show: true },
    { to: '/knowledge-base', label: 'Knowledge Base', icon: BookOpen, show: true },
    { to: '/compare', label: 'Version Comparison', icon: GitCompare, show: true },
    { to: '/evaluation', label: 'Retrieval Evaluation', icon: FlaskConical, show: staff },
    { to: '/analytics', label: 'Analytics', icon: BarChart3, show: user?.role === 'admin' },
    { to: '/system', label: 'System Health', icon: Activity, show: staff },
    { to: '/users', label: 'User Management', icon: Users, show: user?.role === 'admin' },
  ]

  return (
    <aside
      className={cx('flex h-full shrink-0 flex-col border-r border-line bg-white transition-[width] duration-200', collapsed ? 'w-[64px]' : 'w-[260px]')}
      aria-label="Sidebar"
    >
      <div className={cx('flex h-14 items-center border-b border-line', collapsed ? 'justify-center px-2' : 'justify-between px-4')}>
        <Logo compact={collapsed} />
        {!collapsed && (
          <button onClick={onToggle} aria-label="Collapse sidebar" className="rounded-md p-1 text-subtle hover:bg-slate-100 hover:text-ink">
            <ChevronsLeft className="h-4 w-4" />
          </button>
        )}
      </div>

      <div className={cx('px-3 pt-3', collapsed && 'px-2')}>
        <button
          onClick={() => {
            newQuery()
            onNavigate?.()
            navigate('/')
          }}
          className={cx('flex h-9 w-full items-center justify-center gap-1.5 rounded-lg bg-brand text-sm font-medium text-white hover:bg-brand-hover')}
          aria-label="New query"
        >
          <Plus className="h-4 w-4" />
          {!collapsed && 'New Query'}
        </button>
      </div>

      <nav className={cx('mt-3 space-y-0.5', collapsed ? 'px-2' : 'px-3')}>
        {nav.filter((n) => n.show).map((n) => (
          <NavLink
            key={n.to}
            to={n.to}
            end={n.to === '/'}
            title={n.label}
            onClick={onNavigate}
            className={({ isActive }) =>
              cx('flex h-8 items-center gap-2.5 rounded-md px-2 text-[13px] font-medium', collapsed && 'justify-center',
                isActive ? 'bg-brand-soft text-brand' : 'text-muted hover:bg-slate-50 hover:text-ink')
            }
          >
            <n.icon className="h-4 w-4 shrink-0" />
            {!collapsed && n.label}
          </NavLink>
        ))}
      </nav>

      {!collapsed && (
        <>
          <div className="mt-5 px-4">
            <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-subtle">Department</div>
            <div className="flex flex-wrap gap-1.5" role="group" aria-label="Department filter">
              {DEPARTMENTS.map((d) => (
                <button
                  key={d}
                  onClick={() => setDepartment(d)}
                  aria-pressed={department === d}
                  className={cx('rounded-full border px-2.5 py-1 text-[12px] font-medium',
                    department === d ? 'border-brand bg-brand text-white' : 'border-line bg-white text-muted hover:border-slate-300 hover:text-ink')}
                >
                  {d}
                </button>
              ))}
            </div>
          </div>

          <div className="mt-5 min-h-0 flex-1 overflow-y-auto px-3 pb-3">
            <div className="mb-1 px-1 text-[11px] font-semibold uppercase tracking-wide text-subtle">Recent Policy Queries</div>
            {historyError && <p className="px-1 text-xs text-red-700">{historyError}</p>}
            {!historyError && history.length === 0 && <p className="px-1 py-1 text-xs text-subtle">Your questions will appear here.</p>}
            {groups.map((g) => g.items.length > 0 && (
              <div key={g.label} className="mt-2">
                <div className="px-1 pb-1 text-[11px] text-subtle">{g.label}</div>
                {g.items.slice(0, 12).map((h) => (
                  <button
                    key={h.id}
                    onClick={() => openHistory(h)}
                    title={h.question}
                    className="block w-full truncate rounded-md px-2 py-1.5 text-left text-[13px] text-muted hover:bg-slate-50 hover:text-ink"
                  >
                    {h.question}
                  </button>
                ))}
              </div>
            ))}
          </div>
        </>
      )}
      {collapsed && <div className="flex-1" />}

      <div className={cx('border-t border-line', collapsed ? 'p-2' : 'p-3')}>
        {collapsed ? (
          <button onClick={onToggle} aria-label="Expand sidebar" className="flex w-full justify-center rounded-md p-1.5 text-subtle hover:bg-slate-100 hover:text-ink">
            <ChevronsRight className="h-4 w-4" />
          </button>
        ) : (
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-100 text-[12px] font-semibold text-muted">
              {user?.display_name.split(' ').map((p) => p[0]).join('').slice(0, 2)}
            </div>
            <div className="min-w-0 flex-1">
              <div className="truncate text-[13px] font-medium text-ink">{user?.display_name}</div>
              <div className="flex items-center gap-1 text-[11px] text-subtle">
                <span>{user && ROLE_LABEL[user.role]}</span>
                <span>·</span>
                <span className="truncate">{user?.department}</span>
              </div>
            </div>
            <NavLink to="/settings" aria-label="User settings" className="rounded-md p-1.5 text-subtle hover:bg-slate-100 hover:text-ink">
              <Settings className="h-4 w-4" />
            </NavLink>
          </div>
        )}
      </div>
    </aside>
  )
}

function groupHistory(history: HistoryItem[], now: number) {
  const startToday = new Date(now)
  startToday.setHours(0, 0, 0, 0)
  const today: HistoryItem[] = []
  const week: HistoryItem[] = []
  const older: HistoryItem[] = []
  history.forEach((h) => {
    const t = new Date(h.created_at.endsWith('Z') || h.created_at.includes('+') ? h.created_at : `${h.created_at}Z`).getTime()
    if (t >= startToday.getTime()) today.push(h)
    else if (now - t < 7 * 86400_000) week.push(h)
    else older.push(h)
  })
  return [{ label: 'Today', items: today }, { label: 'Previous 7 Days', items: week }, { label: 'Older', items: older }]
}
