import { useCallback, useEffect, useRef, useState } from 'react'
import { ChevronRight, FileText, Plus, Search, Trash2, X } from 'lucide-react'
import { OfflineError, rpc } from '../api'
import { getLang, t } from '../i18n'
import { ScreenHeader } from '../ui'
import { Cell, Edits, Form, Line, Page, Ref, Row, applyLines, lineEdits, readFile, stillNeeded } from './model'

const call = (name: string, params: object = {}) => rpc(`/cm/api/v1/desk/${name}`, params)
const message = (e: unknown) => (e instanceof OfflineError ? 'This page needs a signal. Try again when you are connected.' : (e as Error).message)
const Problem = ({ text }: { text?: string }) => (text ? <p className="card hint danger" role="alert">{text}</p> : null)

export type DeskGroup = { title: string; items: { title: string; report?: boolean; ref?: Ref }[] }

/** The work pages of the user's role. The server decides which exist and what is on them (cm.desk). Needs a signal. */
export function Desk({ groups, title, footer }: { groups: DeskGroup[]; title: string; footer?: React.ReactNode }) {
  const [stack, setStack] = useState<Page[]>([])
  const depth = useRef(0)
  depth.current = stack.length
  // Each page is one step in the address, so the phone's Back button goes back one page.
  useEffect(() => {
    if (window.location.hash !== '#work') window.history.replaceState(null, '', '#work')
    const back = () => {
      const n = Number(window.location.hash.split('/')[1] ?? 0)
      if (window.location.hash.startsWith('#work') && n < depth.current) setStack((s) => s.slice(0, n))
    }
    window.addEventListener('hashchange', back)
    return () => window.removeEventListener('hashchange', back)
  }, [])
  const open = (page: Page) => {
    setStack((s) => [...s, page])
    window.location.hash = `work/${depth.current + 1}`
    window.scrollTo(0, 0)
  }
  const swap = (page: Page) => setStack((s) => [...s.slice(0, -1), page])
  const back = () => window.history.back()
  const page = stack[stack.length - 1]
  const key = `${stack.length}:${page?.ref?.model}:${page?.ref?.id}`
  if (page?.report) return <Reports onBack={back} />
  if (page?.ref?.kind === 'list') return <List key={key} page={page} open={open} onBack={back} />
  if (page?.ref) return <Record key={key} page={page} open={open} swap={swap} onBack={back} />
  return (
    <>
      <header className="home-head"><div><h1>{t('Work')}</h1><p>{title}</p></div></header>
      <main>
        {groups.map((g) => (
          <section key={g.title} className="card" aria-label={g.title}><h2>{t(g.title)}</h2>
            {g.items.map((i) => <button key={i.title} className="desk-row" onClick={() => open(i.report ? { report: true, title: i.title } : { ref: i.ref, title: i.title })}><span>{i.title}</span><ChevronRight size={20} aria-hidden /></button>)}
          </section>
        ))}
        {footer}
      </main>
    </>
  )
}

function List({ page, open, onBack }: { page: Page; open: (p: Page) => void; onBack: () => void }) {
  const ref = page.ref!
  const [term, setTerm] = useState(page.term ?? '')
  const [data, setData] = useState<{ rows: Row[]; more: boolean; create: boolean }>()
  const [error, setError] = useState<string>()
  const latest = useRef(0)
  const load = useCallback(async (text: string, offset: number) => {
    const mine = ++latest.current
    try {
      const next = await call('rows', { ref, term: text, offset })
      if (mine !== latest.current) return
      setData((d) => ({ ...next, rows: offset && d ? [...d.rows, ...next.rows] : next.rows }))
      setError(undefined)
    } catch (e) { if (mine === latest.current) setError(message(e)) }
  }, [ref])
  useEffect(() => {
    page.term = term // kept while a record is open
    const wait = setTimeout(() => load(term, 0), term ? 300 : 0)
    return () => clearTimeout(wait)
  }, [term, load, page])
  const show = (id: number | false, title: string) => open({ ref: { ...ref, id, kind: 'form' }, title })
  return (
    <>
      <ScreenHeader title={page.title} onBack={onBack} right={data?.create && <button className="btn small primary" onClick={() => show(false, page.title)}><Plus size={18} aria-hidden /> {t('New')}</button>} />
      <main>
        <label className="desk-search"><Search size={20} aria-hidden /><input type="search" aria-label={t('Search')} placeholder={t('Search')} value={term} onChange={(e) => setTerm(e.target.value)} /></label>
        <Problem text={error} />
        {!data && !error && <p className="hint">{t('Loading…')}</p>}
        {data && !data.rows.length && <p className="card empty">{t('Nothing here yet.')}</p>}
        {data?.rows.map((r) => (
          <button key={r.id} className="card desk-card" onClick={() => show(r.id, page.title)}>
            <span className="card-head"><strong>{r.title}</strong>{r.state && <b className="badge info">{r.state}</b>}</span>
            {r.cells.map((c) => <span key={c.name} className="pair"><small>{c.label}</small><span>{c.text}</span></span>)}
          </button>
        ))}
        {data?.more && <button className="btn secondary wide" onClick={() => load(term, data.rows.length)}>{t('Show more')}</button>}
      </main>
    </>
  )
}

