import { ChevronRight, Layers, Menu } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { CitationDrawer } from '../components/citations/CitationDrawer'
import { Sidebar } from '../components/sidebar/Sidebar'
import { useWorkspace } from '../hooks/useWorkspace'
import { api } from '../services/api'
import type { Health } from '../types'

const TITLES: Record<string, string> = {
  '/': 'Ask SOPhia',
  '/dashboard': 'Dashboard',
  '/knowledge-base': 'Knowledge Base',
  '/compare': 'Version Comparison',
  '/evaluation': 'Retrieval Evaluation',
  '/analytics': 'Analytics',
  '/system': 'System Health',
  '/settings': 'Settings',
  '/users': 'User Management',
}

export function AppLayout() {
  const [collapsed, setCollapsed] = useState(() => typeof window !== 'undefined' && window.innerWidth < 1024)
  const [mobileOpen, setMobileOpen] = useState(false)
  const { department, openCitation } = useWorkspace()
  const location = useLocation()
  const [health, setHealth] = useState<Health | null>(null)
  const [synced, setSynced] = useState<string | null>(null)

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth(null))
    api
      .documents()
      .then((docs) => {
        const latest = docs.map((d) => d.indexed_at).filter(Boolean).sort().pop()
        setSynced(latest ?? null)
      })
      .catch(() => setSynced(null))
  }, [location.pathname])

  useEffect(() => {
    if (location.pathname !== '/') openCitation(null)
  }, [location.pathname, openCitation])

  const section = location.pathname.startsWith('/documents/') ? 'Document Explorer' : TITLES[location.pathname] ?? 'SOPhia'
  const reranker = health?.components.reranker?.detail as
    | { backend?: string; model?: string; is_cross_encoder?: boolean; fallback?: boolean }
    | undefined
  const qdrantOk = health?.components.qdrant?.status === 'ok'
  // "Reranker Active" only when a real cross-encoder is loaded and passed its inference probe.
  const realReranker = !!reranker?.is_cross_encoder && !reranker?.fallback && health?.components.reranker?.status === 'ok'
  const modelLabel = realReranker ? 'Reranker' : reranker?.backend === 'none' ? 'No Reranker' : 'Fallback Reranker'
  const scope = department === 'All' ? 'All Verified Policies' : `${department} Policies`

  return (
    <div className="flex h-full overflow-hidden bg-canvas">
      <div className="hidden md:flex"><Sidebar collapsed={collapsed} onToggle={() => setCollapsed((c) => !c)} /></div>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden" role="dialog" aria-label="Navigation menu">
          <Sidebar collapsed={false} onToggle={() => setMobileOpen(false)} onNavigate={() => setMobileOpen(false)} />
          <button aria-label="Close menu" className="flex-1 bg-slate-900/40" onClick={() => setMobileOpen(false)} />
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-line bg-white/80 px-4 backdrop-blur sm:px-5">
          <button aria-label="Open menu" onClick={() => setMobileOpen(true)} className="rounded-md p-1.5 text-muted hover:bg-slate-100 md:hidden"><Menu className="h-5 w-5" /></button>
          <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-[13px]">
            <span className="text-subtle">Knowledge Base</span>
            <ChevronRight className="h-3.5 w-3.5 text-slate-300" />
            <span className="truncate font-medium text-ink">{section === 'Ask SOPhia' ? scope : section}</span>
          </nav>
          <div className="flex items-center gap-3">
            {synced && (
              <span className="hidden text-xs text-subtle md:inline">
                Last synced {new Date(synced.endsWith('Z') || synced.includes('+') ? synced : `${synced}Z`).toLocaleString()}
              </span>
            )}
            {health && (
              <span
                title={qdrantOk ? `Dense + BM25 hybrid search in Qdrant with RRF; reranker: ${reranker?.backend} ${reranker?.model ?? ''}` : 'Search index unavailable'}
                className={
                  qdrantOk && !realReranker
                    ? 'hidden sm:inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-[11px] font-medium text-amber-800'
                    : qdrantOk
                    ? 'hidden sm:inline-flex items-center gap-1.5 rounded-full border border-teal-200 bg-verify-soft px-2.5 py-1 text-[11px] font-medium text-verify'
                    : 'inline-flex items-center gap-1.5 rounded-full border border-red-200 bg-red-50 px-2.5 py-1 text-[11px] font-medium text-red-700'
                }
              >
                <Layers className="h-3 w-3" />
                {qdrantOk ? `Hybrid Search + ${modelLabel} Active` : 'Search index offline'}
              </span>
            )}
          </div>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto">
          <Outlet />
        </main>
      </div>
      <CitationDrawer />
    </div>
  )
}
