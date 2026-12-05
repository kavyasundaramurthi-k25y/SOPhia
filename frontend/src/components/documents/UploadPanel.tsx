import { Check, CircleAlert, Loader2, UploadCloud } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type DragEvent } from 'react'
import { api, errorMessage } from '../../services/api'
import type { DocumentInfo } from '../../types'
import { Card, cx } from '../shared/ui'

export const PIPELINE = [
  { key: 'uploaded', label: 'Upload' },
  { key: 'extracting', label: 'Extract' },
  { key: 'cleaning', label: 'Clean' },
  { key: 'chunking', label: 'Chunk' },
  { key: 'embedding', label: 'Embed' },
  { key: 'indexing', label: 'Index' },
  { key: 'ready', label: 'Ready' },
]
const ACCEPT = ['.pdf', '.docx', '.txt', '.md', '.markdown']
const MAX_MB = 25

export function PipelineSteps({ doc, uploadPct }: { doc?: DocumentInfo; uploadPct?: number }) {
  const status = doc?.processing_status ?? 'uploading'
  const failed = status === 'failed'
  const idx = doc ? PIPELINE.findIndex((s) => s.key === status) : -1
  const done = new Set((doc?.processing_log ?? []).map((l) => l.stage))
  return (
    <ol className="flex flex-wrap items-center gap-1.5" aria-label="Processing status">
      {PIPELINE.map((s, i) => {
        const complete = done.has(s.key) && (s.key === 'ready' || i < idx || status === 'ready')
        const current = !failed && (i === idx || (!doc && i === 0)) && status !== 'ready'
        const ms = doc?.processing_log.find((l) => l.stage === s.key)?.ms
        return (
          <li key={s.key} className="flex items-center gap-1.5">
            <span
              title={ms != null ? `${ms} ms` : undefined}
              className={cx('inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-[11px] font-medium',
                complete ? 'border-teal-200 bg-verify-soft text-verify' : current ? 'border-blue-200 bg-brand-soft text-brand' : 'border-line bg-white text-subtle',
                failed && i === Math.max(idx + 1, 1) && 'border-red-200 bg-red-50 text-red-700')}
            >
              {complete ? <Check className="h-3 w-3" /> : current ? <Loader2 className="h-3 w-3 animate-spin" /> : null}
              {s.label}
              {!doc && i === 0 && uploadPct != null && ` ${uploadPct}%`}
            </span>
            {i < PIPELINE.length - 1 && <span className="h-px w-2 bg-line" />}
          </li>
        )
      })}
    </ol>
  )
}

interface UploadItem {
  key: string
  name: string
  pct: number
  doc?: DocumentInfo
  error?: string
}

export function UploadPanel({ onChanged }: { onChanged: () => void }) {
  const [items, setItems] = useState<UploadItem[]>([])
  const [drag, setDrag] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  const update = (key: string, patch: Partial<UploadItem>) => setItems((it) => it.map((x) => (x.key === key ? { ...x, ...patch } : x)))

  const poll = useCallback((key: string, id: string) => {
    const tick = async () => {
      try {
        const d = await api.document(id)
        update(key, { doc: d })
        if (d.processing_status === 'ready' || d.processing_status === 'failed') {
          onChanged()
          return
        }
      } catch (e) {
        update(key, { error: errorMessage(e) })
        return
      }
      setTimeout(tick, 700)
    }
    tick()
  }, [onChanged])

  const start = (files: FileList | File[]) => {
    Array.from(files).forEach((f) => {
      const key = `${f.name}-${Date.now()}-${Math.random()}`
      const ext = f.name.slice(f.name.lastIndexOf('.')).toLowerCase()
      if (!ACCEPT.includes(ext)) {
        setItems((it) => [{ key, name: f.name, pct: 0, error: `Unsupported file type ${ext || '(none)'}. Use PDF, DOCX, TXT or Markdown.` }, ...it])
        return
      }
      if (f.size > MAX_MB * 1024 * 1024) {
        setItems((it) => [{ key, name: f.name, pct: 0, error: `File is larger than ${MAX_MB} MB.` }, ...it])
        return
      }
      setItems((it) => [{ key, name: f.name, pct: 0 }, ...it])
      api
        .upload(f, (pct) => update(key, { pct }))
        .then((doc) => {
          update(key, { doc, pct: 100 })
          poll(key, doc.id)
        })
        .catch((e) => update(key, { error: errorMessage(e) }))
    })
  }

  useEffect(() => {
    const prevent = (e: Event) => e.preventDefault()
    window.addEventListener('dragover', prevent)
    window.addEventListener('drop', prevent)
    return () => {
      window.removeEventListener('dragover', prevent)
      window.removeEventListener('drop', prevent)
    }
  }, [])

  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    setDrag(false)
    if (e.dataTransfer.files.length) start(e.dataTransfer.files)
  }

  return (
    <Card className="p-4">
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setDrag(true)
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={onDrop}
        className={cx('flex flex-col items-center justify-center rounded-lg border border-dashed px-4 py-6 text-center transition-colors',
          drag ? 'border-brand bg-brand-soft/60' : 'border-slate-300 bg-slate-50/60')}
      >
        <UploadCloud className="h-6 w-6 text-subtle" />
        <p className="mt-2 text-sm text-ink">
          Drag policy files here or{' '}
          <button className="font-medium text-brand hover:underline" onClick={() => input.current?.click()}>browse</button>
        </p>
        <p className="mt-1 text-xs text-subtle">PDF, DOCX, TXT or Markdown · up to {MAX_MB} MB · metadata is read from the document control block</p>
        <input ref={input} type="file" multiple accept={ACCEPT.join(',')} className="hidden" aria-label="Upload files"
          onChange={(e) => e.target.files && start(e.target.files)} />
      </div>
      {items.length > 0 && (
        <ul className="mt-3 space-y-2">
          {items.map((it) => (
            <li key={it.key} className="rounded-lg border border-line px-3 py-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-[13px] font-medium text-ink">{it.name}</span>
                {it.doc && <span className="policy-id text-[11px] text-subtle">{it.doc.policy_id} v{it.doc.version}</span>}
              </div>
              <div className="mt-1.5">
                {it.error ? (
                  <p className="flex items-center gap-1.5 text-[12px] text-red-700"><CircleAlert className="h-3.5 w-3.5" /> {it.error}</p>
                ) : (
                  <PipelineSteps doc={it.doc} uploadPct={it.pct} />
                )}
                {it.doc?.processing_status === 'failed' && <p className="mt-1 text-[12px] text-red-700">{it.doc.processing_error}</p>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
