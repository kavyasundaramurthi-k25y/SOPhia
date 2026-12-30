import { BarChart3 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Badge, Card, EmptyState, ErrorBanner, PageHeader, Spinner, Stat } from '../../components/shared/ui'
import { api, errorMessage, type AnalyticsOverview, type RetrievalActivity } from '../../services/api'
import { formatMs } from '../../utils/format'

export default function Analytics() {
  const [ov, setOv] = useState<AnalyticsOverview | null>(null)
  const [act, setAct] = useState<RetrievalActivity | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([api.analytics(), api.retrievalActivity()])
      .then(([o, a]) => { setOv(o); setAct(a) })
      .catch((e) => setError(errorMessage(e)))
  }, [])

  if (error) return <div className="mx-auto max-w-6xl px-6 py-6"><ErrorBanner message={error} /></div>
  if (!ov || !act) return <div className="px-6 py-6"><Spinner label="Loading analytics…" /></div>

  const q = ov.queries
  const maxPolicy = Math.max(1, ...ov.top_policies.map((p) => p.count))
  return (
    <div className="mx-auto max-w-6xl px-6 py-6">
      <PageHeader title="Admin Analytics" description="Usage and answer quality, computed from this system's own query logs and feedback." actions={<Badge color="teal">Live system data · no sample data</Badge>} />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Indexed documents" value={ov.documents.total} hint={`${ov.documents.active} active · ${ov.documents.superseded} superseded · ${ov.documents.chunks} chunks`} />
        <Stat label="Total queries" value={q.total} hint={`${q.last_7_days} in the last 7 days`} />
        <Stat label="Insufficient evidence" value={q.abstention_rate == null ? '—' : `${Math.round(q.abstention_rate * 100)}%`} hint={`${q.abstained} questions abstained`} />
        <Stat label="Fully verified answers" value={ov.citations.fully_verified_rate == null ? '—' : `${Math.round(ov.citations.fully_verified_rate * 100)}%`} hint={`${ov.citations.claims_checked} statements checked${ov.citations.claims_supported_rate == null ? '' : `, ${Math.round(ov.citations.claims_supported_rate * 100)}% supported`}`} />
        <Stat label="Average response time" value={formatMs(q.avg_latency_ms)} hint={`retrieval ${formatMs(act.retrieval_latency_ms.mean)}`} />
        <Stat label="Invalid citations removed" value={ov.citations.answers_with_invalid_citations_removed} hint="answers corrected before display" />
        <Stat label="Conflicts disclosed" value={q.with_conflicts} hint="answers citing contradictory policies" />
        <Stat label="Feedback" value={`${ov.feedback.up} / ${ov.feedback.down}`} hint="helpful / not helpful" />
      </div>

      {q.total === 0 ? (
        <div className="mt-6"><EmptyState icon={<BarChart3 className="h-6 w-6" />} title="No questions asked yet">Charts appear once employees start asking questions.</EmptyState></div>
      ) : (
        <div className="mt-4 grid gap-4 lg:grid-cols-[1.4fr_1fr]">
          <Card className="p-4">
            <div className="text-[13px] font-semibold">Questions per day (last 14 days)</div>
            <div className="mt-2 h-[210px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={q.daily} margin={{ top: 6, right: 4, left: -24, bottom: 0 }}>
                  <CartesianGrid vertical={false} stroke="#E2E8F0" />
                  <XAxis dataKey="date" tickFormatter={(d: string) => d.slice(5)} tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: '#E2E8F0' }} cursor={{ fill: '#F1F5F9' }} />
                  <Bar dataKey="queries" name="Questions" fill="#257de0" radius={[3, 3, 0, 0]} maxBarSize={22} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>
          <Card className="p-4">
            <div className="text-[13px] font-semibold">Most cited policies</div>
            <ul className="mt-3 space-y-2.5">
              {ov.top_policies.map((p) => (
                <li key={p.policy_id}>
                  <div className="flex justify-between text-[12.5px]"><span className="truncate text-ink">{p.title}</span><span className="score-badge text-muted">{p.count}</span></div>
                  <div className="mt-1 h-1.5 rounded-full bg-slate-100"><div className="h-full rounded-full bg-brand/70" style={{ width: `${(p.count / maxPolicy) * 100}%` }} /></div>
                </li>
              ))}
              {ov.top_policies.length === 0 && <li className="text-[12.5px] text-subtle">No citations yet.</li>}
            </ul>
          </Card>
        </div>
      )}

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card className="p-4">
          <div className="text-[13px] font-semibold">Questions by asker's department</div>
          <ul className="mb-4 mt-2 space-y-1 text-[12.5px]">
            {ov.asking_departments.map((d) => <li key={d.department} className="flex justify-between"><span className="text-muted">{d.department}</span><span className="score-badge">{d.count}</span></li>)}
            {ov.asking_departments.length === 0 && <li className="text-subtle">—</li>}
          </ul>
          <div className="text-[13px] font-semibold">Departments asked about</div>
          <ul className="mt-2 space-y-1 text-[12.5px]">
            {ov.departments.map((d) => <li key={d.department} className="flex justify-between"><span className="text-muted">{d.department}</span><span className="score-badge">{d.count}</span></li>)}
            {ov.departments.length === 0 && <li className="text-subtle">—</li>}
          </ul>
          <div className="mt-4 text-[13px] font-semibold">Policy categories</div>
          <ul className="mt-2 space-y-1 text-[12.5px]">
            {ov.categories.map((c) => <li key={c.category} className="flex justify-between"><span className="text-muted">{c.category}</span><span className="score-badge">{c.count}</span></li>)}
          </ul>
        </Card>
        <Card className="p-4 lg:col-span-2">
          <div className="text-[13px] font-semibold">Questions with insufficient evidence</div>
          <p className="text-[11px] text-subtle">Candidates for new or clearer policies.</p>
          <ul className="mt-2 divide-y divide-line">
            {ov.insufficient_evidence.map((x, i) => (
              <li key={i} className="py-2">
                <div className="text-[13px] text-ink">{x.question}</div>
                <div className="text-[11px] text-subtle">{x.reason}</div>
                {x.restricted_match && <div className="mt-1"><Badge color="amber">A document this user cannot access matches</Badge></div>}
              </li>
            ))}
            {ov.insufficient_evidence.length === 0 && <li className="py-2 text-[12.5px] text-subtle">None so far.</li>}
          </ul>
        </Card>
      </div>

      {q.total > 0 && (
        <Card className="mt-4 p-4">
          <div className="text-[13px] font-semibold">Average response time per day (ms)</div>
          <div className="mt-2 h-[180px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={q.daily} margin={{ top: 6, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke="#E2E8F0" />
                <XAxis dataKey="date" tickFormatter={(d: string) => d.slice(5)} tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 10, fill: '#64748B' }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8, borderColor: '#E2E8F0' }} formatter={(v) => [`${Math.round(Number(v))} ms`, 'Average']} />
                <Line dataKey="avg_latency_ms" stroke="#257de0" strokeWidth={2} dot={{ r: 4, fill: '#257de0', stroke: '#fff', strokeWidth: 2 }} connectNulls />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}

      <Card className="mt-4">
        <div className="flex items-center justify-between border-b border-line px-4 py-2">
          <div className="text-[13px] font-semibold">Recent retrieval activity</div>
          <div className="score-badge text-[11px] text-subtle">
            retrieval latency mean {act.retrieval_latency_ms.mean ?? '—'} ms · p95 {act.retrieval_latency_ms.p95?.toFixed?.(1) ?? '—'} ms
          </div>
        </div>
        <div className="max-h-[360px] overflow-y-auto">
          <table className="w-full text-[12.5px]">
            <thead className="sticky top-0 bg-slate-50 text-subtle">
              <tr><th className="px-4 py-1.5 text-left font-medium">Question</th><th className="px-2 py-1.5 text-left font-medium">Status</th><th className="px-2 py-1.5 text-right font-medium">Coverage</th><th className="px-2 py-1.5 text-right font-medium">Citations</th><th className="px-4 py-1.5 text-right font-medium">Latency</th></tr>
            </thead>
            <tbody>
              {act.recent.map((r) => (
                <tr key={r.id} className="border-t border-line">
                  <td className="px-4 py-1.5 text-ink">{r.question}</td>
                  <td className="px-2 py-1.5"><Badge color={r.status === 'verified' ? 'teal' : r.status === 'abstained' ? 'slate' : 'amber'}>{r.status}</Badge></td>
                  <td className="score-badge px-2 py-1.5 text-right">{r.coverage?.toFixed(2) ?? '—'}</td>
                  <td className="score-badge px-2 py-1.5 text-right">{r.n_citations}</td>
                  <td className="score-badge px-4 py-1.5 text-right">{Math.round(r.latency_ms)} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}
