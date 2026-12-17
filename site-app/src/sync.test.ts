import { beforeEach, describe, expect, it } from 'vitest'
import { OfflineError, Rpc, RpcError } from './api'
import { editDraft, getDraft, newDraft, putDraft, putPhoto, updateDraft } from './store'
import { syncDraft } from './sync'

const KEY = 'draft:7:2:2026-11-17'

async function seed() {
  const d = newDraft(7, 2, '2026-11-17')
  d.work = [{ uuid: 'w1', boq_item_id: 9, location_id: 5, quantity: 18 }]
  d.deleted = ['gone-1']
  d.photos = [{ uuid: 'p1', name: 'pour.jpg', uploaded: false }]
  d.rev = 3
  await putDraft(d)
  await putPhoto('p1', new Blob([new Uint8Array([1, 2, 3])], { type: 'image/jpeg' }))
}

function fakeServer(reply: (route: string, params: any) => any) {
  const calls: { route: string; params: any }[] = []
  const call: Rpc = async (route, params) => {
    calls.push({ route, params })
    return reply(route, params)
  }
  return { call, calls }
}

describe('syncDraft', () => {
  beforeEach(async () => {
    await seed()
  })

  it('pushes the log, then its photos, and marks everything synced', async () => {
    const { call, calls } = fakeServer((route) => (route.endsWith('logs/push') ? { id: 12, state: 'draft' } : { id: 44 }))
    const d = (await syncDraft(KEY, call))!
    expect(calls.map((c) => c.route)).toEqual(['/cm/api/v1/logs/push', '/cm/api/v1/photos/push'])
    expect(calls[0].params.log.work[0].quantity).toBe(18)
    expect(calls[1].params).toMatchObject({ log_id: 12, uuid: 'p1', data: 'AQID' })
    expect(d).toMatchObject({ server_id: 12, server_state: 'draft', synced_rev: 3, status: 'idle', deleted: [] })
    expect(d.photos[0].uploaded).toBe(true)
    // Nothing left to send: a second sync makes no calls.
    await syncDraft(KEY, call)
    expect(calls).toHaveLength(2)
  })

  it('submitting with photos still on the phone: photos first, then the submit that locks the log', async () => {
    await updateDraft(KEY, (d) => ({ ...d, submit: true, weather: 'rain' }))
    const seen: string[] = []
    const { call } = fakeServer((route, params) => {
      seen.push(route.endsWith('logs/push') ? `log submit=${params.log.submit} ${params.log.weather}` : 'photo')
      return route.endsWith('logs/push') ? { id: 12, state: params.log.submit ? 'submitted' : 'draft' } : { id: 44 }
    })
    const d = (await syncDraft(KEY, call))!
    expect(seen).toEqual(['log submit=false rain', 'photo', 'log submit=true rain'])
    expect(d).toMatchObject({ server_state: 'submitted', status: 'idle' })
    expect(d.photos[0].uploaded).toBe(true)
  })

  it('does not send half-filled lines', async () => {
    await updateDraft(KEY, (d) => ({ ...d, work: [...d.work, { uuid: 'w2', boq_item_id: 9, location_id: null, quantity: 5 }] }))
    const { call, calls } = fakeServer((route) => (route.endsWith('logs/push') ? { id: 12, state: 'draft' } : { id: 44 }))
    await syncDraft(KEY, call)
    expect(calls[0].params.log.work.map((l: { uuid: string }) => l.uuid)).toEqual(['w1'])
    expect((await getDraft(KEY))!.work).toHaveLength(2) // still on the phone
  })

  it('offline: keeps every entry on the phone, still unsent', async () => {
    const { call } = fakeServer(() => {
      throw new OfflineError('offline')
    })
    const d = (await syncDraft(KEY, call))!
    expect(d.status).toBe('idle')
    expect(d.synced_rev).toBe(0)
    expect(d.work).toHaveLength(1)
    expect(d.photos[0].uploaded).toBe(false)
  })

  it('server refuses (already submitted): shows why and keeps the data', async () => {
    const { call } = fakeServer(() => ({ id: 12, state: 'submitted', error: 'Already submitted' }))
    const d = (await syncDraft(KEY, call))!
    expect(d).toMatchObject({ status: 'failed', message: 'Already submitted', synced_rev: 0 })
    expect(d.work).toHaveLength(1)
  })

  it('a photo upload the server did not confirm stays unsent', async () => {
    const { call } = fakeServer((route) => (route.endsWith('logs/push') ? { id: 12, state: 'draft' } : {}))
    const d = (await syncDraft(KEY, call))!
    expect(d.photos[0].uploaded).toBe(false)
  })

  it('session expired: asks to log in', async () => {
    const { call } = fakeServer(() => {
      throw new RpcError('Session expired', true)
    })
    expect(await syncDraft(KEY, call)).toMatchObject({ status: 'failed', need_login: true })
  })

  it('two quick edits on a new day are both kept', async () => {
    const fresh = newDraft(7, 3, '2026-11-18')
    await Promise.all([
      editDraft(fresh, (d) => void (d.remarks = 'first')),
      editDraft(fresh, (d) => void d.labour.push({ uuid: 'l1', trade: 'mason', headcount: 2 })),
    ])
    const d = (await getDraft(fresh.key))!
    expect(d.remarks).toBe('first')
    expect(d.labour).toHaveLength(1)
    expect(d.rev).toBe(2)
  })

  it('edits made while sending stay unsent', async () => {
    const { call } = fakeServer(async (route) => {
      if (route.endsWith('logs/push')) {
        await updateDraft(KEY, (d) => ({ ...d, rev: d.rev + 1, remarks: 'typed during sync' }))
        return { id: 12, state: 'draft' }
      }
      return { id: 44 }
    })
    await syncDraft(KEY, call)
    const d = (await getDraft(KEY))!
    expect(d.remarks).toBe('typed during sync')
    expect(d.rev).not.toBe(d.synced_rev)
  })
})
