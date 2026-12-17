import { clear } from 'idb-keyval'
import { beforeEach, describe, expect, it } from 'vitest'
import { OfflineError } from './api'
import { flushOutbox, opsFor, outboxStore } from './outbox'
import { decide, openApprovals, reopenRequest, sendRequest } from './requests'
import { Approval, RequestDraft, putRequest, requestDrafts } from './store'

const request = (): RequestDraft => ({
  uuid: 'req-1', user_id: 7, project_id: 2, boq_item_id: 21, kind: 'purchase', needed_by: '2026-12-18', priority: 'normal', note: '',
  lines: [{ uuid: 'l1', product_id: 31, quantity: 300 }, { uuid: 'l2', product_id: 33, quantity: 12 }],
})
const approval = { kind: 'requisition', id: 5, title: 'R-001', project: 'B-7', lines: [] } as Approval

describe('requests and approvals through the outbox', () => {
  beforeEach(() => clear(outboxStore))

  it('a draft survives, and sending offline queues it once', async () => {
    await putRequest(request())
    expect(await requestDrafts(7)).toHaveLength(1)
    expect(await requestDrafts(8)).toHaveLength(0) // another login on the same phone
    await sendRequest(request())
    expect(await requestDrafts(7)).toHaveLength(0)
    await flushOutbox(7, async () => { throw new OfflineError('offline') })
    const [op] = await opsFor(7)
    expect(op).toMatchObject({ action: 'requisition.upsert', status: 'pending', payload: { uuid: 'req-1', submit: true } })
  })

  it('a refused request keeps its content and can be corrected', async () => {
    await sendRequest(request())
    await flushOutbox(7, async (_route, params: any) => ({ results: params.ops.map((o: any) => ({ op_id: o.op_id, status: 'rejected', error: { code: 'validation', message: 'Wrong unit' } })) }))
    const [op] = await opsFor(7)
    expect(op).toMatchObject({ status: 'needs_attention', error: { message: 'Wrong unit' } })
    expect((await reopenRequest(op)).lines).toHaveLength(2)
    expect(await opsFor(7)).toHaveLength(0)
    expect(await requestDrafts(7)).toHaveLength(1)
  })

  it('an offline decision is only an intent: hidden here, decided by the server', async () => {
    await decide(7, approval, true)
    expect(openApprovals([approval], await opsFor(7))).toEqual([])
    await flushOutbox(7, async (_route, params: any) => ({ results: [{ op_id: params.ops[0].op_id, status: 'conflict', error: { code: 'locked', message: 'Already decided' } }] }))
    expect(openApprovals([approval], await opsFor(7))).toEqual([approval]) // shown again, with the reason in "needs attention"
  })
})
