import type { ReactNode } from 'react'
import type { Citation } from '../../types'

/**
 * Minimal, safe renderer for SOPhia answers: paragraphs, bullet lists, **bold**
 * and inline citation markers [n]. Text is rendered as React text nodes, so
 * nothing from a document can inject HTML.
 */
export function AnswerMarkdown({ text, citations, onCite }: { text: string; citations: Citation[]; onCite: (c: Citation) => void }) {
  const byN = new Map(citations.map((c) => [c.n, c]))
  const blocks: ReactNode[] = []
  let list: string[] = []
  const flush = () => {
    if (list.length) {
      blocks.push(
        <ul key={`ul-${blocks.length}`} className="my-2 list-disc space-y-1 pl-5 marker:text-slate-400">
          {list.map((li, i) => <li key={i}>{inline(li, byN, onCite)}</li>)}
        </ul>,
      )
      list = []
    }
  }
  text.split('\n').forEach((raw) => {
    const line = raw.trim()
    if (!line) return flush()
    const m = line.match(/^[-*•]\s+(.*)$/)
    if (m) return void list.push(m[1])
    flush()
    const note = line.match(/^\*\*(Version note|Conflicting policies):\*\*\s*(.*)$/)
    if (note) {
      const conflict = note[1] === 'Conflicting policies'
      blocks.push(
        <div key={`n-${blocks.length}`} className={conflict ? 'my-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[13px] text-amber-900' : 'my-2 rounded-lg border border-line bg-slate-50 px-3 py-2 text-[13px] text-muted'}>
          <span className="font-semibold">{note[1]}: </span>
          {inline(note[2], byN, onCite)}
        </div>,
      )
      return
    }
    blocks.push(<p key={`p-${blocks.length}`} className="my-1.5">{inline(line, byN, onCite)}</p>)
  })
  flush()
  return <div className="text-[15px] leading-relaxed text-ink">{blocks}</div>
}

function inline(s: string, byN: Map<number, Citation>, onCite: (c: Citation) => void): ReactNode[] {
  const out: ReactNode[] = []
  const re = /(\*\*[^*]+\*\*|\[\d{1,2}\])/g
  let last = 0
  let m: RegExpExecArray | null
  while ((m = re.exec(s))) {
    if (m.index > last) out.push(s.slice(last, m.index))
    const tok = m[0]
    if (tok.startsWith('**')) out.push(<strong key={m.index} className="font-semibold">{tok.slice(2, -2)}</strong>)
    else {
      const n = Number(tok.slice(1, -1))
      const c = byN.get(n)
      out.push(
        c ? (
          <button
            key={m.index}
            onClick={() => onCite(c)}
            aria-label={`Open source ${n}: ${c.title}, page ${c.page}`}
            className="mx-0.5 inline-flex h-[18px] min-w-[18px] -translate-y-px items-center justify-center rounded border border-teal-200 bg-verify-soft px-1 align-middle font-mono text-[11px] font-medium text-verify hover:border-verify hover:bg-teal-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-verify/40"
          >
            {n}
          </button>
        ) : (
          <span key={m.index} className="font-mono text-[11px] text-slate-400">{tok}</span>
        ),
      )
    }
    last = m.index + tok.length
  }
  if (last < s.length) out.push(s.slice(last))
  return out
}
