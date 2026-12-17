// Sending requests and decisions through the durable outbox (docs/api/sync.md §4).
import { Op, enqueue, opsFor, outboxRemove } from './outbox'
import { Approval, RequestDraft, putRequest, removeRequest } from './store'

/** Queue a request. It is in the outbox before the draft is removed, so a crash in between cannot lose it. */
export async function sendRequest(r: RequestDraft): Promise<void> {
  const { user_id, ...payload } = r
  await enqueue(user_id, 'requisition.upsert', { ...payload, submit: true })
  await removeRequest(r)
}

/** Back to a draft: the server refused it and the user wants to correct it. */
export async function reopenRequest(op: Op): Promise<RequestDraft> {
  const { submit, ...payload } = op.payload as RequestDraft & { submit: boolean }
  void submit
  const draft = { ...payload, user_id: op.user_id }
  await putRequest(draft)
  await outboxRemove(op.op_id)
  return draft
}

export const decide = (userId: number, a: Approval, approve: boolean, reason = '') =>
  enqueue(userId, 'approval.decide', { kind: a.kind, id: a.id, approve, reason })

/** Approvals still waiting, without the ones this phone has already decided. */
export function openApprovals(approvals: Approval[] | undefined, ops: Op[]): Approval[] {
  const decided = new Set(ops.filter((o) => o.action === 'approval.decide' && o.status === 'pending')
    .map((o) => `${(o.payload as Approval).kind}:${(o.payload as Approval).id}`))
  return (approvals ?? []).filter((a) => !decided.has(`${a.kind}:${a.id}`))
}

export { opsFor }
