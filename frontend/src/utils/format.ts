/** The API sends UTC timestamps, sometimes without an offset. */
export function parseUtc(s: string): Date {
  return new Date(/(Z|[+-]\d{2}:?\d{2})$/.test(s) ? s : `${s}Z`)
}

export const formatDateTime = (s: string) => parseUtc(s).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export const formatMs = (ms: number | null | undefined) =>
  ms == null ? '—' : ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.round(ms)} ms`
