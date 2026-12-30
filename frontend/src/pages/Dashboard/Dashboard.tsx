import { CircleCheck, CircleHelp, FileText, LayoutDashboard, MessageSquare, TriangleAlert } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Badge, Button, Card, EmptyState, ErrorBanner, PageHeader, Spinner, Stat } from '../../components/shared/ui'
import { useAuth } from '../../hooks/useAuth'
import { api, errorMessage, type DashboardData } from '../../services/api'
import type { Health } from '../../types'
import { formatDateTime, formatMs } from '../../utils/format'
import { COMPONENT_LABELS, HealthIcon } from '../System/health'

const AXIS = { fontSize: 11, fill: '#64748B' }
const TOOLTIP = { fontSize: 12, borderRadius: 8, borderColor: '#E2E8F0' }

export default function Dashboard() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [data, setData] = useState<DashboardData | null>(null)
  const [health, setHealth] = useState<Health | null>(null)
  const [healthError, setHealthError] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    setError(null)
    api.dashboard().then(setData).catch((e) => setError(errorMessage(e)))
    api.health().then((h) => { setHealth(h); setHealthError(false) }).catch(() => setHealthError(true))
  }, [])
  useEffect(load, [load])

  if (error) return <div className="mx-auto max-w-6xl px-4 py-6 sm:px-6"><ErrorBanner message={error} onRetry={load} /></div>
  if (!data) return <div className="px-6 py-6"><Spinner label="Loading dashboard…" /></div>

  const { documents: d, queries: q } = data
  const system = data.scope === 'system'
  const departments = Object.entries(d.by_department).sort((a, b) => b[1] - a[1])
  const maxDept = Math.max(1, ...departments.map(([, n]) => n))
  const daily = q.daily.map((x) => ({ ...x, day: x.date.slice(5) }))

  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
      <PageHeader
        title="Dashboard"
        description={system ? 'All documents and questions in this system.' : 'The documents you can access and the questions you have asked.'}
        actions={<Button variant="primary" icon={<MessageSquare className="h-3.5 w-3.5" />} onClick={() => navigate('/')}>Ask a question</Button>}
      />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        <Stat label="Indexed documents" value={d.total} hint={`${d.chunks} searchable passages`} />
        <Stat label="Active policies" value={d.active} hint={d.scheduled ? `${d.scheduled} scheduled` : 'currently in effect'} />
        <Stat label="Superseded versions" value={d.superseded} hint="kept for historical questions" />
        <Stat label={system ? 'Total questions' : 'Your questions'} value={q.total} hint={`${q.verified} fully verified`} />
        <Stat label="Questions answered" value={q.answer_rate == null ? '—' : `${Math.round(q.answer_rate * 100)}%`} hint="found enough evidence to answer" />
        <Stat label="Average response time" value={formatMs(q.avg_latency_ms)} hint={q.p95_latency_ms == null ? 'no questions yet' : `95th percentile ${formatMs(q.p95_latency_ms)}`} />
      </div>
      {d.failed > 0 && user?.role === 'admin' && (
        <div className="mt-3 flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[13px] text-red-800">
          <TriangleAlert className="h-4 w-4" /> {d.failed} document{d.failed > 1 ? 's' : ''} failed to process.
          <Link to="/knowledge-base" className="font-medium underline underline-offset-2">Review</Link>
        </div>
      )}

      {q.total === 0 ? (
        <div className="mt-4"><EmptyState icon={<LayoutDashboard className="h-6 w-6" />} title="No questions yet">Usage charts appear after the first question.</EmptyState></div>
      ) : (
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <Card className="p-4">
            <h2 className="text-[13px] font-semibold">Questions per day, last 14 days</h2>
            <div className="mt-2 h-[220px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={daily} margin={{ top: 6, right: 4, left: -24, bottom: 0 }}>
                  <CartesianGrid vertical={false} stroke="#E2E8F0" />
                  <XAxis dataKey="day" tick={AXIS} axisLine={false} tickLine={false} />
                  <YAxis allowDecimals={false} tick={AXIS} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={TOOLTIP} cursor={{ fill: '#F1F5F9' }} />
                  <Legend iconSize={8} formatter={(v) => <span className="text-[11px] text-muted">{String(v)}</span>} />
                  <Bar dataKey="answered" name="Answered" stackId="q" fill="#257de0" stroke="#fff" strokeWidth={1} maxBarSize={22} />
                  <Bar dataKey="abstained" name="Not enough evidence" stackId="q" fill="#f47230" stroke="#fff" strokeWidth={1} maxBarSize={22} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card className="p-4">
            <h2 className="text-[13px] font-semibold">Average response time per day (ms)</h2>
            <div className="mt-2 h-[220px]">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={daily} margin={{ top: 6, right: 8, left: -12, bottom: 0 }}>
                  <CartesianGrid vertical={false} stroke="#E2E8F0" />
                  <XAxis dataKey="day" tick={AXIS} axisLine={false} tickLine={false} />
                  <YAxis tick={AXIS} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={TOOLTIP} formatter={(v) => [`${Math.round(Number(v))} ms`, 'Average']} />
                  <Line dataKey="avg_latency_ms" name="Average" stroke="#257de0" strokeWidth={2} dot={{ r: 4, fill: '#257de0', stroke: '#fff', strokeWidth: 2 }} connectNulls />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </div>
      )}

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <h2 className="border-b border-line px-4 py-2.5 text-[13px] font-semibold">Recent activity</h2>
          <ul className="divide-y divide-line">
            {data.recent_activity.map((a) => (
              <li key={`${a.type}-${a.id}`} className="flex items-center gap-3 px-4 py-2.5">
                {a.type === 'document' ? <FileText className="h-4 w-4 shrink-0 text-subtle" /> : a.status === 'abstained' ? <CircleHelp className="h-4 w-4 shrink-0 text-subtle" /> : <CircleCheck className="h-4 w-4 shrink-0 text-verify" />}
                <div className="min-w-0 flex-1">
                  {a.type === 'document'
                    ? <Link to={`/documents/${encodeURIComponent(a.id)}`} className="block truncate text-[13px] text-ink hover:text-brand">{a.title}</Link>
                    : <span className="block truncate text-[13px] text-ink">{a.title}</span>}
                  <span className="text-[11px] text-subtle">{a.type === 'document' ? 'Indexed' : a.status === 'abstained' ? 'Not enough evidence' : a.status === 'verified' ? 'Verified answer' : 'Partly verified answer'} · {formatDateTime(a.at)}</span>
                </div>
              </li>
            ))}
            {data.recent_activity.length === 0 && <li className="px-4 py-4 text-[13px] text-subtle">Nothing has happened yet.</li>}
          </ul>
        </Card>
        <div className="space-y-4">
          <Card className="p-4">
            <div className="flex items-center justify-between">
              <h2 className="text-[13px] font-semibold">System status</h2>
              {health && <Badge color={health.status === 'ok' ? 'teal' : 'amber'}>{health.status === 'ok' ? 'Operational' : 'Degraded'}</Badge>}
            </div>
            {healthError && <p className="mt-2 text-[12.5px] text-red-700">The health check could not be reached.</p>}
            <ul className="mt-2 space-y-1.5">
              {health && Object.entries(health.components).map(([k, c]) => (
                <li key={k} className="flex items-center gap-2 text-[12.5px] text-muted"><HealthIcon status={c.status} />{COMPONENT_LABELS[k] ?? k}</li>
              ))}
            </ul>
          </Card>
          <Card className="p-4">
            <h2 className="text-[13px] font-semibold">Active policies by department</h2>
            <ul className="mt-3 space-y-2.5">
              {departments.map(([name, n]) => (
                <li key={name}>
                  <div className="flex justify-between text-[12.5px]"><span className="text-muted">{name}</span><span className="score-badge">{n}</span></div>
                  <div className="mt-1 h-1.5 rounded-full bg-slate-100"><div className="h-full rounded-full bg-[#257de0]" style={{ width: `${(n / maxDept) * 100}%` }} /></div>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  )
}
