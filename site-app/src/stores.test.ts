import { beforeEach, describe, expect, it } from 'vitest'
import { clear } from 'idb-keyval'
import mastersFx from '../../addons/cm_site_app/tests/fixtures/masters_v1.json'
import poFx from '../../addons/cm_store/tests/fixtures/po_open_v1.json'
import receiptFx from '../../addons/cm_store/tests/fixtures/ops_stock_receipt_v1.json'
import issueFx from '../../addons/cm_store/tests/fixtures/ops_stock_issue_v1.json'
import transferFx from '../../addons/cm_store/tests/fixtures/ops_stock_transfer_v1.json'
import countFx from '../../addons/cm_store/tests/fixtures/ops_stock_count_v1.json'
import attachFx from '../../addons/cm_store/tests/fixtures/ops_attachment_add_v1.json'
import { Rpc } from './api'
import { enqueue, flushOutbox, opsFor, outboxStore } from './outbox'
import { Masters, getPhoto } from './store'
import {
  attentionRows, backoff, clearFormDraft, confirmReceipt, getFormDraft, pendingDelta, pendingReceived, planFor,
  putFormDraft, todayTotals,
} from './stores'

const m = mastersFx.response as unknown as Masters
const PNG = Uint8Array.from(atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=='), (c) => c.charCodeAt(0))

function server(reply: (ops: any[]) => any) {
  const sent: any[][] = []
  const call: Rpc = async (_route, params: any) => {
    sent.push(params.ops)
    return reply(params.ops)
  }
  return { call, sent }
}
const applyAll = (ops: any[]) => ({ contract: '1.2.0', results: ops.map((o) => ({ op_id: o.op_id, status: 'applied', result: { id: 1 } })) })

describe('store contract fixtures (shared with addons/cm_store/tests/test_store.py)', () => {
  beforeEach(() => clear(outboxStore))

  for (const [name, fx] of Object.entries({ receiptFx, issueFx, transferFx, countFx })) {
    it(`sends ${name} in the exact wire shape and removes applied ops`, async () => {
      for (const op of fx.request.ops) await enqueue(7, op.action, op.payload, op.op_id)
      const { call, sent } = server(() => fx.response)
      await flushOutbox(7, call)
      expect(sent[0]).toEqual(fx.request.ops)
      expect(await opsFor(7)).toHaveLength(0)
    })
  }

  it('sends a queued challan photo as attachment.add with data filled from IndexedDB, one file per request', async () => {
    const receipt = await confirmReceipt(7, { store_id: 4, receipt_line_id: 51, quantity: 200, vehicle: 'Lu 3 Kha 4821',
      challan: 'CH-77310', condition: 'good', note: '' }, new Blob([PNG], { type: 'image/png' }))
    await enqueue(7, 'stock.issue', { n: 1 })
    const queued = await opsFor(7)
    expect(queued.map((o) => o.action)).toEqual(['stock.receipt', 'attachment.add', 'stock.issue'])
    const key = (queued[1].payload as any).blob
    expect(await getPhoto(key)).toBeTruthy()
    const { call, sent } = server(applyAll)
    await flushOutbox(7, call)
    expect(sent[0].map((o) => o.action)).toEqual(['stock.receipt', 'attachment.add']) // file ends the batch
    const wire = sent[0][1].payload
    expect(Object.keys(wire).sort()).toEqual(Object.keys(attachFx.request.ops[0].payload).sort())
    expect(wire.res_uuid).toBe(receipt.uuid)
    expect(wire.sha256).toMatch(/^[0-9a-f]{64}$/)
    expect(atob(wire.data).length).toBe(PNG.length)
    expect(await getPhoto(key)).toBeUndefined() // freed after the server acknowledged it
    await flushOutbox(7, call)
    expect(sent[1].map((o) => o.action)).toEqual(['stock.issue'])
  })
})

describe('store logic', () => {
  beforeEach(() => clear(outboxStore))

  it('shows within plan / exceeded from configured recipes, and no plan without one (M05-03)', async () => {
    const ops = [await enqueue(7, 'stock.issue', { uuid: 'x', store_id: 4, product_id: 3, boq_item_id: 9, quantity: 20, recipient: '', note: '' })]
    // fixture plan: allowance 780, issued 130 on the server, 20 waiting on this phone
    expect(planFor(m, ops, 9, 3, 600)).toEqual({ status: 'within', allowance: 780, issued_before: 150, issued_after: 750 })
    expect(planFor(m, ops, 9, 3, 700).status).toBe('exceeded')
    expect(planFor(m, ops, 9, 999, 1)).toEqual({ status: 'no_plan' })
  })

  it('projects pending stock separately from server stock', async () => {
    const line = poFx.open_receipts[0]
    const mm = { ...m, open_receipts: [{ ...line, id: 51 }] } as Masters
    const ops = [
      await enqueue(7, 'stock.receipt', { uuid: 'r', store_id: 4, receipt_line_id: 51, quantity: 200 }),
      await enqueue(7, 'stock.issue', { uuid: 'i', store_id: 4, product_id: 3, boq_item_id: 9, quantity: 30 }),
      await enqueue(7, 'stock.transfer', { uuid: 't', step: 'receive', dispatch_uuid: m.in_transit![0].uuid, quantity: 40 }),
    ]
    expect(pendingDelta(mm, ops, 4, 3)).toBe(200 - 30 + 40)
    expect(pendingReceived(ops, 51)).toBe(200)
    expect(todayTotals(mm, ops, 4)).toEqual({ received: 3, issued: 5, waitingIn: 1, waitingOut: 1 })
  })

  it('lists needs-attention items: server alerts and ops the server did not accept', async () => {
    const op = await enqueue(7, 'stock.issue', {})
    const rows = attentionRows(m, [{ ...op, status: 'needs_attention', error: { code: 'validation', message: 'Only 3 kg' } }], 4)
    expect(rows.map((r) => r.chip)).toEqual(['Fix', 'Low', 'Due today', 'Check', 'Ready'])
    expect(rows[0].detail).toBe('Only 3 kg')
    expect(rows[3].detail).toBe('Received 4.2 Bag (50 kg), ordered 4 Bag (50 kg)')
    expect(attentionRows(m, [], 999)).toEqual([])
  })

  it('keeps a saved draft on the phone without queuing anything (drafts never post)', async () => {
    await putFormDraft(7, 'receive', { receipt_line_id: 51, quantity: 200 })
    expect(await getFormDraft(7, 'receive')).toEqual({ receipt_line_id: 51, quantity: 200 })
    expect(await opsFor(7)).toHaveLength(0)
    await clearFormDraft(7, 'receive')
    expect(await getFormDraft(7, 'receive')).toBeUndefined()
  })

  it('backs off exponentially and stays bounded', () => {
    expect([0, 1, 2, 3].map(backoff)).toEqual([30_000, 60_000, 120_000, 240_000])
    expect(backoff(50)).toBe(15 * 60_000)
  })
})
