import { useState } from 'react'
import { TriangleAlert } from 'lucide-react'
import { Ctx } from '../App'
import { t } from '../i18n'
import { decide, openApprovals } from '../requests'
import { Approval } from '../store'
import { Pill } from '../ui'
import { num, shortDate } from '../engineer/logic'

const KIND = { requisition: 'Material request', purchase_order: 'Purchase order', bill: 'Vendor bill payment' }
const ROUTE: Record<string, string> = { purchase: 'Needs PO', crusher: 'From crusher', store: 'From store', mixed: 'Split' }
const rupees = (n: number) => `Rs ${Math.round(n).toLocaleString('en-IN')}`

/** Item, quantity, price and budget left on one card (PRD M04). Offline, a decision waits and the server checks it again. */
export function Approvals(c: Ctx) {
  const [rejecting, setRejecting] = useState<string>()
  const [reason, setReason] = useState('')
  const list = openApprovals(c.masters.approvals, c.ops)
  const answer = async (a: Approval, ok: boolean) => {
    await decide(c.masters.user.id, a, ok, reason)
    setRejecting(undefined)
    setReason('')
    await c.reload()
    c.syncNow()
  }
  return (
    <>
      <header className="home-head"><h1>{t('Approvals')}</h1><Pill state={c.sync} onClick={c.syncNow} /></header>
      <main>
        {!c.online && list.length > 0 && <p className="tip" role="note"><span>You are offline. Decisions are sent later, and the office checks them again when they arrive.</span></p>}
        {list.length === 0 && <p className="card empty">{t('Nothing is waiting for you.')}</p>}
        {list.map((a) => {
          const key = `${a.kind}:${a.id}`
          return (
            <section key={key} className="card approval" aria-label={a.title}>
              <div className="card-head"><small>{t(KIND[a.kind])} · {a.project}</small>{a.urgent && <b className="badge danger">{t('Urgent')}</b>}</div>
              <h2>{a.title}</h2>
              {a.lines.map((l, i) => <div key={i} className="pair"><span>{l.name}</span><span>{num(l.qty)} {l.unit}{l.price ? ` × ${num(l.price)}` : ''}{l.route ? ` · ${t(ROUTE[l.route])}` : ''}
                {l.price_jump && l.last_price ? <b className="badge warn">was {num(l.last_price)}</b> : null}</span></div>)}
              <div className="money"><div><small>{t(a.kind === 'requisition' ? 'Estimated cost' : 'Amount')}</small><strong>{a.amount ? rupees(a.amount) : t('No price yet')}</strong></div>
                {a.kind !== 'bill' && <div><small>{t('Budget left')}</small><strong className={(a.budget_left ?? 0) < 0 ? 'low' : ''}>{a.budget_left === null || a.budget_left === undefined ? t('Not set') : rupees(a.budget_left)}</strong></div>}
                {a.needed_by && <div><small>{t('Needed by')}</small><strong>{shortDate(a.needed_by)}</strong></div>}{!!a.quotes && <div><small>{t('Quotes')}</small><strong>{a.quotes}</strong></div>}</div>
              {a.note && <p className={a.blocked ? 'hint danger' : 'hint'}>{a.blocked && <TriangleAlert size={16} aria-hidden />} {a.note}</p>}
              {rejecting === key ? (
                <><label className="field"><span>{t('Why not?')}</span><input autoFocus value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Tell the site what to change" /></label>
                  <div className="row"><button className="btn secondary" onClick={() => setRejecting(undefined)}>{t('Cancel')}</button><button className="btn danger" disabled={!reason.trim()} onClick={() => answer(a, false)}>{t('Reject')}</button></div></>
              ) : a.blocked ? <p className="hint">Order, receipt and bill must match first. The office will correct it.</p> : (
                <div className="row">{a.kind === 'bill' ? <span /> : <button className="btn secondary" onClick={() => setRejecting(key)}>{t('Reject')}</button>}<button className="btn primary" onClick={() => answer(a, true)}>{t('Approve')}</button></div>
              )}
            </section>
          )
        })}
      </main>
    </>
  )
}
