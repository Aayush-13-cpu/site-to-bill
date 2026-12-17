// Store screens' logic (PRD v2 M05; mockup pages 1–3). Contract: docs/api/sync.md §1 (masters 1.2.0), §4.1–4.4, §5.
// Server figures are "confirmed"; ops still in the outbox are shown separately as "waiting to sync".
import { Op, enqueue } from './outbox'
import { Attention, Masters, getPref, putPhoto, putPref, uuid } from './store'

export type Plan =
  | { status: 'no_plan' }
  | { status: 'within' | 'exceeded'; allowance: number; issued_before: number; issued_after: number }

/** Within plan / exceeded (M05-03). No configured recipe -> "no plan", never a default (PROGRESS.md Q4). */
export function planFor(m: Masters, ops: Op[], boqItemId: number, productId: number, qty: number): Plan {
  const plan = m.plans?.find((p) => p.boq_item_id === boqItemId && p.product_id === productId)
  if (!plan) return { status: 'no_plan' }
  const pending = ops
    .filter((o) => o.action === 'stock.issue')
    .map((o) => o.payload as IssuePayload)
    .filter((p) => p.boq_item_id === boqItemId && p.product_id === productId)
    .reduce((n, p) => n + p.quantity, 0)
  const before = plan.issued + pending
  const after = before + qty
  return { status: after > plan.allowance + 1e-9 ? 'exceeded' : 'within', allowance: plan.allowance, issued_before: before, issued_after: after }
}

export type ReceiptPayload = {
  uuid: string; store_id: number; receipt_line_id: number; quantity: number
  vehicle: string; challan: string; condition: 'good' | 'damaged' | 'short'; note: string
}
export type IssuePayload = {
  uuid: string; store_id: number; product_id: number; boq_item_id: number; quantity: number; recipient: string; note: string
}
export type TransferPayload =
  | { uuid: string; step: 'dispatch'; store_id: number; to_store_id: number; product_id: number; quantity: number; note: string }
  | { uuid: string; step: 'receive'; dispatch_uuid: string; quantity: number; note: string }
export type CountPayload = { uuid: string; store_id: number; lines: { product_id: number; counted: number }[] }

/** Server stock in a store. */
export const serverStock = (m: Masters, storeId: number, productId: number) =>
  m.stock?.find((s) => s.store_id === storeId && s.product_id === productId)?.quantity ?? 0

/** Change in a store's stock from ops still waiting to sync (+ in, − out). */
export function pendingDelta(m: Masters, ops: Op[], storeId: number, productId: number): number {
  let n = 0
  for (const o of ops) {
    if (o.action === 'stock.receipt') {
      const p = o.payload as ReceiptPayload
      const line = m.open_receipts?.find((r) => r.id === p.receipt_line_id)
      if (p.store_id === storeId && line?.product_id === productId) n += p.quantity
    } else if (o.action === 'stock.issue') {
      const p = o.payload as IssuePayload
      if (p.store_id === storeId && p.product_id === productId) n -= p.quantity
    } else if (o.action === 'stock.transfer') {
      const p = o.payload as TransferPayload
      if (p.step === 'dispatch' && p.store_id === storeId && p.product_id === productId) n -= p.quantity
      if (p.step === 'receive') {
        const t = m.in_transit?.find((x) => x.uuid === p.dispatch_uuid)
        if (t?.to_store_id === storeId && t.product_id === productId) n += p.quantity
      }
    }
  }
  return n
}

/** Receipts already queued for an open PO line (so the balance preview is right before sync). */
export const pendingReceived = (ops: Op[], lineId: number) =>
  ops.filter((o) => o.action === 'stock.receipt' && (o.payload as ReceiptPayload).receipt_line_id === lineId)
    .reduce((n, o) => n + (o.payload as ReceiptPayload).quantity, 0)

export type AttentionRow = { key: string; title: string; detail: string; chip: string; tone: 'amber' | 'blue' | 'red' | 'green'; op?: Op }

