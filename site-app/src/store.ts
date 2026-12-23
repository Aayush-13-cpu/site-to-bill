// Everything the user enters lives in IndexedDB first; the server is only a copy.
import type { DeskGroup } from './desk/Desk'
import { createStore, del, get, keys, set, update } from 'idb-keyval'

const db = createStore('site-app', 'kv')

export const SECTIONS = ['work', 'labour', 'material', 'equipment', 'delay'] as const
export type Section = (typeof SECTIONS)[number]
export type Line = { uuid: string } & Record<string, string | number | null>
export type Photo = { uuid: string; name: string; uploaded: boolean }

export type Draft = {
  key: string
  user_id: number // drafts belong to one login, so a shared phone never sends A's work as B
  uuid: string
  project_id: number
  date: string
  remarks: string
  weather?: string
  work: Line[]
  labour: Line[]
  material: Line[]
  equipment: Line[]
  delay: Line[]
  deleted: string[]
  photos: Photo[]
  submit: boolean
  rev: number // bumped on every user edit
  synced_rev: number // last rev the server confirmed
  status: 'idle' | 'syncing' | 'failed'
  message?: string
  need_login?: boolean
  server_id?: number
  server_state?: string
}

// Keys marked "1.1.0" are optional: a phone may still hold masters cached from a 1.0.0 server.
export type Masters = {
  contract?: string
  user: { id: number; name: string; can_submit: boolean; roles?: string[]; site_ids?: number[]; can_store?: boolean; desk_first?: boolean }
  projects: { id: number; name: string; report_due?: string | null }[]
  locations: { id: number; project_id: number; name: string; site_type?: 'site' | 'crusher' | false }[]
  boq_items: {
    id: number; project_id: number; code: string; name: string; unit: string; photo_required: boolean
    cost_code_id?: number | false; quantity?: number // 1.2.0
  }[]
  cost_codes?: { id: number; project_id: number; code: string; name: string }[] // 1.1.0
  recipes?: { id: number; boq_item_id: number; product_id: number; quantity: number; uom_id: number | false; wastage_pct: number }[] // 1.1.0
  stores?: { id: number; project_id: number; location_id: number; name: string }[] // 1.1.0, filled by cm_store
  products: { id: number; name: string; uom_id: number | false; uom: string }[]
  equipment: { id: number; name: string }[]
  trades: [string, string][]
  delay_causes: [string, string][]
  logs: { id: number; project_id: number; date: string; state: string }[]
  // Contract 1.2.0 (cm_planning). Optional: a phone may still hold older masters.
  plan?: { project_id: number; boq_item_id: number; date: string; quantity: number }[]
  done_today?: { project_id: number; boq_item_id: number; quantity: number }[]
  materials?: { project_id: number; product_id: number; on_hand: number; days_left: number | null; lead_days: number }[]
  crusher?: { product_id: number; quantity: number }[]
  workers?: { id: number; name: string; trade: string | null }[]
  uoms?: { id: number; name: string }[]
  overhead_codes?: number[]
  requisitions?: ServerRequest[]
  approvals?: Approval[]
  desk?: DeskGroup[] // 1.5.0: the work pages of this role (docs/api/sync.md §7)
  // 1.4.0, filled by cm_crusher for crusher managers only
  crushers?: CrusherInfo[]
  currency?: string
  // 1.2.0, filled by cm_store for users with the store role (docs/api/sync.md §1)
  stock?: { store_id: number; product_id: number; quantity: number }[]
  open_receipts?: OpenReceipt[]
  in_transit?: { id: number; uuid: string; from_store_id: number; to_store_id: number; product_id: number; quantity: number; date: string }[]
  plans?: { boq_item_id: number; product_id: number; allowance: number; issued: number }[]
  store_attention?: Attention[]
  store_today?: { store_id: number; received: number; issued: number }[]
}
export type CrusherInfo = {
  id: number; name: string; unit: string; stock: { id: number; grade: string; qty: number }[]
  total: number; made_today: number; made_week: number; sent_today: number; trips_today: number
  drafts: number; to_collect: number; to_collect_count: number; permit_days: number | null
}
export type OpenReceipt = {
  id: number; store_id: number; reference: string; vendor: string; product_id: number; uom_id: number
  ordered: number; received: number; remaining: number; due_date: string
}
export type Attention = {
  kind: 'low' | 'due' | 'check' | 'ready'; store_id: number; product_id: number; quantity: number
  reference?: string; minimum?: number; date?: string; ordered?: number; condition?: string; source?: string
}

