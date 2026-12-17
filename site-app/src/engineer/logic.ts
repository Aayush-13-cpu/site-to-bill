// Pure rules behind the engineer screens. Everything comes from synced masters; a missing setting shows as missing.
import { Draft, Line, Masters, RequestDraft, uuid } from '../store'

export type Progress = { item: Masters['boq_items'][number]; planned: number; done: number; line?: Line }

const itemOf = (m: Masters, id: unknown) => m.boq_items.find((b) => b.id === id)

/** Planned and done today per work item: the plan first, then work that was not planned. */
export function progressToday(m: Masters, projectId: number, date: string, draft?: Draft): Progress[] {
  const rows = new Map<number, Progress>()
  for (const p of m.plan ?? []) {
    const item = itemOf(m, p.boq_item_id)
    if (p.project_id === projectId && p.date === date && item) rows.set(item.id, { item, planned: p.quantity, done: 0 })
  }
  const add = (id: unknown, quantity: number, line?: Line) => {
    const item = itemOf(m, id)
    if (!item) return
    const row = rows.get(item.id) ?? { item, planned: 0, done: 0 }
    rows.set(item.id, { ...row, done: round(row.done + quantity), line: row.line ?? line })
  }
  // The phone's own log is newer than what the server last told us.
  if (draft?.work.length) draft.work.forEach((l) => add(l.boq_item_id, Number(l.quantity) || 0, l))
  else (m.done_today ?? []).filter((d) => d.project_id === projectId).forEach((d) => add(d.boq_item_id, d.quantity))
  return [...rows.values()]
}

export type Suggestion = { product_id: number; name: string; quantity: number; unit: string }

/** Material the reported work needs, from configured recipes only (M03-07). No recipe, no suggestion. */
export function suggestions(m: Masters, work: Line[]): Suggestion[] {
  const rows = new Map<string, Suggestion>()
  for (const line of work) {
    for (const r of (m.recipes ?? []).filter((x) => x.boq_item_id === line.boq_item_id)) {
      const product = m.products.find((p) => p.id === r.product_id)
      const quantity = (Number(line.quantity) || 0) * r.quantity * (1 + r.wastage_pct / 100)
      if (!product || quantity <= 0) continue
      const key = `${r.product_id}:${r.uom_id}`
      const row = rows.get(key) ?? { product_id: r.product_id, name: product.name, quantity: 0, unit: unitName(m, r.uom_id, product.uom) }
      rows.set(key, { ...row, quantity: round(row.quantity + quantity) })
    }
  }
  return [...rows.values()]
}

/** One issue request per work item, so every bag is charged to the right work. */
export function issueRequests(m: Masters, d: Draft): RequestDraft[] {
  const items = [...new Set(d.work.map((l) => l.boq_item_id))].filter((id): id is number => typeof id === 'number')
  return items.flatMap((boq_item_id) => {
    const done = d.work.filter((l) => l.boq_item_id === boq_item_id).reduce((n, l) => n + (Number(l.quantity) || 0), 0)
    const lines = (m.recipes ?? []).filter((r) => r.boq_item_id === boq_item_id && done > 0)
      .map((r) => ({ uuid: uuid(), product_id: r.product_id, uom_id: r.uom_id || undefined, quantity: round(done * r.quantity * (1 + r.wastage_pct / 100)) }))
    if (!lines.length) return []
    return [{ uuid: uuid(), user_id: d.user_id, project_id: d.project_id, boq_item_id, kind: 'issue' as const, needed_by: addDays(d.date, 1),
      priority: 'normal' as const, note: `For work on ${d.date}`, lines }]
  })
}

/** Where a line will probably come from. The server decides again when the request arrives. */
export function routeOf(m: Masters, product_id: number | null, quantity: number | null): { text: string; tone: 'blue' | 'green' | 'amber'; detail: string } {
  const own = m.crusher?.find((c) => c.product_id === product_id)?.quantity ?? 0
  if (own <= 0) return { text: 'Needs PO', tone: 'blue', detail: '' }
  if (own >= (quantity ?? 0)) return { text: 'From crusher', tone: 'green', detail: 'own crusher has stock' }
  return { text: 'Crusher + PO', tone: 'amber', detail: `own crusher has ${own}` }
}

export const onSite = (m: Masters, projectId: number, productId: number | null) =>
  m.materials?.find((x) => x.project_id === projectId && x.product_id === productId)

export const unitName = (m: Masters, uomId: number | false | undefined, fallback: string) => m.uoms?.find((u) => u.id === uomId)?.name ?? fallback
export const requestReady = (r: RequestDraft) =>
  !!r.boq_item_id && !!r.needed_by && r.lines.length > 0 && r.lines.every((l) => l.product_id && (l.quantity ?? 0) > 0)

export const round = (n: number) => Math.round(n * 1000) / 1000
export const num = (n: number) => round(n).toLocaleString('en-IN')
export const addDays = (iso: string, days: number) => {
  const d = new Date(`${iso}T12:00:00`)
  d.setDate(d.getDate() + days)
  return d.toLocaleDateString('en-CA')
}
/** "Wed 16 Dec" */
export const shortDate = (iso: string) => {
  const d = new Date(`${iso}T12:00:00`)
  return `${d.toLocaleDateString('en-GB', { weekday: 'short' })} ${d.getDate()} ${d.toLocaleDateString('en-GB', { month: 'short' })}`
}
export const dueText = (time?: string | null) => {
  if (!time) return ''
  const [h, min] = time.split(':').map(Number)
  return `Report due ${h % 12 || 12}:${String(min).padStart(2, '0')} ${h < 12 ? 'am' : 'pm'}`
}
