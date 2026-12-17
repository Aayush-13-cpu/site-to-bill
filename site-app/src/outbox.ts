// Durable outbox for phone operations. Contract: docs/api/sync.md §4 (POST /cm/api/v1/ops/push).
// An op is written to IndexedDB before the screen may say "saved"; it leaves only when the server confirms it.
import { createStore, del, set, values } from 'idb-keyval'
import { OfflineError, Rpc, rpc } from './api'
import { delPhoto, getPhoto, uuid } from './store'

export const outboxStore = createStore('site-app-outbox', 'ops')

export type OpError = { code: string; message: string }
export type Op = {
  op_id: string // idempotency key: the server applies each op_id once
  user_id: number // ops belong to one login; a shared phone never sends A's work as B
  seq: number // send order (dependencies go first)
  action: string
  payload: unknown
  status: 'pending' | 'needs_attention'
  error?: OpError
  result?: unknown
}

let last = 0
const nextSeq = () => (last = Math.max(Date.now(), last + 1))

/** Save an op durably. Throws if storage fails (quota, private mode): the caller must not show success. */
export async function enqueue(userId: number, action: string, payload: unknown, opId = uuid()): Promise<Op> {
  const op: Op = { op_id: opId, user_id: userId, seq: nextSeq(), action, payload, status: 'pending' }
  await set(op.op_id, op, outboxStore)
  return op
}

export const opsFor = async (userId: number) =>
  (await values<Op>(outboxStore)).filter((o) => o.user_id === userId).sort((a, b) => a.seq - b.seq)

/** Push this user's pending ops in order. Offline or retry: they stay queued. Never drops a rejected op. */
export async function flushOutbox(userId: number, call: Rpc = rpc): Promise<void> {
  let pending = (await opsFor(userId)).filter((o) => o.status === 'pending').slice(0, 100)
  // Files ride in the queue as an IndexedDB key; send at most one per request (weak signal, big body).
  const file = pending.findIndex((o) => o.action === 'attachment.add')
  if (file >= 0) pending = pending.slice(0, file + 1)
  if (!pending.length) return
  const wire = []
  for (const { op_id, action, payload } of pending) {
    const p = payload as Record<string, unknown>
    if (action === 'attachment.add' && typeof p.blob === 'string') {
      const blob = await getPhoto(p.blob)
      const { blob: _key, ...rest } = p
      void _key
      // A missing file is sent without data: the server rejects it and the op shows as needing attention.
      wire.push({ op_id, action, payload: { ...rest, data: blob ? await toBase64(blob) : '' } })
    } else wire.push({ op_id, action, payload })
  }
  let res: { results: { op_id: string; status: string; result?: unknown; error?: OpError }[] }
  try {
    res = await call('/cm/api/v1/ops/push', { ops: wire })
  } catch (e) {
    if (e instanceof OfflineError) return
    throw e
  }
  const byId = new Map(pending.map((o) => [o.op_id, o]))
  for (const r of res.results) {
    const op = byId.get(r.op_id)
    if (!op) continue
    if (r.status === 'applied' || r.status === 'duplicate') {
      await outboxRemove(op.op_id)
      const key = (op.payload as { blob?: unknown })?.blob
      if (op.action === 'attachment.add' && typeof key === 'string') await delPhoto(key) // server has it now
    }
    else if (r.status === 'conflict' || r.status === 'rejected')
      await set(op.op_id, { ...op, status: 'needs_attention', error: r.error, result: r.result }, outboxStore)
    // 'retry' or anything unknown: leave pending
  }
}

export async function toBase64(blob: Blob): Promise<string> {
  const bytes = new Uint8Array(await blob.arrayBuffer())
  let binary = ''
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
  return btoa(binary)
}

/** User chose "send again" on a needs-attention op (e.g. after the office fixed the cause). */
export const outboxRetry = (op: Op) => set(op.op_id, { ...op, status: 'pending', error: undefined }, outboxStore)

/** Removal is explicit and only after server confirmation (or the user discarding a needs-attention op). */
export const outboxRemove = (opId: string) => del(opId, outboxStore)

/** Ask the browser not to evict our data under storage pressure. Best effort; never blocks entry. */
export const requestPersistentStorage = () => navigator.storage?.persist?.().catch(() => false)