function Record({ page, open, swap, onBack }: { page: Page; open: (p: Page) => void; swap: (p: Page) => void; onBack: () => void }) {
  const ref = page.ref!
  const [form, setForm] = useState<Form>()
  const [edits, setEdits] = useState<Edits>({})
  const [error, setError] = useState<string>()
  const [busy, setBusy] = useState(false)
  const now = useRef(edits)
  const latest = useRef(0)
  now.current = edits
  const dirty = Object.keys(edits).length > 0

  const refresh = useCallback(async (changes: Edits) => {
    const mine = ++latest.current
    try {
      const next: Form = await call('form', { ref, changes: Object.keys(changes).length ? changes : null })
      if (mine === latest.current) { setForm(next); setError(undefined) }
    } catch (e) { if (mine === latest.current) setError(message(e)) }
  }, [ref])
  // The first load, then again shortly after typing stops: totals and conditions follow what was entered.
  useEffect(() => {
    if (!dirty) { refresh({}); return }
    const wait = setTimeout(() => refresh(edits), 500)
    return () => clearTimeout(wait)
  }, [edits, dirty, refresh])

  const change = (changes: Edits) => setEdits((e) => ({ ...e, ...changes }))
  const leave = () => { if (!dirty || window.confirm(t('Leave without saving?'))) onBack() }
  const run = async (work: () => Promise<void>) => {
    latest.current++ // an older refresh must not overwrite the result
    setBusy(true)
    setError(undefined)
    try { await work() } catch (e) { setError(message(e)); window.scrollTo(0, 0) } finally { setBusy(false) }
  }
  /** Saves what was typed and answers with the record's screen. */
  const store = async (): Promise<Ref> => {
    if (!Object.keys(now.current).length && ref.id) return ref
    const saved: Form = await call('save', { ref, changes: now.current })
    setEdits({})
    setForm(saved)
    return { ...ref, id: saved.id }
  }
  const save = () => run(async () => { const at = await store(); if (at.id !== ref.id) swap({ ...page, ref: at }) })
  const press = (button: { name: string; confirm?: string }, line?: { field: string; id: number }) => {
    if (button.confirm && !window.confirm(button.confirm)) return
    run(async () => {
      const at = await store()
      const next = await call('press', { ref: at, name: button.name, line })
      if (next.pdf) window.location.assign(next.pdf)
      else if (next.ref) (next.closed ? swap : open)({ ref: next.ref, title: next.ref.title || page.title })
      else if (next.closed) onBack()
      else { if (at.id !== ref.id) swap({ ...page, ref: at }); setForm(await call('form', { ref: at })) }
    })
  }
  const remove = () => { if (window.confirm(t('Delete this?'))) run(async () => { await call('delete', { ref }); onBack() }) }
  const missing = form ? stillNeeded(form, edits) : []

  return (
    <>
      <ScreenHeader title={page.title} onBack={leave} right={form?.state && <b className="badge info">{form.state}</b>} />
      <main aria-busy={busy}>
        {form?.title && <h2 className="section">{form.title}</h2>}
        <Problem text={error} />
        {!form && !error && <p className="hint">{t('Loading…')}</p>}
        {form?.sections.map((s, i) => (
          <section key={i} className="card" aria-label={s.title || page.title}>{s.title && <h2>{s.title}</h2>}
            {s.fields.map((f) => f.type === 'lines'
              ? <Lines key={f.name} table={f as Line} at={ref} edits={edits} onChange={change} press={press} />
              : <Field key={f.name} cell={f} at={ref} edits={edits} value={f.name in edits ? edits[f.name] : f.value} onChange={(v, extra) => change({ [f.name]: v, ...extra })} />)}
          </section>
        ))}
        {form?.editable && (dirty || !form.wizard && !form.id) && missing.length > 0 && <p className="hint warn">{t('Still needed')}: {missing.join(', ')}</p>}
        {form?.editable && !form.wizard && (dirty || !form.id) && <div className="save-bar">
          <button className="btn secondary" disabled={busy} onClick={() => (form.id ? setEdits({}) : leave())}>{t('Discard')}</button>
          <button className="btn primary" disabled={busy || missing.length > 0} onClick={save}>{t(busy ? 'Saving…' : 'Save')}</button></div>}
        {form?.buttons.map((b) => <button key={b.name} className={`btn wide ${b.primary && !dirty || form.wizard ? 'primary' : 'secondary'}`} disabled={busy || dirty && missing.length > 0} onClick={() => press(b)}>{b.label}</button>)}
        {form?.prints.map((p) => <a key={p.url} className="btn secondary wide" href={p.url}><FileText size={20} aria-hidden /> {p.label}</a>)}
        {form?.deletable && <button className="btn plain wide" disabled={busy} onClick={remove}><Trash2 size={18} aria-hidden /> {t('Delete')}</button>}
      </main>
    </>
  )
}

