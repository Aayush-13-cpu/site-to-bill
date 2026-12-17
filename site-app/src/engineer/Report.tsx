import { useState } from 'react'
import { Camera, Check, Plus } from 'lucide-react'
import { Ctx, today } from '../App'
import { t } from '../i18n'
import { sendRequest } from '../requests'
import { getPref, incompleteCount, isComplete, putPref } from '../store'
import { BsPicker, Chips, LineBox, Num, ScreenHeader, Select, Stepper, Text, Thumb, Tip } from '../ui'
import { issueRequests, num, progressToday, shortDate, suggestions } from './logic'

const STEPS = ['Work', 'Labour', 'Machines', 'Photos'] as const

/** Mockup M5: Work, Labour, Machines, Photos. Every edit is already stored; "Save draft" just leaves. */
export function Report(c: Ctx) {
  const { masters: m, draft: d, form, projectId } = c
  const [step, setStep] = useState(0)
  const [pickDate, setPickDate] = useState(false)
  const [asked, setAsked] = useState('')
  if (!d) return <ScreenHeader title="Daily report" onBack={() => c.go('home')} />
  const boq = m.boq_items.filter((b) => b.project_id === projectId)
  const locations = m.locations.filter((l) => l.project_id === projectId)
  const boqOptions = boq.map((b): [number, string] => [b.id, `${b.code} · ${b.name}`])
  const planned = progressToday({ ...m, done_today: [] }, projectId, c.date).filter((p) => p.planned > 0)
  const extra = d.work.filter((l) => !planned.some((p) => p.item.id === l.boq_item_id && d.work.find((w) => w.boq_item_id === p.item.id) === l))
  const suggested = suggestions(m, d.work)
  const incomplete = incompleteCount(d)

  const setDone = async (itemId: number, value: number | null) => {
    const line = d.work.find((l) => l.boq_item_id === itemId)
    if (line) return value === null ? form.removeLine('work', line.uuid) : form.setField('work', line.uuid, 'quantity', value)
    const last = await getPref<number>(`location:${itemId}`)
    const location_id = locations.some((l) => l.id === last) ? last! : locations.length === 1 ? locations[0].id : null
    form.addLine('work', { boq_item_id: itemId, location_id, quantity: value })
  }
  const setLocation = (lineId: string, itemId: unknown, value: number | string | null) => {
    form.setField('work', lineId, 'location_id', value)
    putPref(`location:${itemId}`, value)
  }
  const askIssue = async () => {
    const made = issueRequests(m, d)
    for (const r of made) await sendRequest(r)
    setAsked(`${made.length} issue request${made.length === 1 ? '' : 's'} sent for approval.`)
    await c.reload()
    c.syncNow()
  }
  const send = () => {
    form.change((x) => void (x.submit = true))
    c.go('home')
    setTimeout(c.syncNow, 100)
  }
  const lastItem = d.labour.at(-1)?.boq_item_id ?? d.work[0]?.boq_item_id ?? null

  return (
    <>
      <ScreenHeader title="Daily report" onBack={() => (step ? setStep(step - 1) : c.go('home'))}
        right={<button className="link" onClick={() => setPickDate(!pickDate)} aria-expanded={pickDate}>{shortDate(c.date)}</button>} />
      <main>
        {pickDate && <div className="card"><input type="date" aria-label="Date" value={c.date} max={today()} onChange={(e) => c.setDate(e.target.value || today())} /><BsPicker value={c.date} max={today()} onChange={c.setDate} /></div>}
        <ol className="steps">{STEPS.map((s, i) => <li key={s} className={i <= step ? 'on' : ''}><button onClick={() => setStep(i)} aria-current={i === step ? 'step' : undefined}>{t(s)}</button></li>)}</ol>
        {c.locked && <div className="banner ok" role="status"><Check size={18} aria-hidden /> This report is {c.officeState}. Changes are made in the office.</div>}
        {d.message && <div className={`banner ${d.status === 'failed' ? 'danger' : 'warn'}`} role={d.status === 'failed' ? 'alert' : 'status'}>{d.message}</div>}
        <fieldset disabled={c.locked}>
          {step === 0 && <>
            <div className="field"><span>{t('Weather')}</span><Chips label="Weather" options={[['clear', 'Clear'], ['cloudy', 'Cloudy'], ['rain', 'Rain']]} value={d.weather} disabled={c.locked} onChange={(v) => form.change((x) => void (x.weather = v))} /></div>
            <Tip id="report">Type what was done today. Leave a box empty if that work did not happen.</Tip>
            {planned.map(({ item, planned: target }) => {
              const line = d.work.find((l) => l.boq_item_id === item.id)
              return (
                <section key={item.id} className="card work"><h2>{item.name}</h2><p>{t('Planned today')}: {num(target)} {item.unit}</p>
                  <label className="done"><span>{t('Done')}</span><input type="number" inputMode="decimal" min="0" step="any" aria-label={`Done, ${item.name}`} value={line?.quantity ?? ''} onChange={(e) => setDone(item.id, e.target.value === '' ? null : Number(e.target.value))} /><em>{item.unit}</em></label>
                  {line && locations.length > 1 && <Select label={t('Location')} value={line.location_id} options={locations.map((x) => [x.id, x.name])} onChange={(v) => setLocation(line.uuid, item.id, v)} />}
                  {line && !locations.length && <p className="hint warn">Add a site location in the office first.</p>}
                  {item.photo_required && !d.photos.length && line && <p className="hint warn"><Camera size={16} aria-hidden /> Needs a photo before sending.</p>}
                </section>
              )
            })}
            {suggested.length > 0 && (
              <section className="peach"><h2>{t('Suggested materials from this work')}</h2><p>{suggested.map((s) => `${s.name} ${num(s.quantity)} ${s.unit}`).join(' · ')}</p>
                {asked ? <p role="status"><Check size={16} aria-hidden /> {asked}</p> : <button className="btn outline wide" onClick={askIssue}>{t('Create issue request')}</button>}</section>
            )}
            {extra.map((l, i) => (
              <div className="card" key={l.uuid}><LineBox label={`other work ${i + 1}`} incomplete={!isComplete('work', l)} onRemove={() => form.removeLine('work', l.uuid)}>
                <Select label={t('Work')} value={l.boq_item_id} options={boqOptions} onChange={(v) => form.setField('work', l.uuid, 'boq_item_id', v)} />
                <Select label={t('Location')} value={l.location_id} options={locations.map((x) => [x.id, x.name])} onChange={(v) => setLocation(l.uuid, l.boq_item_id, v)} />
                <Num label={t('Done')} unit={boq.find((b) => b.id === l.boq_item_id)?.unit} value={l.quantity} onChange={(v) => form.setField('work', l.uuid, 'quantity', v)} />
              </LineBox></div>
            ))}
            <button className="dashed" onClick={() => form.addLine('work', locations.length === 1 ? { location_id: locations[0].id } : {})}><Plus size={20} aria-hidden /> {t('Add other work')}</button>
            <section className="card"><h2>{t('Delays')}</h2>
              {d.delay.map((l, i) => (
                <LineBox key={l.uuid} label={`delay ${i + 1}`} incomplete={!isComplete('delay', l)} onRemove={() => form.removeLine('delay', l.uuid)}>
                  <Select label={t('Cause')} value={l.cause} options={m.delay_causes} onChange={(v) => form.setField('delay', l.uuid, 'cause', v)} />
                  <Num label="Hours lost" unit="h" value={l.hours} onChange={(v) => form.setField('delay', l.uuid, 'hours', v)} />
                  <Text label="What happened" value={l.note} onChange={(v) => form.setField('delay', l.uuid, 'note', v)} /></LineBox>
              ))}
              <button className="dashed" onClick={() => form.addLine('delay')}><Plus size={20} aria-hidden /> {t('Add a delay')}</button></section>
          </>}
          {step === 1 && <>
            <Tip id="labour">Choose a worker by name, or enter a whole gang with a head count.</Tip>
            {d.labour.map((l, i) => (
              <div className="card" key={l.uuid}><LineBox label={`labour ${i + 1}`} incomplete={!isComplete('labour', l)} onRemove={() => form.removeLine('labour', l.uuid)}>
                <Select label={t('Trade')} value={l.trade} options={m.trades} onChange={(v) => form.setField('labour', l.uuid, 'trade', v)} />
                <Select label={t('Worker')} value={l.employee_id} options={(m.workers ?? []).map((w) => [w.id, w.name])} onChange={(v) => form.change((x) => {
                  const line = x.labour.find((y) => y.uuid === l.uuid)!
                  line.employee_id = v
                  if (v) { line.headcount = 1; line.trade = m.workers?.find((w) => w.id === v)?.trade ?? line.trade }
                })} />
                {!l.employee_id && <><Stepper label={t('Workers')} value={Number(l.headcount) || 0} onChange={(v) => form.setField('labour', l.uuid, 'headcount', v)} />
                  <Text label="Gang / Mistri" value={l.gang} onChange={(v) => form.setField('labour', l.uuid, 'gang', v)} /></>}
                <Select label={t('For work item')} value={l.boq_item_id} options={boqOptions} onChange={(v) => form.setField('labour', l.uuid, 'boq_item_id', v)} />
                <div className="row"><Num label="Hours each" unit="h" value={l.hours} onChange={(v) => form.setField('labour', l.uuid, 'hours', v)} /><Num label={t('Overtime')} unit="h" value={l.ot_hours} onChange={(v) => form.setField('labour', l.uuid, 'ot_hours', v)} /></div>
              </LineBox></div>
            ))}
            <button className="dashed" onClick={() => form.addLine('labour', { boq_item_id: lastItem })}><Plus size={20} aria-hidden /> {t('Add workers')}</button>
          </>}
          {step === 2 && <>
            {d.equipment.map((l, i) => (
              <div className="card" key={l.uuid}><LineBox label={`machine ${i + 1}`} incomplete={!isComplete('equipment', l)} onRemove={() => form.removeLine('equipment', l.uuid)}>
                <Select label="Machine" value={l.equipment_id} options={m.equipment.map((x) => [x.id, x.name])} onChange={(v) => form.setField('equipment', l.uuid, 'equipment_id', v)} />
                <div className="row three"><Num label="Worked" unit="h" value={l.hours_worked} onChange={(v) => form.setField('equipment', l.uuid, 'hours_worked', v)} /><Num label="Idle" unit="h" value={l.idle_hours} onChange={(v) => form.setField('equipment', l.uuid, 'idle_hours', v)} /><Num label="Fuel" unit="L" value={l.fuel_litres} onChange={(v) => form.setField('equipment', l.uuid, 'fuel_litres', v)} /></div>
                <Text label="Why idle or broken (optional)" value={l.note} onChange={(v) => form.setField('equipment', l.uuid, 'note', v)} />
              </LineBox></div>
            ))}
            <button className="dashed" onClick={() => form.addLine('equipment')}><Plus size={20} aria-hidden /> {t('Add a machine')}</button>
            <section className="card"><h2>{t('Materials used')}</h2>
              {d.material.map((l, i) => (
                <LineBox key={l.uuid} label={`material ${i + 1}`} incomplete={!isComplete('material', l)} onRemove={() => form.removeLine('material', l.uuid)}>
                  <Select label={t('Material')} value={l.product_id} options={m.products.map((p) => [p.id, p.name])} onChange={(v) => form.setField('material', l.uuid, 'product_id', v)} />
                  <Num label={t('Quantity')} unit={m.products.find((p) => p.id === l.product_id)?.uom} value={l.quantity} onChange={(v) => form.setField('material', l.uuid, 'quantity', v)} /></LineBox>
              ))}
              <button className="dashed" onClick={() => form.addLine('material')}><Plus size={20} aria-hidden /> {t('Add a material')}</button></section>
          </>}
          {step === 3 && <>
            <div className="photos">{d.photos.map((p) => <Thumb key={p.uuid} id={p.uuid} uploaded={p.uploaded} />)}</div>
            <label className="dashed file-btn"><Camera size={20} aria-hidden /> {t('Take or add photos')}
              <input className="visually-hidden" type="file" accept="image/*" capture="environment" multiple onChange={(e) => { form.addPhotos(e.target.files); e.target.value = '' }} /></label>
            <Text label={t('Remarks')} multiline value={d.remarks} onChange={(v) => form.change((x) => void (x.remarks = v))} />
            {incomplete > 0 && <p className="hint warn">Finish or remove {incomplete} incomplete line{incomplete > 1 ? 's' : ''} before sending.</p>}
          </>}
        </fieldset>
      </main>
      <footer className="actions two">
        <button className="btn secondary" onClick={() => c.go('home')}>{t('Save draft')}</button>
        {step < 3 ? <button className="btn primary" onClick={() => { setStep(step + 1); window.scrollTo(0, 0) }}>{t('Next')}: {t(STEPS[step + 1])}</button>
          : m.user.can_submit && !c.locked ? <button className="btn primary" disabled={incomplete > 0} onClick={send}>{t('Send report')}</button>
            : <button className="btn primary" onClick={() => c.go('home')}>{t('Done')}</button>}
      </footer>
    </>
  )
}
