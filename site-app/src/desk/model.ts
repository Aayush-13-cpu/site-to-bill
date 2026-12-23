// Data of the work pages, as cm.desk sends it (docs/api/sync.md §7).
export type Ref = { model: string; id: number | false; kind: 'list' | 'form'; title?: string; view?: number | string | false; list?: number | false; domain?: unknown[]; context?: object; dialog?: boolean }
export type Page = { title: string; ref?: Ref; report?: boolean; term?: string }
export type Row = { id: number; title: string; state: string; cells: { name: string; label: string; text: string }[] }
export type Cell = {
  name: string; label: string; type: string; value: any; text: string; readonly: boolean; required: boolean; help: string
  options?: [string, string][]; filename?: string; hidden?: boolean
}
export type LineRow = { id: number | false; cells: Cell[]; buttons: { name: string; label: string }[] }
export type Line = Cell & { model: string; blank: LineRow; rows: LineRow[]; add: boolean; remove: boolean }
export type Form = {
  title: string; id: number | false; wizard: boolean; editable: boolean; deletable: boolean; state: string | null
  sections: { title: string; fields: Cell[] }[]; buttons: { name: string; label: string; primary: boolean; confirm: string }[]; prints: { label: string; url: string }[]
}
export type Edits = Record<string, any>
export type EditedRow = LineRow & { key: string; values: Edits }

/** The rows on screen: what the server knows, with the unsaved entries on top. New rows come after the saved ones, in order. */
export function applyLines(table: Line, edit?: { rows: { id: number | false; values: Edits }[]; removed: number[] }): EditedRow[] {
  const saved = table.rows.filter((r) => r.id !== false && !edit?.removed.includes(r.id as number))
  const computed = table.rows.filter((r) => r.id === false) // unsaved rows, as the server worked them out
  const added = edit ? edit.rows.filter((r) => r.id === false) : computed.map(() => ({ id: false as const, values: {} }))
  return [
    ...saved.map((r) => ({ ...r, key: String(r.id), values: edit?.rows.find((e) => e.id === r.id)?.values ?? {} })),
    ...added.map((e, i) => ({ ...(computed[i] ?? table.blank), id: false as const, buttons: [], key: `new${i}`, values: e.values })),
  ]
}

/** What to send: every new row, and saved rows only when something in them changed. */
export const lineEdits = (rows: EditedRow[], removed: number[]) => ({
  rows: rows.filter((r) => r.id === false || Object.keys(r.values).length).map((r) => ({ id: r.id, values: r.values })), removed,
})

export const readFile = (file: File) => new Promise<string>((resolve, reject) => {
  const reader = new FileReader()
  reader.onload = () => resolve(String(reader.result).split(',')[1] ?? '')
  reader.onerror = () => reject(new Error('The file could not be read.'))
  reader.readAsDataURL(file)
})

const isEmpty = (v: unknown) => v === false || v === null || v === undefined || v === '' || Array.isArray(v) && !v.length

/** Names of the boxes that must still be filled, in the form and in its new or changed lines. */
export function stillNeeded(form: Form, edits: Edits): string[] {
  const open = (cells: Cell[], typed: Edits) => cells.filter((c) => c.required && !c.hidden && c.type !== 'boolean' && c.type !== 'lines' && isEmpty(c.name in typed ? typed[c.name] : c.value)).map((c) => c.label)
  const all = form.sections.flatMap((s) => s.fields)
  const lines = all.filter((f): f is Line => f.type === 'lines' && f.name in edits)
    .flatMap((f) => applyLines(f, edits[f.name]).filter((r) => r.id === false || Object.keys(r.values).length).flatMap((r) => open(r.cells, r.values)))
  return [...new Set([...open(all, edits), ...lines])]
}
