import { useEffect, useState } from 'react'
import { Plus } from 'lucide-react'
import { Ctx, today } from '../App'
import { formatBs } from '../bs'
import { t } from '../i18n'
import { sendRequest } from '../requests'
import { RequestDraft, getPref, putPref, putRequest, uuid } from '../store'
import { Chips, LineBox, Num, Pill, ScreenHeader, Select, Tip } from '../ui'
import { addDays, num, onSite, requestReady, routeOf, unitName } from './logic'

/** Mockup M6. Each item shows where it will probably come from; the office decides on approval. */
export function Request(c: Ctx) {
  const { masters: m, projectId } = c
  const [r, setR] = useState<RequestDraft>(c.request ?? {
    uuid: uuid(), user_id: m.user.id, project_id: projectId, boq_item_id: null, kind: 'purchase', needed_by: addDays(today(), 2), priority: 'normal', note: '', lines: [] })
  const [open, setOpen] = useState<string>()
  const [problem, setProblem] = useState('')
  const [touched, setTouched] = useState(false)
  useEffect(() => { if (!c.request) getPref<number>(`request-item:${projectId}`).then((id) => id && setR((x) => (x.boq_item_id ? x : { ...x, boq_item_id: id }))) }, [projectId])

  const save = async (next: RequestDraft) => {
    setR(next)
    setTouched(true)
    try { await putRequest(next); setProblem('') } catch { setProblem('Could not save on this phone (storage full?).') }
  }
  const setLine = (id: string, patch: Partial<RequestDraft['lines'][number]>) => save({ ...r, lines: r.lines.map((l) => (l.uuid === id ? { ...l, ...patch } : l)) })
  const add = (product_id: number | null = null) => {
    const line = { uuid: uuid(), product_id, quantity: null }
    setOpen(line.uuid)
    save({ ...r, lines: [...r.lines, line] })
  }
  const send = async () => {
    try {
      await sendRequest(r)
      putPref(`request-item:${projectId}`, r.boq_item_id)
      await c.reload()
      c.go('requests')
      c.syncNow()
    } catch { setProblem('Could not save on this phone (storage full?).') }
  }
  const used = new Map<number, number>()
  for (const q of m.requisitions ?? []) if (q.project_id === projectId) for (const l of q.lines) used.set(l.product_id, (used.get(l.product_id) ?? 0) + 1)
  const frequent = [...used.entries()].sort((a, b) => b[1] - a[1]).map(([id]) => m.products.find((p) => p.id === id)!)
    .filter((p) => p && !r.lines.some((l) => l.product_id === p.id)).slice(0, 4)
  const routes = r.lines.filter((l) => l.product_id).map((l) => ({ name: m.products.find((p) => p.id === l.product_id)?.name ?? '', route: routeOf(m, l.product_id, l.quantity) }))
  const names = (tone: string) => routes.filter((x) => x.route.tone === tone).map((x) => x.name).join(', ')

  return (
    <>
      <ScreenHeader title={r.kind === 'issue' ? 'Issue request' : 'Request material'} onBack={() => c.go('home')} right={<Pill state={c.sync} onClick={c.syncNow} />} />
      <main>
        <Select label={t('For work item')} value={r.boq_item_id} options={m.boq_items.filter((b) => b.project_id === r.project_id).map((b) => [b.id, `${b.code} · ${b.name}`])} onChange={(v) => save({ ...r, boq_item_id: v as number | null })} />
        <div className="row"><label className="field"><span>{t('Needed by')}</span><input type="date" value={r.needed_by} min={today()} onChange={(e) => save({ ...r, needed_by: e.target.value })} /><small>{formatBs(r.needed_by)} BS</small></label>
          <div className="field"><span>{t('Priority')}</span><Chips label="Priority" options={[['normal', 'Normal'], ['urgent', 'Urgent']]} value={r.priority} onChange={(priority) => save({ ...r, priority })} /></div></div>
        <h2 className="section">{t('Items')} ({r.lines.length})</h2>
        {frequent.length > 0 && <div className="chips" aria-label="Frequent items">{frequent.map((p) => <button key={p.id} className="chip" onClick={() => add(p.id)}>{p.name}</button>)}</div>}
        {r.lines.map((l, i) => {
          const product = m.products.find((p) => p.id === l.product_id)
          const stock = onSite(m, r.project_id, l.product_id)
          const route = routeOf(m, l.product_id, l.quantity)
          const unit = unitName(m, l.uom_id, product?.uom ?? '')
          if (open !== l.uuid && product && l.quantity) {
            const site = stock ? `${num(stock.on_hand)} on site${stock.days_left !== null ? `, about ${num(stock.days_left)} days` : ''}` : ''
            return <button key={l.uuid} className="card note" onClick={() => setOpen(l.uuid)} aria-label={`Change ${product.name}`}><span><strong>{product.name}</strong><small>{num(l.quantity)} {unit}{route.detail || site ? ` · ${route.detail || site}` : ''}</small></span><b className={`badge ${{ blue: 'info', green: 'ok', amber: 'warn' }[route.tone]}`}>{t(route.text)}</b></button>
          }
          return (
            <div className="card" key={l.uuid}><LineBox label={`item ${i + 1}`} incomplete={!l.product_id || !l.quantity} onRemove={() => save({ ...r, lines: r.lines.filter((x) => x.uuid !== l.uuid) })}>
              <Select label={t('Material')} value={l.product_id} options={m.products.filter((p) => p.id === l.product_id || !r.lines.some((x) => x.product_id === p.id)).map((p) => [p.id, p.name])} onChange={(v) => setLine(l.uuid, { product_id: v as number | null, uom_id: undefined })} />
              <Num label={t('Quantity')} unit={unit} value={l.quantity} onChange={(quantity) => setLine(l.uuid, { quantity })} />
            </LineBox></div>
          )
        })}
        <button className="dashed" onClick={() => add()}><Plus size={20} aria-hidden /> {t('Add another item')}</button>
        <label className="field"><span>{t('Note for approver (optional)')}</span><input value={r.note} placeholder="For example: pour planned Saturday" onChange={(e) => save({ ...r, note: e.target.value })} /></label>
        {routes.length > 0 && (
          <section className="peach"><h2>{t('How this will be routed')}</h2><p>The approver sees item, quantity and budget left.
            {names('blue') && ` ${names('blue')}: goes to purchasing.`}{names('green') && ` ${names('green')}: becomes an internal transfer from the crusher.`}{names('amber') && ` ${names('amber')}: part from the crusher, the rest goes to purchasing.`}</p></section>
        )}
        <Tip id="request">One request is for one work item, so the cost goes to the right place.</Tip>
        {problem && <div className="banner danger" role="alert">{problem}</div>}
        {!requestReady(r) && touched && <p className="hint">Choose the work item, then a material and quantity for every item.</p>}
      </main>
      <footer className="actions stack">
        <button className="btn primary" disabled={!requestReady(r)} onClick={send}>{t('Send for approval')}</button>
        <button className="btn plain" onClick={() => { putRequest(r).then(c.reload); c.go('requests') }}>{t('Save draft')}</button>
      </footer>
    </>
  )
}