type Change = (value: any, extra?: Edits) => void
function Field({ cell: f, value, at, edits, line, onChange }: { cell: Cell; value: any; at: Ref; edits: Edits; line?: { field: string; id: number | false; values: Edits }; onChange: Change }) {
  if (f.readonly) {
    if (f.type === 'binary') return f.value && at.id && !line ? <a className="btn secondary wide" href={`/web/content/${at.model}/${at.id}/${f.name}?download=true`}><FileText size={20} aria-hidden /> {f.label}</a> : null
    return f.text ? <div className="pair"><small>{f.label}</small><span className="desk-text">{f.text}</span></div> : null
  }
  const label = <span>{f.label}{f.required ? ' *' : ''}</span>
  if (f.type === 'boolean') return <label className="desk-check"><input type="checkbox" checked={!!value} onChange={(e) => onChange(e.target.checked)} /> {label}</label>
  if (f.type === 'selection') return <label className="field">{label}<select value={value || ''} onChange={(e) => onChange(e.target.value || false)}><option value="">{t('Choose…')}</option>{f.options?.map(([v, text]) => <option key={v} value={v}>{text}</option>)}</select></label>
  if (f.type === 'many2one' || f.type === 'many2many') return <Picker cell={f} value={value} at={at} edits={edits} line={line} onChange={onChange} />
  if (f.type === 'binary') {
    return <label className="field">{label}<input type="file" onChange={async (e) => { const file = e.target.files?.[0]; if (file) onChange(await readFile(file), f.filename ? { [f.filename]: file.name } : {}) }} />{f.value && <small>{t('A file is saved.')}</small>}</label>
  }
  if (f.type === 'text') return <label className="field">{label}<textarea rows={3} value={value || ''} onChange={(e) => onChange(e.target.value)} /></label>
  const number = ['integer', 'float', 'monetary'].includes(f.type)
  const type = number ? 'number' : f.type === 'date' ? 'date' : f.type === 'datetime' ? 'datetime-local' : 'text'
  // An empty number box is easier to fill than a 0 that has to be deleted first.
  return <label className="field">{label}<input type={type} inputMode={number ? 'decimal' : undefined} step={number ? 'any' : undefined} value={number ? value || '' : value || ''}
    onChange={(e) => onChange(number ? (e.target.value === '' ? 0 : Number(e.target.value)) : e.target.value || false)} /></label>
}

