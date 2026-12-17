// Durable outbox for phone operations. Contract: docs/api/sync.md §4 (POST /cm/api/v1/ops/push).
// An op is written to IndexedDB before the screen may say "saved"; it leaves only when the server confirms it.
import { createStore, del, set, values } from 'idb-keyval'
import { OfflineError, Rpc, rpc } from './api'
import { uuid } from './store'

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
  const pending = (await opsFor(userId)).filter((o) => o.status === 'pending').slice(0, 100)
  if (!pending.length) return
  let res: { results: { op_id: string; status: string; result?: unknown; error?: OpError }[] }
  try {
    res = await call('/cm/api/v1/ops/push', { ops: pending.map(({ op_id, action, payload }) => ({ op_id, action, payload })) })
  } catch (e) {
    if (e instanceof OfflineError) return
    throw e
  }
  const byId = new Map(pending.map((o) => [o.op_id, o]))
  for (const r of res.results) {
    const op = byId.get(r.op_id)
    if (!op) continue
    if (r.status === 'applied' || r.status === 'duplicate') await outboxRemove(op.op_id)
    else if (r.status === 'conflict' || r.status === 'rejected')
      await set(op.op_id, { ...op, status: 'needs_attention', error: r.error, result: r.result }, outboxStore)
    // 'retry' or anything unknown: leave pending
  }
}

/** Removal is explicit and only after server confirmation (or the user discarding a needs-attention op). */
export const outboxRemove = (opId: string) => del(opId, outboxStore)

/** Ask the browser not to evict our data under storage pressure. Best effort; never blocks entry. */
export const requestPersistentStorage = () => navigator.storage?.persist?.().catch(() => false)
