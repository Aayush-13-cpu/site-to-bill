import { describe, expect, it } from 'vitest'
import fixture from '../../addons/cm_site_app/tests/fixtures/masters_v1.json'
import { Masters, getMasters, putMasters } from './store'

// Same fixture as addons/cm_site_app/tests/test_masters.py and cm_store/tests/test_store.py (contract 1.4.0).
describe('masters contract', () => {
  it('caches a 1.4.0 payload offline with cost codes, recipes, stores and store data', async () => {
    const m: Masters = fixture.response as Masters
    await putMasters(m)
    const cached = (await getMasters())!
    expect(cached.contract).toBe('1.4.0')
    expect(cached.open_receipts![0].remaining).toBe(200)
    const item = cached.boq_items[0]
    expect(cached.cost_codes!.find((c) => c.id === item.cost_code_id)!.code).toBe('HB-RCC')
    expect(cached.recipes!.filter((r) => r.boq_item_id === item.id)).toHaveLength(1)
    expect(cached.stores![0].location_id).toBe(cached.user.site_ids![0])
  })

  it('still accepts a 1.0.0 payload without the new keys (backward compatible)', async () => {
    const { cost_codes, recipes, stores, ...old } = fixture.response
    void cost_codes; void recipes; void stores
    await putMasters({ ...old, contract: '1.0.0' } as Masters)
    expect((await getMasters())!.cost_codes).toBeUndefined()
  })
})
