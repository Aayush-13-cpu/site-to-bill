import { beforeEach, describe, expect, it } from 'vitest'
import { clear } from 'idb-keyval'
import fixture from '../../addons/cm_site_app/tests/fixtures/ops_push_v1.json'
import { OfflineError, Rpc } from './api'
import { enqueue, flushOutbox, opsFor, outboxStore } from './outbox'

function server(reply: (ops: any[]) => any) {
  const sent: any[][] = []
  const call: Rpc = async (route, params: any) => {
    expect(route).toBe('/cm/api/v1/ops/push')
    sent.push(params.ops)
    return reply(params.ops)
  }
  return { call, sent }
}

describe('outbox', () => {
  beforeEach(() => clear(outboxStore))

  it('is durable before success and keeps the order it was written in', async () => {
    const a = await enqueue(7, 'site_log.upsert', { n: 1 })
    const b = await enqueue(7, 'site_log.upsert', { n: 2 })
    await enqueue(8, 'site_log.upsert', { n: 3 }) // another login on the same phone
    expect((await opsFor(7)).map((o) => o.op_id)).toEqual([a.op_id, b.op_id])
    expect(a.status).toBe('pending')
  })

  it('round-trips the shared contract fixture', async () => {
    const [good, bad] = fixture.request.ops
    await enqueue(7, good.action, good.payload, good.op_id)
    await enqueue(7, bad.action, bad.payload, bad.op_id)
    const { call, sent } = server(() => fixture.response)
    await flushOutbox(7, call)
    expect(sent[0]).toEqual(fixture.request.ops) // exact wire shape
    const left = await opsFor(7)
    // Applied op is gone; the rejected one stays on the phone with the reason, never silently dropped.
    expect(left.map((o) => [o.op_id, o.status, o.error?.code])).toEqual([[bad.op_id, 'needs_attention', 'unknown_action']])
    // Needs-attention ops are not re-sent automatically.
    await flushOutbox(7, call)
    expect(sent).toHaveLength(1)
  })

  it('keeps everything when offline and sends exactly once when back', async () => {
    await enqueue(7, 'site_log.upsert', { n: 1 })
    await expect(flushOutbox(7, async () => { throw new OfflineError('offline') })).resolves.toBeUndefined()
    expect(await opsFor(7)).toHaveLength(1)
    const { call, sent } = server((ops) => ({ contract: '1.0.0', results: ops.map((o: any) => ({ op_id: o.op_id, status: 'duplicate' })) }))
    await flushOutbox(7, call)
    await flushOutbox(7, call)
    expect(sent).toHaveLength(1) // timeout after commit -> server says duplicate -> removed once
    expect(await opsFor(7)).toHaveLength(0)
  })

  it('keeps ops the server asks to retry or does not mention', async () => {
    const a = await enqueue(7, 'site_log.upsert', {})
    await enqueue(7, 'site_log.upsert', {})
    const { call } = server(() => ({ contract: '1.0.0', results: [{ op_id: a.op_id, status: 'retry' }] }))
    await flushOutbox(7, call)
    expect((await opsFor(7)).map((o) => o.status)).toEqual(['pending', 'pending'])
  })
})
