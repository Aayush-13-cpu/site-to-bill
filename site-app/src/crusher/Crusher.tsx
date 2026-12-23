import { Box, LogOut, Mountain, Truck } from 'lucide-react'
import { formatBs } from '../bs'
import { shortDate } from '../engineer/logic'
import { t } from '../i18n'
import type { Masters } from '../store'
import { Pill, SyncState } from '../ui'

const num = (v: number) => v.toLocaleString('en-IN', { maximumFractionDigits: 2 })

/** A crusher manager's home (M07). Production and loads are recorded on the work pages, which need a signal. */
export function Crusher({ masters: m, day, sync, online, syncNow, onStore, onWork }: {
  masters: Masters; day: string; sync: SyncState; online: boolean; syncNow: () => void; onStore?: () => void; onWork?: () => void
}) {
  const crushers = m.crushers ?? []
  return (
    <>
      <header className="home-head">
        <div><p>{t('Crusher manager')} · {shortDate(day)}</p><h1>{crushers.length === 1 ? crushers[0].name : t('Crusher')}</h1><p className="bs">{formatBs(day)} BS</p></div>
        <Pill state={sync} onClick={syncNow} />
      </header>
      <main>
        {!crushers.length && <div className="card empty"><Mountain size={40} aria-hidden /><p>No crusher is assigned to you yet. Ask the office to assign you, or add your crusher.</p></div>}
        {onWork && <button className="btn primary wide" onClick={onWork} disabled={!online}><Truck size={20} aria-hidden /> {t('Record production or a load')}</button>}
        {!online && <p className="hint">Recording needs a signal. The figures below are from the last update.</p>}
        {crushers.map((c) => (
          <section key={c.id} className="card" aria-label={c.name}>
            <h2>{c.name}</h2>
            {c.permit_days !== null && c.permit_days <= 30 && <p className="hint danger">{c.permit_days < 0 ? 'Permit expired' : `Permit ends in ${c.permit_days} days`}</p>}
            <div className="stats">
              <div><span>{t('In the yard')}</span><strong>{num(c.total)}</strong><small>{c.unit}</small></div>
              <div><span>{t('Made today')}</span><strong>{num(c.made_today)}</strong><small>{num(c.made_week)} in 7 days</small></div>
              <div><span>{t('Sent today')}</span><strong>{num(c.sent_today)}</strong><small>{c.trips_today} trips</small></div>
            </div>
            {c.stock.map((s) => <div key={s.id} className="pair"><span>{s.grade}</span><span>{num(s.qty)} {c.unit}</span></div>)}
            {c.to_collect_count > 0 && <div className="pair"><span>{t('To collect')} ({c.to_collect_count})</span><span>{m.currency} {num(c.to_collect)}</span></div>}
            {c.drafts > 0 && <p className="hint">{c.drafts} not confirmed yet</p>}
          </section>
        ))}
        {onStore && <button className="btn secondary wide" onClick={onStore}><Box size={20} aria-hidden /> {t('Open the store')}</button>}
        <a className="btn secondary wide" href="/web/session/logout?redirect=/site"><LogOut size={20} aria-hidden /> {t('Log out')} {m.user.name}</a>
      </main>
    </>
  )
}
