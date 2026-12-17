import { describe, expect, it } from 'vitest'
import fixture from '../../../addons/cm_planning/tests/fixtures/masters_b_v1.json'
import { Masters, newDraft } from '../store'
import { dueText, issueRequests, onSite, progressToday, requestReady, routeOf, shortDate, suggestions } from './logic'

// Same fixture as addons/cm_planning/tests/test_report_and_sync.py. Figures are the PRD mockups.
const m = fixture as unknown as Masters
const DAY = '2026-12-16'
const draft = () => {
  const d = newDraft(7, 2, DAY)
  d.work = [{ uuid: 'a', boq_item_id: 21, location_id: 5, quantity: 18 }, { uuid: 'b', boq_item_id: 22, location_id: 5, quantity: 2.1 }]
  return d
}

describe('engineer home and report (mockups M4, M5)', () => {
  it('shows planned and done for every planned item', () => {
    expect(progressToday(m, 2, DAY, draft()).map((r) => [r.item.id, r.done, r.planned])).toEqual([[21, 18, 24], [22, 2.1, 2.5], [23, 0, 60]])
  })
  it('keeps unplanned work visible, and uses server figures when this phone has no report', () => {
    const d = draft()
    d.date = '2026-12-19' // outside the cached plan
    expect(progressToday(m, 2, d.date, d).map((r) => r.planned)).toEqual([0, 0])
    expect(progressToday({ ...m, done_today: [{ project_id: 2, boq_item_id: 21, quantity: 5 }] }, 2, DAY)[0].done).toBe(5)
  })
  it('suggests material from configured recipes only: cement 135 bags, steel 2,100 kg', () => {
    expect(suggestions(m, draft().work).map((s) => [s.name, s.quantity, s.unit])).toEqual([['Cement OPC 53', 135, 'bags'], ['Rebar 16 mm, Fe500', 2100, 'kg']])
    expect(suggestions({ ...m, recipes: [] }, draft().work)).toEqual([])
    expect(suggestions({ ...m, recipes: undefined }, draft().work)).toEqual([])
  })
  it('makes one issue request per work item', () => {
    const made = issueRequests(m, draft())
    expect(made.map((r) => [r.boq_item_id, r.kind, r.lines[0].quantity, r.needed_by])).toEqual([[21, 'issue', 135, '2026-12-17'], [22, 'issue', 2100, '2026-12-17']])
  })
  it('formats dates and the due time', () => {
    expect([shortDate(DAY), dueText('18:00'), dueText(null)]).toEqual(['Wed 16 Dec', 'Report due 6:00 pm', ''])
  })
})

describe('request material (mockup M6)', () => {
  it('routes each line on its own: cement needs a PO, aggregate comes from the crusher', () => {
    expect([routeOf(m, 31, 300).text, routeOf(m, 33, 12).text, routeOf(m, 33, 900).text]).toEqual(['Needs PO', 'From crusher', 'Crusher + PO'])
    expect(onSite(m, 2, 31)).toMatchObject({ on_hand: 120, days_left: 1.5 })
  })
  it('is only ready with a work item, a date and complete lines', () => {
    const r = { ...issueRequests(m, draft())[0] }
    expect(requestReady(r)).toBe(true)
    expect(requestReady({ ...r, boq_item_id: null })).toBe(false)
    expect(requestReady({ ...r, lines: [{ uuid: 'x', product_id: 31, quantity: 0 }] })).toBe(false)
  })
})