function Picker({ cell: f, value, at, edits, line, onChange }: { cell: Cell; value: any; at: Ref; edits: Edits; line?: { field: string; id: number | false; values: Edits }; onChange: Change }) {
  const many = f.type === 'many2many'
  const chosen: { id: number; text: string }[] = many ? value || [] : []
  const [term, setTerm] = useState<string>()
  const [found, setFound] = useState<{ id: number; text: string }[]>([])
  const [error, setError] = useState<string>()
  const [picked, setPicked] = useState<string>()
  const searching = term !== undefined
  useEffect(() => {
    if (term === undefined) return
    let stale = false
    const wait = setTimeout(async () => {
      try {
        const next = await call('options', { ref: at, field: f.name, term, changes: Object.keys(edits).length ? edits : null, line })
        if (!stale) { setFound(next); setError(undefined) }
      } catch (e) { if (!stale) setError(message(e)) }
    }, term ? 300 : 0)
    return () => { stale = true; clearTimeout(wait) }
  }, [term]) // eslint-disable-line react-hooks/exhaustive-deps
  const choose = (o: { id: number; text: string }) => {
    if (many) onChange(chosen.some((c) => c.id === o.id) ? chosen : [...chosen, o])
    else { setPicked(o.text); onChange(o.id) }
    setTerm(undefined)
  }
  const shown = many ? '' : value ? (value === f.value ? f.text : picked ?? f.text) : ''
  return (
    <div className="field" role="group" aria-label={f.label}>
      <span>{f.label}{f.required ? ' *' : ''}</span>
      {many && chosen.length > 0 && <div className="chips">{chosen.map((c) => <button key={c.id} type="button" className="chip" aria-label={`${t('Remove')} ${c.text}`} onClick={() => onChange(chosen.filter((x) => x.id !== c.id))}>{c.text} <X size={16} aria-hidden /></button>)}</div>}
      {!searching
        ? <div className="desk-pick"><button type="button" className="desk-choice" onClick={() => setTerm('')}>{shown || t('Choose…')}</button>
          {!many && !!value && !f.required && <button type="button" className="icon-btn" aria-label={`${t('Clear')} ${f.label}`} onClick={() => onChange(false)}><X size={20} aria-hidden /></button>}</div>
        : <><div className="desk-pick"><input autoFocus aria-label={`${t('Search')} ${f.label}`} placeholder={t('Search')} value={term} onChange={(e) => setTerm(e.target.value)} />
            <button type="button" className="icon-btn" aria-label={t('Cancel')} onClick={() => setTerm(undefined)}><X size={20} aria-hidden /></button></div>
          <Problem text={error} />
          <div className="desk-options">{found.map((o) => <button key={o.id} type="button" className="desk-row" onClick={() => choose(o)}>{o.text}</button>)}{!found.length && !error && <p className="hint">{t('Nothing found.')}</p>}</div></>}
    </div>
  )
}

/** A table inside a form: one closed card per row, opened to edit. */
function Lines({ table, at, edits, onChange, press }: { table: Line; at: Ref; edits: Edits; onChange: (e: Edits) => void; press: (b: { name: string }, line: { field: string; id: number }) => void }) {
  const [openRow, setOpenRow] = useState<string>()
  const rows = applyLines(table, edits[table.name])
  const update = (next: typeof rows, removed: number[]) => onChange({ [table.name]: lineEdits(next, removed) })
  const removed: number[] = edits[table.name]?.removed ?? []
  return (
    <div className="desk-lines" role="group" aria-label={table.label}>
      <strong>{table.label}</strong>
      {!rows.length && <p className="hint">{t('Nothing here yet.')}</p>}
      {rows.map((row) => {
        const cells = row.cells.filter((c) => !c.hidden)
        const first = cells.filter((c) => c.text).slice(0, 4)
        const editable = !table.readonly && cells.some((c) => !c.readonly)
        return (
          <div key={row.key} className="line">
            {openRow === row.key && editable
              ? cells.map((c) => <Field key={c.name} cell={c} value={c.name in row.values ? row.values[c.name] : c.value} at={at} edits={edits} line={{ field: table.name, id: row.id, values: row.values }}
                onChange={(v, extra) => update(rows.map((r) => (r.key === row.key ? { ...r, values: { ...r.values, [c.name]: v, ...extra } } : r)), removed)} />)
              : (table.readonly ? cells.filter((c) => c.text) : first).map((c) => <div key={c.name} className="pair"><small>{c.label}</small><span className="desk-text">{c.text}</span></div>)}
            <div className="line-foot">
              {editable ? <button type="button" className="link" aria-expanded={openRow === row.key} onClick={() => setOpenRow(openRow === row.key ? undefined : row.key)}>{t(openRow === row.key ? 'Done' : 'Edit')}</button> : <span />}
              {row.id !== false && row.buttons.map((b) => <button type="button" key={b.name} className="btn small" onClick={() => press(b, { field: table.name, id: row.id as number })}>{b.label}</button>)}
              {(row.id === false || table.remove) && !table.readonly && <button type="button" className="icon-btn" aria-label={`${t('Remove')} ${first[0]?.text ?? ''}`} onClick={() => update(rows.filter((r) => r.key !== row.key), row.id ? [...removed, row.id] : removed)}><Trash2 size={20} aria-hidden /></button>}
            </div>
          </div>
        )
      })}
      {table.add && <button type="button" className="btn secondary wide" onClick={() => { const n = rows.filter((r) => r.id === false).length; update([...rows, { ...table.blank, id: false, key: `new${n}`, values: {} }], removed); setOpenRow(`new${n}`) }}><Plus size={18} aria-hidden /> {t('Add a line')}</button>}
    </div>
  )
}

