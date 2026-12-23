import { Boxes, ChevronRight, LogOut, ReceiptText, RefreshCw } from 'lucide-react'
import { Ctx } from '../App'
import { getLang, t } from '../i18n'
import { Chips, Pill } from '../ui'

const HOWTO: [string, string[]][] = [
  ['Send the daily report', ['Tap Daily report and choose the weather.', 'Type what was done next to each planned item.', 'Add workers, machines and photos, then tap Send report.']],
  ['Ask for material', ['Tap Request material and choose the work item.', 'Add each material and how much you need.', 'Tap Send for approval. You see the answer under Requests.']],
  ['No signal?', ['Keep working. Everything is saved on this phone.', 'The label at the top says when it has been sent.', 'Do not clear the browser data while it says "will sync".']],
]

export function More(c: Ctx & { onLanguage: (l: 'en' | 'ne') => void; onStore?: () => void }) {
  const unsent = c.ops.length + (c.sync === 'synced' ? 0 : 1)
  return (
    <>
      <header className="home-head"><h1>{t('More')}</h1><Pill state={c.sync} onClick={c.syncNow} /></header>
      <main>
        <section className="card" aria-label={t('Settings')}><h2>{t('Settings')}</h2>
          <label className="field"><span>{t('Project')}</span>
            <select value={c.projectId} onChange={(e) => c.setProject(Number(e.target.value))}>{c.masters.projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
          <div className="field"><span>{t('Language')}</span><Chips label="Language" options={[['en', 'English'], ['ne', 'नेपाली']]} value={getLang()} onChange={c.onLanguage} /></div>
        </section>
        <section className="card" aria-label={t('Sending')}><h2>{t('Sending')}</h2><p className="hint">{c.lastSync ? `Last sent and updated: ${new Date(c.lastSync).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' })}` : 'Not updated yet on this phone.'}</p>
          <button className="btn primary wide" onClick={c.syncNow} disabled={!c.online}><RefreshCw size={20} aria-hidden /> {t('Send and update now')}</button></section>
        <section className="card rows" aria-label={t('More')}>
          <button className="desk-row" onClick={() => c.go('expense')}><ReceiptText size={20} aria-hidden /><span>{t('Enter a site expense')}</span><ChevronRight size={20} aria-hidden /></button>
          {c.onStore && <button className="desk-row" onClick={c.onStore}><Boxes size={20} aria-hidden /><span>{t('Open the store')}</span><ChevronRight size={20} aria-hidden /></button>}
        </section>
        <section className="card rows" aria-label={t('Help')}><h2>{t('Help')}</h2>
          {HOWTO.map(([title, steps]) => <details key={title}><summary className="desk-row"><span>{title}</span><ChevronRight size={20} aria-hidden /></summary><ol>{steps.map((s) => <li key={s}>{s}</li>)}</ol></details>)}
        </section>
        <a className="btn leave wide" href="/web/session/logout?redirect=/site" onClick={(e) => { if (unsent > 0 && !window.confirm('Some entries are not sent yet. They stay on this phone and are sent when you log in again. Log out?')) e.preventDefault() }}><LogOut size={20} aria-hidden /> {t('Log out')} {c.masters.user.name}</a>
      </main>
    </>
  )
}
