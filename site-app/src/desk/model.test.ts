import { describe, expect, it } from 'vitest'
import { Line, LineRow, Form, applyLines, lineEdits, stillNeeded } from './model'

const row = (id: number | false, text = ''): LineRow => ({ id, cells: [{ name: 'q', label: 'Q', type: 'float', value: 0, text, readonly: false, required: false, help: '' }], buttons: [] })
const table = (rows: LineRow[]) => ({ name: 'l', rows, blank: row(false) }) as unknown as Line

describe('lines in a work page', () => {
  it('sends only what changed, new rows in order, and removed ids', () => {
    let rows = applyLines(table([row(1), row(2), row(3)]))
    rows = rows.map((r) => (r.id === 2 ? { ...r, values: { q: 5 } } : r)).filter((r) => r.id !== 3)
    rows.push({ ...row(false), key: 'new0', values: { q: 7 } })
    expect(lineEdits(rows, [3])).toEqual({ rows: [{ id: 2, values: { q: 5 } }, { id: false, values: { q: 7 } }], removed: [3] })
  })
  it('puts the server totals on the matching new row and keeps what was typed', () => {
    const shown = applyLines(table([row(1), row(false, 'first'), row(false, 'second')]), { rows: [{ id: false, values: { q: 1 } }, { id: false, values: { q: 2 } }], removed: [] })
    expect(shown.map((r) => [r.key, r.cells[0].text, r.values])).toEqual([['1', '', {}], ['new0', 'first', { q: 1 }], ['new1', 'second', { q: 2 }]])
  })
  it('hides a removed row at once', () => {
    expect(applyLines(table([row(1), row(2)]), { rows: [], removed: [1] }).map((r) => r.id)).toEqual([2])
  })
  it('names the boxes that are still empty, also in a new line', () => {
    const cell = (name: string, more = {}) => ({ name, label: name, type: 'char', value: false, text: '', readonly: false, required: true, help: '', ...more })
    const line = { id: false as const, buttons: [], cells: [cell('unit'), cell('hidden', { hidden: true })] }
    const form = { sections: [{ title: '', fields: [cell('name'), { ...cell('l', { type: 'lines', required: false }), rows: [], blank: line }] }] } as unknown as Form
    expect(stillNeeded(form, {})).toEqual(['name'])
    expect(stillNeeded(form, { name: 'E1', l: { rows: [{ id: false, values: {} }], removed: [] } })).toEqual(['unit'])
    expect(stillNeeded(form, { name: 'E1', l: { rows: [{ id: false, values: { unit: 'cum' } }], removed: [] } })).toEqual([])
  })
})
