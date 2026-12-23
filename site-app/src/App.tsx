import { useCallback, useEffect, useRef, useState } from 'react'
import { Briefcase, ClipboardCheck, FileText, HardHat, House, List, LogIn, LogOut, Menu } from 'lucide-react'
import { RpcError, rpc } from './api'
import { getLang, setLang, t } from './i18n'
import { Op, flushOutbox, opsFor } from './outbox'
import { compressPhoto } from './photo'
import { openApprovals } from './requests'
import {
  Draft, Line, Masters, RequestDraft, Section, draftKey, draftKeys, editDraft, getDraft, getMasters, getPref, isDirty, newDraft,
  putMasters, putPhoto, putPref, requestDrafts, uuid,
} from './store'
import { syncAll } from './sync'
import { SyncState } from './ui'
import { Home } from './engineer/Home'
import { Report } from './engineer/Report'
import { Request } from './engineer/Request'
import { Requests } from './engineer/Requests'
import { Expense } from './engineer/Expense'
import { More } from './engineer/More'
import { Approvals } from './manager/Approvals'
import { Crusher } from './crusher/Crusher'
import { StoreApp } from './StoreApp'
import { Desk } from './desk/Desk'

export const today = () => new Date().toLocaleDateString('en-CA') // YYYY-MM-DD in local time
const LOGIN_URL = '/web/login?redirect=/site'

const NEW_LINE: Record<Section, () => Line> = {
  work: () => ({ uuid: uuid(), boq_item_id: null, location_id: null, quantity: null, note: '' }),
  labour: () => ({ uuid: uuid(), trade: 'helper', headcount: 1, hours: null, ot_hours: null, gang: '', employee_id: null, boq_item_id: null, note: '' }),
  material: () => ({ uuid: uuid(), product_id: null, quantity: null, note: '' }),
  equipment: () => ({ uuid: uuid(), equipment_id: null, hours_worked: null, idle_hours: null, fuel_litres: null, note: '' }),
  delay: () => ({ uuid: uuid(), cause: null, hours: null, note: '' }),
}

export type Screen = 'home' | 'report' | 'request' | 'requests' | 'approvals' | 'expense' | 'more' | 'work'
export type Form = {
  change: (fn: (d: Draft) => void) => void
  addLine: (s: Section, values?: Partial<Line>) => void
  setField: (s: Section, lineId: string, field: string, value: string | number | null) => void
  removeLine: (s: Section, lineId: string) => void
  addPhotos: (files: FileList | null) => void
}
export type Ctx = {
  masters: Masters; projectId: number; date: string; draft?: Draft; form: Form; ops: Op[]; drafts: RequestDraft[]; sync: SyncState
  online: boolean; lastSync?: string; locked: boolean; officeState?: string
  go: (s: Screen, request?: RequestDraft) => void; request?: RequestDraft
  setProject: (id: number) => void; setDate: (iso: string) => void; syncNow: () => Promise<void>; reload: () => Promise<void>
}

const screenFromHash = () => (window.location.hash.slice(1).split('/')[0] || 'start') as Screen | 'start'

