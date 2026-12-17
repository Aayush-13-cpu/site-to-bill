import { LogOut } from 'lucide-react'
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
        <section className="card"><h2>{t('Project')}</h2>
          <select aria-label="Project" value={c.projectId} onChange={(e) => c.setProject(Number(e.target.value))}>{c.masters.projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></section>
        <button className="btn secondary wide" onClick={() => c.go('expense')}>{t('Enter a site expense')}</button>
        {c.onStore && <button className="btn secondary wide" onClick={c.onStore}>{t('Open the store')}</button>}
        <section className="card"><h2>{t('Language')}</h2><Chips label="Language" options={[['en', 'English'], ['ne', 'नेपाली']]} value={getLang()} onChange={c.onLanguage} /></section>
        <section className="card"><h2>{t('Sending')}</h2><p className="hint">{c.lastSync ? `Last sent and updated: ${new Date(c.lastSync).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' })}` : 'Not updated yet on this phone.'}</p>
          <button className="btn secondary wide" onClick={c.syncNow} disabled={!c.online}>{t('Send and update now')}</button></section>
        {HOWTO.map(([title, steps]) => <details key={title} className="card"><summary>{title}</summary><ol>{steps.map((s) => <li key={s}>{s}</li>)}</ol></details>)}
        <a className="btn secondary wide" href="/web/session/logout?redirect=/site" onClick={(e) => { if (unsent > 0 && !window.confirm('Some entries are not sent yet. They stay on this phone and are sent when you log in again. Log out?')) e.preventDefault() }}><LogOut size={20} aria-hidden /> {t('Log out')} {c.masters.user.name}</a>
      </main>
    </>
  )
}
