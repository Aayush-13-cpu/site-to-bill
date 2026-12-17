import { useEffect, useState } from 'react'
import { Ctx, today } from '../App'
import { enqueue } from '../outbox'
import { t } from '../i18n'
import { getPref, putPref, uuid } from '../store'
import { Chips, Num, Pill, ScreenHeader, Select, Text, Tip } from '../ui'

type Form = { uuid: string; kind: 'cash' | 'bill' | 'advance'; amount: number | null; description: string; boq_item_id: number | null; cost_code_id: number | null; date: string }
const blank = (): Form => ({ uuid: uuid(), kind: 'cash', amount: null, description: '', boq_item_id: null, cost_code_id: null, date: today() })

/** Daily expense note (M10-05). Typed text is kept on the phone until it is sent. */
export function Expense(c: Ctx) {
  const { masters: m, projectId } = c
  const key = `expense:${m.user.id}:${projectId}`
  const [f, setF] = useState<Form>(blank)
  const [problem, setProblem] = useState('')
  useEffect(() => void getPref<Form>(key).then((saved) => saved && setF(saved)), [key])
  const save = (patch: Partial<Form>) => {
    const next = { ...f, ...patch }
    setF(next)
    putPref(key, next).then(() => setProblem(''), () => setProblem('Could not save on this phone (storage full?).'))
  }
  const overhead = (m.cost_codes ?? []).filter((x) => x.project_id === projectId && m.overhead_codes?.includes(x.id))
  const ready = (f.amount ?? 0) > 0 && f.description.trim() && (f.kind === 'advance' || f.boq_item_id || f.cost_code_id)
  const send = async () => {
    try {
      await enqueue(m.user.id, 'expense.upsert', { ...f, project_id: projectId, submit: true })
      await putPref(key, undefined)
      await c.reload()
      c.go('home')
      c.syncNow()
    } catch { setProblem('Could not save on this phone (storage full?).') }
  }
  return (
    <>
      <ScreenHeader title="Site expense" onBack={() => c.go('home')} right={<Pill state={c.sync} onClick={c.syncNow} />} />
      <main>
        <Tip id="expense">Finance checks every expense before it is posted. Keep the paper bill.</Tip>
        <Chips label="Type" options={[['cash', 'Cash paid'], ['bill', 'Bill received'], ['advance', 'Advance']]} value={f.kind} onChange={(kind) => save({ kind })} />
        <Num label="Amount" unit="Rs" value={f.amount} onChange={(amount) => save({ amount })} />
        <Text label="What for" value={f.description} onChange={(description) => save({ description })} />
        <Select label="For work item" value={f.boq_item_id} options={m.boq_items.filter((b) => b.project_id === projectId).map((b) => [b.id, `${b.code} · ${b.name}`])} onChange={(v) => save({ boq_item_id: v as number | null })} />
        {!f.boq_item_id && overhead.length > 0 && <Select label="Or a site overhead" value={f.cost_code_id} options={overhead.map((x) => [x.id, x.name])} onChange={(v) => save({ cost_code_id: v as number | null })} />}
        <label className="field"><span>{t('Date')}</span><input type="date" value={f.date} max={today()} onChange={(e) => save({ date: e.target.value || today() })} /></label>
        {problem && <div className="banner danger" role="alert">{problem}</div>}
      </main>
      <footer className="actions two"><button className="btn secondary" onClick={() => c.go('home')}>{t('Save draft')}</button><button className="btn primary" disabled={!ready} onClick={send}>{t('Send to finance')}</button></footer>
    </>
  )
}
