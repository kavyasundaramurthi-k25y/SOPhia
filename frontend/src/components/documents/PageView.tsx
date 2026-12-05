import { useEffect, useRef, type ReactNode } from 'react'
import type { Block } from '../../types'
import { cx } from '../shared/ui'

const norm = (s: string) => s.replace(/\*\*/g, '').replace(/\s+/g, ' ').trim().toLowerCase()

/** Wrap every occurrence of the needles in <mark>. Matching is whitespace/case-insensitive. */
export function highlight(text: string, needles: string[]): ReactNode {
  const ns = needles.map((n) => n.replace(/^\|\s*|\s*\|$/g, '').trim()).filter((n) => n.length > 6)
  if (!ns.length) return text
  const lower = text.toLowerCase()
  const ranges: [number, number][] = []
  for (const n of ns) {
    const parts = n.includes('|') ? n.split('|').map((x) => x.trim()).filter(Boolean) : [n]
    for (const p of parts) {
      const i = lower.indexOf(p.toLowerCase())
      if (i >= 0) ranges.push([i, i + p.length])
    }
  }
  if (!ranges.length) return text
  ranges.sort((a, b) => a[0] - b[0])
  const merged: [number, number][] = []
  for (const r of ranges) {
    const last = merged[merged.length - 1]
    if (last && r[0] <= last[1]) last[1] = Math.max(last[1], r[1])
    else merged.push([...r])
  }
  const out: ReactNode[] = []
  let pos = 0
  merged.forEach(([a, b], i) => {
    if (a > pos) out.push(text.slice(pos, a))
    out.push(<mark key={i} className="evidence">{text.slice(a, b)}</mark>)
    pos = b
  })
  if (pos < text.length) out.push(text.slice(pos))
  return out
}

function TableBlock({ md, needles }: { md: string; needles: string[] }) {
  const rows = md
    .split('\n')
    .filter((l) => l.trim().startsWith('|') && !/^\|\s*-{2,}/.test(l.trim()))
    .map((l) => l.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim()))
  const [head, ...body] = rows
  const hit = (cells: string[]) => needles.some((n) => n.includes('|') && norm(n).replace(/\s*\|\s*/g, '|').includes(norm(cells.join('|')).replace(/\s*\|\s*/g, '|')))
  return (
    <div className="my-2 overflow-x-auto rounded-lg border border-line">
      <table className="w-full text-left text-[13px]">
        <thead className="bg-slate-50 text-muted">
          <tr>{head?.map((h, i) => <th key={i} className="px-2.5 py-1.5 font-medium">{h}</th>)}</tr>
        </thead>
        <tbody>
          {body.map((r, i) => (
            <tr key={i} className={cx('border-t border-line', hit(r) && 'bg-amber-50')}>
              {r.map((c, j) => <td key={j} className="px-2.5 py-1.5">{hit(r) ? <mark className="evidence">{c}</mark> : c}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function PageView({ blocks, needles = [], passage, scrollToSection }: { blocks: Block[]; needles?: string[]; passage?: string; scrollToSection?: string | null }) {
  const ref = useRef<HTMLDivElement>(null)
  const passageNorm = passage ? norm(passage) : ''
  const inPassage = (b: Block) => !!passageNorm && b.type !== 'heading' && passageNorm.includes(norm(b.text).slice(0, 80))

  useEffect(() => {
    const root = ref.current
    if (!root) return
    const target = root.querySelector('mark.evidence') ?? root.querySelector('[data-passage="true"]') ??
      (scrollToSection ? root.querySelector(`[data-section="${CSS.escape(scrollToSection)}"]`) : null)
    if (target && 'scrollIntoView' in target) (target as HTMLElement).scrollIntoView({ block: 'center', behavior: 'smooth' })
  }, [blocks, needles, scrollToSection])

  return (
    <div ref={ref} className="space-y-1.5 text-[13.5px] leading-relaxed text-ink">
      {blocks.map((b, i) => {
        const p = inPassage(b)
        const common = { 'data-passage': p ? 'true' : undefined, 'data-section': b.type === 'heading' ? b.section : undefined }
        const wrap = (child: ReactNode) => (
          <div key={i} {...common} className={cx('rounded-md px-2 py-0.5', p && 'border-l-2 border-brand/50 bg-brand-soft/50')}>{child}</div>
        )
        if (b.type === 'heading')
          return (
            <div key={i} {...common} className={cx('pt-2 font-display font-semibold text-ink', b.level <= 1 ? 'text-[15px]' : 'text-[14px]')}>
              {b.text}
            </div>
          )
        if (b.type === 'table') return wrap(<TableBlock md={b.text} needles={needles} />)
        if (b.type === 'list_item') return wrap(<div className="pl-3">{highlight(b.text, needles)}</div>)
        return wrap(<p>{highlight(b.text, needles)}</p>)
      })}
    </div>
  )
}