type Column = { key: string; label: string; type: string }
type Table = { title: string; period: string; date_from: string; date_to: string; label: string; note: string; currency: string; columns: Column[]; rows: Record<string, any>[]; total: Record<string, number> }
function Reports({ onBack }: { onBack: () => void }) {
  const [menu, setMenu] = useState<{ name: string; title: string }[]>([])
  const [name, setName] = useState<string>()
  const [dates, setDates] = useState<{ date_from?: string; date_to?: string }>({})
  const [data, setData] = useState<Table>()
  const [error, setError] = useState<string>()
  useEffect(() => void call('reports').then((m) => { setMenu(m); setName(m[0]?.name) }).catch((e) => setError(message(e))), [])
  useEffect(() => {
    if (!name) return
    let stale = false
    call('report', { name, ...dates }).then((d) => { if (!stale) { setData(d); setError(undefined) } }).catch((e) => { if (!stale) setError(message(e)) })
    return () => { stale = true }
  }, [name, dates])
  const text = (v: any, type: string) => (v === null || v === undefined || v === '' ? '–' : type === 'text' ? v : `${Number(v).toLocaleString('en-IN', { maximumFractionDigits: 2 })}${type === 'pct' ? ' %' : ''}`)
  return (
    <>
      <ScreenHeader title="Reports" onBack={onBack} />
      <main>
        <label className="field"><span>{t('Report')}</span><select value={name ?? ''} onChange={(e) => { setDates({}); setData(undefined); setName(e.target.value) }}>{menu.map((m) => <option key={m.name} value={m.name}>{m.title}</option>)}</select></label>
        <Problem text={error} />
        {data && !['all', 'none'].includes(data.period) && <div className="row">
          <label className="field"><span>{t('From')}</span><input type="date" value={data.date_from} onChange={(e) => e.target.value && setDates({ date_from: e.target.value, date_to: data.date_to })} /></label>
          <label className="field"><span>{t('To')}</span><input type="date" value={data.date_to} onChange={(e) => e.target.value && setDates({ date_from: data.date_from, date_to: e.target.value })} /></label></div>}
        {data?.label && <p className="hint">{data.label}</p>}
        {data && !data.rows.length && <p className="card empty">{t('Nothing here yet.')}</p>}
        {data && data.rows.length > 0 && <div className="desk-table"><table>
          <thead><tr>{data.columns.map((c) => <th key={c.key} scope="col" className={c.type === 'text' ? '' : 'num'}>{c.label}</th>)}</tr></thead>
          <tbody>{data.rows.map((r, i) => <tr key={i}>{data.columns.map((c) => <td key={c.key} className={c.type === 'text' ? '' : 'num'}>{text(r[c.key], c.type)}</td>)}</tr>)}</tbody>
          {Object.keys(data.total).length > 0 && <tfoot><tr>{data.columns.map((c, i) => <td key={c.key} className={c.type === 'text' ? '' : 'num'}>{c.key in data.total ? text(data.total[c.key], c.type) : i === 0 ? t('Total') : ''}</td>)}</tr></tfoot>}
        </table></div>}
        {data?.note && <p className="hint">{data.note}</p>}
        {data && <p className="hint" lang={getLang()}>{t('Amounts in')} {data.currency}</p>}
      </main>
    </>
  )
}