export type ServerRequest = {
  id: number; uuid: string | null; name: string; project_id: number; boq_item_id: number; needed_by: string
  priority: string; state: string; reason: string | null
  lines: { product_id: number; quantity: number; unit: string; route: string | null }[]
}
export type Approval = {
  kind: 'requisition' | 'purchase_order' | 'bill'; id: number; title: string; project: string; note?: string
  amount?: number | null; budget_left?: number | null; needed_by?: string; urgent?: boolean; quotes?: number; blocked?: boolean
  lines: { name: string; qty: number; unit: string; route?: string | null; price?: number; last_price?: number | null; price_jump?: boolean }[]
}
export type RequestDraft = {
  uuid: string; user_id: number; project_id: number; boq_item_id: number | null; kind: 'purchase' | 'issue'
  needed_by: string; priority: 'normal' | 'urgent'; note: string
  lines: { uuid: string; product_id: number | null; quantity: number | null; uom_id?: number }[]
}

/** RFC 4122 v4 id. crypto.randomUUID only exists on https, so build it from getRandomValues. */
export function uuid(): string {
  const b = crypto.getRandomValues(new Uint8Array(16))
  b[6] = (b[6] & 0x0f) | 0x40
  b[8] = (b[8] & 0x3f) | 0x80
  const h = [...b].map((x) => x.toString(16).padStart(2, '0')).join('')
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`
}

export const draftKey = (userId: number, projectId: number, date: string) => `draft:${userId}:${projectId}:${date}`

export const newDraft = (userId: number, projectId: number, date: string): Draft => ({
  key: draftKey(userId, projectId, date), user_id: userId, uuid: uuid(), project_id: projectId, date, remarks: '',
  work: [], labour: [], material: [], equipment: [], delay: [], deleted: [], photos: [],
  submit: false, rev: 0, synced_rev: 0, status: 'idle',
})

export const isDirty = (d: Draft) => d.rev !== d.synced_rev || d.photos.some((p) => !p.uploaded)

// A line is only sent once its required fields are filled; until then it waits on the phone.
const REQUIRED: Record<Section, string[]> = {
  work: ['boq_item_id', 'location_id', 'quantity'],
  labour: ['trade', 'headcount'],
  material: ['product_id', 'quantity'],
  equipment: ['equipment_id'],
  delay: ['cause', 'hours'],
}
export const isComplete = (section: Section, line: Line) =>
  REQUIRED[section].every((f) => {
    const v = line[f]
    return v !== null && v !== undefined && v !== '' && !(typeof v === 'number' && !(v > 0))
  })
export const incompleteCount = (d: Draft) =>
  SECTIONS.reduce((n, s) => n + d[s].filter((line) => !isComplete(s, line)).length, 0)

export const getDraft = (key: string) => get<Draft>(key, db)
export const draftKeys = async (userId: number) =>
  (await keys(db)).map(String).filter((k) => k.startsWith(`draft:${userId}:`))

/** Atomic read-modify-write, so the sync and the screen never overwrite each other's changes. */
export async function updateDraft(key: string, fn: (d: Draft) => Draft): Promise<Draft> {
  let result!: Draft
  await update<Draft>(key, (stored) => (result = fn(structuredClone(stored!))), db)
  return result
}
export const putDraft = (d: Draft) => set(d.key, d, db)

/** Apply a user edit atomically; creates the day's draft from `fallback` on the first edit. */
export async function editDraft(fallback: Draft, fn: (d: Draft) => void): Promise<void> {
  await update<Draft>(fallback.key, (stored) => {
    const d = structuredClone(stored ?? fallback)
    fn(d)
    d.rev += 1
    return d
  }, db)
}

export const getMasters = () => get<Masters>('masters', db)
export const putMasters = (m: Masters) => set('masters', m, db)
export const getPhoto = (id: string) => get<Blob>(`photo:${id}`, db)
export const putPhoto = (id: string, blob: Blob) => set(`photo:${id}`, blob, db)
export const delPhoto = (id: string) => del(`photo:${id}`, db)
export const getPref = <T,>(name: string) => get<T>(`pref:${name}`, db)
export const putPref = (name: string, value: unknown) => set(`pref:${name}`, value, db)

// Material requests being written. Once sent they live in the outbox, then on the server.
const requestKey = (r: Pick<RequestDraft, 'user_id' | 'uuid'>) => `request:${r.user_id}:${r.uuid}`
export const putRequest = (r: RequestDraft) => set(requestKey(r), r, db)
export const removeRequest = (r: RequestDraft) => del(requestKey(r), db)
export const requestDrafts = async (userId: number) => {
  const mine = (await keys(db)).map(String).filter((k) => k.startsWith(`request:${userId}:`))
  return (await Promise.all(mine.map((k) => get<RequestDraft>(k, db)))).filter((r): r is RequestDraft => !!r)
}
