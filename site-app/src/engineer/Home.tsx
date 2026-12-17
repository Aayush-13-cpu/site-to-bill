import { Box, FileText } from 'lucide-react'
import { Ctx, today } from '../App'
import { formatBs } from '../bs'
import { nepali, t } from '../i18n'
import { openApprovals } from '../requests'
import { Pill, Tip } from '../ui'
import { dueText, num, progressToday, shortDate } from './logic'

/** Mockup M4. Two big actions, then today's numbers. */
export function Home(c: Ctx) {
  const { masters: m, projectId, draft } = c
  const day = today()
  const project = m.projects.find((p) => p.id === projectId)
  const progress = progressToday(m, projectId, day, c.date === day ? draft : undefined)
  const materials = (m.materials ?? []).filter((x) => x.project_id === projectId)
    .sort((a, b) => (a.days_left ?? 1e9) - (b.days_left ?? 1e9)).slice(0, 3)
  const machines = c.date === day ? draft?.equipment.filter((l) => l.equipment_id) ?? [] : []
  const rejected = (m.requisitions ?? []).filter((r) => r.project_id === projectId && r.state === 'rejected')
  const stuck = c.ops.filter((o) => o.status === 'needs_attention')
  const waiting = openApprovals(m.approvals, c.ops)
  const role = m.user.roles?.includes('manager') ? 'Project manager' : m.user.can_submit ? 'Site engineer' : 'Supervisor'
  return (
    <>
      <header className="home-head">
        <div><p>{t(role)} · {shortDate(day)}</p>
          {m.projects.length > 1 ? (
            <select className="site" aria-label="Project" value={projectId} onChange={(e) => c.setProject(Number(e.target.value))}>
              {m.projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          ) : <h1>{project?.name}</h1>}
          <p className="bs">{formatBs(day)} BS</p></div>
        <Pill state={c.sync} onClick={c.syncNow} />
      </header>
      <main>
        <Tip id="home">Everything you enter is saved on this phone first. It goes to the office when there is a signal.</Tip>
        <div className="tiles">
          <button className="tile accent" onClick={() => { c.setDate(day); c.go('report') }}><FileText size={26} aria-hidden /><strong>Daily report</strong><span lang="ne">{nepali('Daily report')}</span></button>
          <button className="tile ink" onClick={() => c.go('request')}><Box size={26} aria-hidden /><strong>Request material</strong><span lang="ne">{nepali('Request material')}</span></button>
        </div>
        {(waiting.length > 0 || rejected.length > 0 || stuck.length > 0) && (
          <section className="attention" aria-label="Needs attention"><h2>{t('Needs attention')}</h2>
            {waiting.length > 0 && <button className="card note" onClick={() => c.go('approvals')}><span><strong>{waiting.length} {t('waiting for your approval')}</strong><small>{waiting[0].title}</small></span><b className="badge info">{t('Open')}</b></button>}
            {stuck.map((o) => <button key={o.op_id} className="card note" onClick={() => c.go('requests')}><span><strong>The office did not accept an entry</strong><small>{o.error?.message}</small></span><b className="badge danger">{t('Check')}</b></button>)}
            {rejected.map((r) => <button key={r.id} className="card note" onClick={() => c.go('requests')}><span><strong>{r.name} was rejected</strong><small>{r.reason}</small></span><b className="badge danger">{t('Check')}</b></button>)}
          </section>
        )}
        <section className="card"><div className="card-head"><h2>{t("Today's progress")}</h2><span>{dueText(project?.report_due)}</span></div>
          {progress.length === 0 && <p className="hint">No work is planned for today. Add the plan in the office schedule, or just report what was done.</p>}
          {progress.map(({ item, planned, done }) => {
            const pct = planned ? Math.min((done / planned) * 100, 100) : 100
            return (
              <div key={item.id} className="prog"><div><span>{item.name}</span><span>{planned ? `${num(done)} of ${num(planned)}` : `${num(done)} (not planned)`} {item.unit}</span></div>
                <div className="bar" role="progressbar" aria-label={item.name} aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}><i className={pct >= 100 ? 'full' : ''} style={{ width: `${pct}%` }} /></div></div>
            )
          })}
        </section>
        {materials.length > 0 && (
          <section className="card"><h2>{t('Materials on site')}</h2><div className="stats">
            {materials.map((x) => {
              const product = m.products.find((p) => p.id === x.product_id)
              const low = x.days_left !== null && x.days_left <= Math.max(x.lead_days, 0)
              return <div key={x.product_id}><span>{product?.name}</span><strong className={low ? 'low' : ''}>{x.days_left === null ? `${num(x.on_hand)} ${product?.uom ?? ''}` : `${num(x.days_left)} days`}</strong>
                <small>{x.days_left === null ? 'daily use not set' : low ? 'order now' : 'at current use'}</small></div>
            })}
          </div></section>
        )}
        {machines.length > 0 && (
          <section className="card"><h2>{t('Machines today')}</h2>
            {machines.map((l) => (
              <div key={l.uuid} className="pair"><span>{m.equipment.find((x) => x.id === l.equipment_id)?.name}</span>
                {Number(l.idle_hours) > 0 ? <b className="badge warn">{t('Idle')} {num(Number(l.idle_hours))} h</b> : <span className="muted">{num(Number(l.hours_worked) || 0)} h worked</span>}</div>
            ))}
          </section>
        )}
      </main>
    </>
  )
}