export function App() {
  const [masters, setMasters] = useState<Masters>()
  const [needLogin, setNeedLogin] = useState(false)
  const [saveError, setSaveError] = useState(false)
  const [online, setOnline] = useState(navigator.onLine)
  const [projectId, setProjectId] = useState<number>()
  const [date, setDate] = useState(today())
  const [draft, setDraft] = useState<Draft>()
  const [ops, setOps] = useState<Op[]>([])
  const [drafts, setDrafts] = useState<RequestDraft[]>([])
  const [unsent, setUnsent] = useState({ dirty: 0, failed: 0 })
  const [busy, setBusy] = useState(false)
  const [lastSync, setLastSync] = useState<string>()
  const [screen, setScreen] = useState<Screen | 'start'>(screenFromHash())
  const [request, setRequest] = useState<RequestDraft>()
  const [, redraw] = useState(0)
  const [store, setStore] = useState<boolean>() // undefined: decided by role

  const userId = masters?.user.id
  const currentKey = userId !== undefined && projectId !== undefined ? draftKey(userId, projectId, date) : undefined
  // Refs let async work check "is this still the day on screen?" and see the newest values.
  const draftRef = useRef<Draft>()
  const keyRef = useRef<string>()
  const pendingEdits = useRef(0)
  keyRef.current = currentKey

  const showDraft = (d: Draft) => {
    draftRef.current = d
    setDraft(d)
  }

  const refreshMasters = useCallback(async () => {
    try {
      const m: Masters = await rpc('/cm/api/v1/masters')
      await putMasters(m)
      setMasters(m)
      setNeedLogin(false)
      return true
    } catch (e) {
      if (e instanceof RpcError && e.sessionExpired) setNeedLogin(true)
      return false
    }
  }, [])

  /** Load the day on screen and the send queue from the phone; never replace what the user is typing. */
  const reload = useCallback(async () => {
    const key = keyRef.current
    if (!key || userId === undefined || projectId === undefined) return
    const [stored, queue, requests, keys] = await Promise.all([getDraft(key), opsFor(userId), requestDrafts(userId), draftKeys(userId)])
    const all = (await Promise.all(keys.map(getDraft))).filter((d): d is Draft => !!d)
    setOps(queue)
    setDrafts(requests)
    setUnsent({ dirty: all.filter(isDirty).length, failed: all.filter((d) => d.status === 'failed').length })
    if (key !== keyRef.current || pendingEdits.current > 0) return
    showDraft(stored ?? newDraft(userId, projectId, date)) // a new day is saved on its first edit
  }, [userId, projectId, date])
  const reloadRef = useRef(reload)
  reloadRef.current = reload

  /** Send everything, then read the server's answer. Runs on start, reconnect, return to the app, and a timer. */
  const syncNow = useCallback(async () => {
    if (!navigator.onLine || keyRef.current === undefined) return
    const user = Number(keyRef.current.split(':')[1])
    setBusy(true)
    try {
      await syncAll(user)
      await flushOutbox(user)
      if (await refreshMasters()) {
        const at = new Date().toISOString()
        setLastSync(at)
        putPref('last_sync', at)
      }
    } catch (e) {
      if (e instanceof RpcError && e.sessionExpired) setNeedLogin(true)
    } finally {
      setBusy(false)
      await reloadRef.current()
    }
  }, [refreshMasters])

  // Start-up: cached data first (works offline), then refresh from the server.
  useEffect(() => {
    ;(async () => {
      const [cached, project, lang, at] = await Promise.all([getMasters(), getPref<number>('project'), getPref<'en' | 'ne'>('lang'), getPref<string>('last_sync')])
      if (lang) setLang(lang)
      if (at) setLastSync(at)
      if (project) setProjectId(project)
      if (cached) setMasters(cached)
      if (navigator.onLine) await refreshMasters()
    })()
  }, [refreshMasters])

  useEffect(() => {
    if (masters && (projectId === undefined || !masters.projects.some((p) => p.id === projectId))) setProjectId(masters.projects[0]?.id)
  }, [masters, projectId])

  useEffect(() => {
    if (draftRef.current?.key !== currentKey) setDraft(undefined) // never show one day's form under another's header
    reload()
  }, [reload, currentKey])

  useEffect(() => {
    const goOnline = () => { setOnline(true); refresh() }
    const goOffline = () => setOnline(false)
    // Before the first login there is no day to send, but coming back from the login page must still load the projects.
    const refresh = () => { if (keyRef.current === undefined) { if (navigator.onLine) refreshMasters() } else syncNow() }
    const visible = () => { if (document.visibilityState === 'visible') refresh() }
    const restored = (e: PageTransitionEvent) => { if (e.persisted) refresh() } // Back button: the page returns as it was left
    const hash = () => setScreen(screenFromHash())
    window.addEventListener('online', goOnline)
    window.addEventListener('offline', goOffline)
    document.addEventListener('visibilitychange', visible)
    window.addEventListener('hashchange', hash)
    window.addEventListener('pageshow', restored)
    const timer = setInterval(refresh, 30_000)
    syncNow()
    return () => {
      window.removeEventListener('online', goOnline)
      window.removeEventListener('offline', goOffline)
      document.removeEventListener('visibilitychange', visible)
      window.removeEventListener('hashchange', hash)
      window.removeEventListener('pageshow', restored)
      clearInterval(timer)
    }
  }, [syncNow, refreshMasters, currentKey === undefined])

  /** Store an edit on the phone for `target`'s day; failures are shown, never swallowed. */
  const persist = (target: Draft, fn: (d: Draft) => void) => {
    pendingEdits.current += 1
    editDraft(target, fn)
      .then(() => setSaveError(false))
      .catch(() => setSaveError(true))
      .finally(() => (pendingEdits.current -= 1))
  }

  /** Apply a user edit to the day on screen: shown at once, stored atomically. */
  const change = (fn: (d: Draft) => void) => {
    const current = draftRef.current
    if (!current) return
    const next = structuredClone(current)
    fn(next)
    next.rev += 1
    showDraft(next)
    persist(current, fn)
  }

  // Lines are addressed by uuid, never by position, so a stale screen cannot hit the wrong line.
  // Edit functions run twice (screen copy + stored copy), so they must be deterministic: make the line once.
  const form: Form = {
    change,
    addLine: (s, values = {}) => {
      const line = { ...NEW_LINE[s](), ...values } as Line
      change((d) => void d[s].push({ ...line }))
    },
    setField: (s, lineId, field, value) => change((d) => {
      const line = d[s].find((l) => l.uuid === lineId)
      if (line) line[field] = value
    }),
    removeLine: (s, lineId) => change((d) => {
      const i = d[s].findIndex((l) => l.uuid === lineId)
      if (i < 0) return
      d.deleted.push(lineId)
      d[s].splice(i, 1)
    }),
    addPhotos: async (files) => {
      const target = draftRef.current // the day the photos were taken for, even if the user switches meanwhile
      if (!target) return
      for (const file of Array.from(files ?? [])) {
        const id = uuid()
        try {
          await putPhoto(id, await compressPhoto(file))
        } catch {
          setSaveError(true)
          continue
        }
        const add = (d: Draft) => void d.photos.push({ uuid: id, name: `photo-${d.date}-${d.photos.length + 1}.jpg`, uploaded: false })
        if (draftRef.current?.key === target.key) change(add)
        else persist(target, add)
      }
    },
  }

  const go = (next: Screen, req?: RequestDraft) => {
    setRequest(req)
    if (next === screen) setScreen(next)
    window.location.hash = next // so the phone's Back button works
    window.scrollTo(0, 0)
  }

  const desk = masters?.desk ?? []
  const deskFirst = !!masters?.user.desk_first && desk.length > 0 // office work: the work pages are this user's home
  const at: Screen = screen !== 'start' ? screen : deskFirst ? 'work' : 'home'
  const roles = masters?.user.roles ?? []
  const office = roles.includes('engineer') || roles.includes('manager')
  const queued = ops.filter((o) => o.status === 'pending').length
  const sync: SyncState = !online ? 'offline' : busy && (unsent.dirty || queued) ? 'syncing'
    : unsent.failed || ops.some((o) => o.status === 'needs_attention') ? 'attention' : unsent.dirty || queued ? 'waiting' : 'synced'
  const loginBanner = needLogin && (
    <div className="banner danger" role="alert"><span>Your login expired. Entries are safe on this phone.</span>
      <a className="btn small" href={LOGIN_URL}><LogIn size={18} aria-hidden /> {t('Log in')}</a></div>
  )

  // A crusher manager also holds the store role, but their work is the crusher, with or without a project or store.
  const crusher = !!masters?.crushers && !office
  if (masters && desk.length && at === 'work') {
    const site = office && projectId !== undefined
    const other: [Screen, string, typeof House][] = !deskFirst || site ? [['home', deskFirst ? 'Site' : 'Home', House]] : []
    if (site && roles.includes('manager')) other.push(['approvals', 'Approvals', ClipboardCheck])
    if (site) other.push(['more', 'More', Menu])
    return (
      <div className={`app ${other.length ? 'tabbed' : ''}`} lang={getLang()}>{loginBanner}
        <Desk groups={desk} title={masters.user.name} footer={<a className="btn secondary wide" href="/web/session/logout?redirect=/site"><LogOut size={20} aria-hidden /> {t('Log out')} {masters.user.name}</a>} />
        {other.length > 0 && <Tabs tabs={[['work', 'Work', Briefcase], ...other]} at="work" go={go} waiting={openApprovals(masters.approvals, ops).length} />}
      </div>
    )
  }

  if (masters && crusher && !store) {
    return (
      <div className="app" lang={getLang()}>{loginBanner}
        <Crusher masters={masters} day={today()} sync={sync} online={online} syncNow={projectId === undefined ? refreshMasters : syncNow}
          onStore={masters.stores?.length ? () => setStore(true) : undefined} onWork={desk.length ? () => go('work') : undefined} />
      </div>
    )
  }

  if (!masters || projectId === undefined) {
    return (
      <div className="app"><main><div className="card empty">
        <HardHat size={40} aria-hidden />
        {needLogin ? (
          <><p>Log in once to download your projects.</p><a className="btn primary" href={LOGIN_URL}><LogIn size={20} aria-hidden /> {t('Log in')}</a></>
        ) : masters ? <p>No projects are shared with you yet. Ask the office to add you.</p>
          : online ? <p>Loading your projects…</p> : <p>Connect to the internet once to download your projects. After that the app works offline.</p>}
      </div></main></div>
    )
  }

  // Storekeepers start on their own home (mockup M1). Engineers and managers with the role can switch from More.
  if (masters.user.can_store && (store ?? !office)) {
    return <StoreApp masters={masters} onMasters={setMasters} onWork={desk.length ? () => go('work') : undefined} otherLabel={crusher ? 'Crusher' : 'Daily site log'} openOther={() => { setStore(false); reload() }} />
  }

  const officeState = draft?.server_state ?? masters.logs.find((l) => l.project_id === projectId && l.date === date)?.state
  const ctx: Ctx = {
    masters, projectId, date, draft, form, ops, drafts, sync, online, lastSync, request, go, syncNow, reload, officeState,
    locked: !!draft && !isDirty(draft) && (officeState === 'submitted' || officeState === 'approved'),
    setProject: (id) => { setProjectId(id); putPref('project', id) }, setDate,
  }
  const manager = !!masters.user.roles?.includes('manager')
  const waiting = openApprovals(masters.approvals, ops).length
  const tabs: [Screen, string, typeof House][] = [['home', 'Home', House],
    manager ? ['approvals', 'Approvals', ClipboardCheck] : ['report', 'Report', FileText], ['requests', 'Requests', List], ...(desk.length ? [['work', 'Work', Briefcase] as [Screen, string, typeof House]] : []), ['more', 'More', Menu]]
  const tabbed = tabs.some(([s]) => s === at) && at !== 'report'

  return (
    <div className={`app ${tabbed ? 'tabbed' : ''}`} lang={getLang()}>
      {loginBanner}
      {saveError && <div className="banner danger" role="alert">Could not save on this phone (storage full?). Free some space and try again.</div>}
      {at === 'report' ? <Report {...ctx} /> : at === 'request' ? <Request {...ctx} key={request?.uuid ?? 'new'} />
        : at === 'expense' ? <Expense {...ctx} key={projectId} /> : at === 'requests' ? <Requests {...ctx} /> : at === 'approvals' ? <Approvals {...ctx} />
          : at === 'more' ? <More {...ctx} onStore={masters.user.can_store ? () => setStore(true) : undefined} onLanguage={(l) => { setLang(l); putPref('lang', l); redraw((n) => n + 1) }} /> : <Home {...ctx} />}
      {tabbed && (
        <Tabs tabs={tabs} at={at} go={go} waiting={waiting} />
      )}
    </div>
  )
}

function Tabs({ tabs, at, go, waiting }: { tabs: [Screen, string, typeof House][]; at: Screen; go: (s: Screen) => void; waiting: number }) {
  return (
    <nav className="tabs" aria-label="Main">
      {tabs.map(([s, text, Icon]) => (
        <button key={s} className={s === at ? 'on' : ''} aria-current={s === at ? 'page' : undefined} onClick={() => go(s)}>
          <Icon size={22} aria-hidden /><span>{t(text)}</span>{s === 'approvals' && waiting > 0 && <b className="dot" aria-label={`${waiting} waiting`}>{waiting}</b>}
        </button>
      ))}
    </nav>
  )
}