/** Needs-attention list (mockup p1): server alerts for this store plus this phone's rejected/conflicting ops. */
export function attentionRows(m: Masters, ops: Op[], storeId: number): AttentionRow[] {
  const product = (id: number) => m.products.find((p) => p.id === id)
  const unit = (id: number) => product(id)?.uom ?? ''
  const rows: AttentionRow[] = (m.store_attention ?? [])
    .filter((a) => a.store_id === storeId)
    .map((a: Attention, i) => {
      const name = product(a.product_id)?.name ?? 'Material'
      const q = `${fmt(a.quantity)} ${unit(a.product_id)}`.trim()
      switch (a.kind) {
        case 'low':
          return { key: `low${i}`, title: `${name} · ${q} left`, detail: `Below minimum ${fmt(a.minimum ?? 0)} ${unit(a.product_id)}`, chip: 'Low', tone: 'amber' as const }
        case 'due':
          return { key: `due${i}`, title: `${name} · ${q}`, detail: `${a.reference}, expected ${a.date === today() ? 'today' : a.date}`, chip: 'Due today', tone: 'blue' as const }
        case 'check':
          return {
            key: `chk${i}`, title: `${name} · challan vs PO`, chip: 'Check', tone: 'red' as const,
            detail: a.condition && a.condition !== 'good'
              ? `Received ${q}, marked ${a.condition}`
              : `Received ${q}, ordered ${fmt(a.ordered ?? 0)} ${unit(a.product_id)}`,
          }
        default:
          return { key: `rdy${i}`, title: `Request ${a.reference} approved`, detail: `${name}, ${q}${a.source ? `, from ${a.source}` : ''}`, chip: 'Ready', tone: 'green' as const }
      }
    })
  for (const o of ops.filter((x) => x.status === 'needs_attention'))
    rows.unshift({ key: o.op_id, title: `${ACTION_LABEL[o.action] ?? o.action} not accepted`, detail: o.error?.message ?? 'Not accepted by the office', chip: 'Fix', tone: 'red', op: o })
  return rows
}

export const ACTION_LABEL: Record<string, string> = {
  'stock.receipt': 'Receipt', 'stock.issue': 'Issue', 'stock.transfer': 'Transfer', 'stock.count': 'Count', 'attachment.add': 'Photo',
}

/** Confirmed today (server) and still waiting on this phone (CONTRACT.md 2: shown separately). */
export function todayTotals(m: Masters, ops: Op[], storeId: number) {
  const server = m.store_today?.find((t) => t.store_id === storeId)
  const mine = (action: string) => ops.filter((o) => o.action === action && (o.payload as { store_id?: number }).store_id === storeId).length
  return { received: server?.received ?? 0, issued: server?.issued ?? 0, waitingIn: mine('stock.receipt'), waitingOut: mine('stock.issue') }
}

/** Sync retry delay: 30 s doubling to at most 15 min (bounded exponential backoff, CONTRACT.md 3). */
export const backoff = (failures: number) => Math.min(30_000 * 2 ** Math.max(0, failures), 15 * 60_000)

// ---- local drafts: "Save as draft" stays on the phone and never posts (M05-09) ----
export const draftFormKey = (userId: number, kind: string) => `sdraft:${userId}:${kind}`
export const getFormDraft = <T,>(userId: number, kind: string) => getPref<T>(draftFormKey(userId, kind))
export const putFormDraft = (userId: number, kind: string, value: unknown) => putPref(draftFormKey(userId, kind), value)
export const clearFormDraft = (userId: number, kind: string) => putPref(draftFormKey(userId, kind), undefined)

// ---- favourites: frequent items chips (mockup p3) ----
export async function bumpFrequent(userId: number, productId: number) {
  const counts = (await getPref<Record<number, number>>(`freq:${userId}`)) ?? {}
  counts[productId] = (counts[productId] ?? 0) + 1
  await putPref(`freq:${userId}`, counts)
}
export async function frequentProducts(m: Masters, userId: number, storeId: number, max = 4): Promise<number[]> {
  const counts = (await getPref<Record<number, number>>(`freq:${userId}`)) ?? {}
  const inStore = (m.stock ?? []).filter((s) => s.store_id === storeId).map((s) => s.product_id)
  const ids = [...new Set([...Object.keys(counts).map(Number).sort((a, b) => counts[b] - counts[a]), ...inStore])]
  return ids.filter((id) => m.products.some((p) => p.id === id)).slice(0, max)
}

/** Confirm a receipt: the op (and its challan photo op) are durable before the screen says "saved". */
export async function confirmReceipt(userId: number, p: Omit<ReceiptPayload, 'uuid'>, photo?: Blob): Promise<ReceiptPayload> {
  const payload = { uuid: uuid(), ...p }
  await enqueue(userId, 'stock.receipt', payload)
  if (photo) await queuePhoto(userId, 'stock.move', payload.uuid, photo, `challan-${p.challan || payload.uuid}.jpg`)
  return payload
}

/** File for a record created by an earlier op (sync.md §5): blob in IndexedDB, hash for the server to check. */
export async function queuePhoto(userId: number, resModel: string, resUuid: string, blob: Blob, name: string) {
  const id = uuid()
  await putPhoto(id, blob)
  await enqueue(userId, 'attachment.add', {
    uuid: id, res_model: resModel, res_uuid: resUuid, name, mimetype: blob.type || 'image/jpeg',
    sha256: await sha256(blob), blob: id,
  })
}

async function sha256(blob: Blob): Promise<string | null> {
  if (!crypto.subtle) return null // plain http on a LAN: server then skips the check (sync.md §5)
  const digest = await crypto.subtle.digest('SHA-256', await blob.arrayBuffer())
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('')
}

export const today = () => new Date().toLocaleDateString('en-CA')
export const fmt = (n: number) => (Math.round(n * 1000) / 1000).toLocaleString('en-US')
