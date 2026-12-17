import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Camera, Check, CloudOff, HardHat, LogIn, LogOut, Minus, Package, Plus, RefreshCw, Ruler, Send, Trash2,
  TriangleAlert, Truck, Users,
} from 'lucide-react'
import { RpcError, rpc } from './api'
import { compressPhoto } from './photo'
import {
  Draft, Line, Masters, Section, draftKey, editDraft, getDraft, getMasters, getPhoto, getPref, incompleteCount,
  isComplete, isDirty, newDraft, putMasters, putPhoto, putPref, uuid,
} from './store'
import { syncAll } from './sync'
import { MONTHS, monthLength, toAd, toBs } from './bs'
import { StoreApp } from './StoreApp'

const today = () => new Date().toLocaleDateString('en-CA') // YYYY-MM-DD in local time
const LOGIN_URL = '/web/login?redirect=/site'
const LOGOUT_URL = '/web/session/logout?redirect=/site'

const NEW_LINE: Record<Section, () => Line> = {
  work: () => ({ uuid: uuid(), boq_item_id: null, location_id: null, quantity: null, note: '' }),
  labour: () => ({ uuid: uuid(), trade: 'helper', headcount: 1, ot_hours: null, gang: '', note: '' }),
  material: () => ({ uuid: uuid(), product_id: null, quantity: null, note: '' }),
  equipment: () => ({ uuid: uuid(), equipment_id: null, hours_worked: null, idle_hours: null, fuel_litres: null, note: '' }),
  delay: () => ({ uuid: uuid(), cause: null, hours: null, note: '' }),
}

export function App() {
  const [masters, setMasters] = useState<Masters>()
  const [needLogin, setNeedLogin] = useState(false)
  const [saveError, setSaveError] = useState(false)
  const [online, setOnline] = useState(navigator.onLine)
  const [projectId, setProjectId] = useState<number>()
  const [date, setDate] = useState(today())
  const [draft, setDraft] = useState<Draft>()
  const [mode, setMode] = useState<'store' | 'log'>('store') // storekeepers start on Store home (mockup p1)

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
    } catch (e) {
      if (e instanceof RpcError && e.sessionExpired) setNeedLogin(true)
    }
  }, [])

  /** Load the day on screen from the phone; ignore the result if the user moved on or is still typing. */
  const reloadDraft = useCallback(async () => {
    const key = keyRef.current
    if (!key || userId === undefined || projectId === undefined) return
    const stored = await getDraft(key)
    if (key !== keyRef.current || pendingEdits.current > 0) return
    showDraft(stored ?? newDraft(userId, projectId, date)) // a new day is saved on its first edit
  }, [userId, projectId, date])
  const reloadRef = useRef(reloadDraft)
  reloadRef.current = reloadDraft

  const syncNow = useCallback(async () => {
    if (!navigator.onLine || keyRef.current === undefined) return
    const user = Number(keyRef.current.split(':')[1])
    await syncAll(user)
    await reloadRef.current()
  }, [])

  // Start-up: cached data first (works offline), then refresh from the server.
  useEffect(() => {
    ;(async () => {
      const cached = await getMasters()
      if (cached) setMasters(cached)
      const saved = await getPref<number>('project')
      if (saved) setProjectId(saved)
      if (navigator.onLine) await refreshMasters()
    })()
  }, [refreshMasters])

  useEffect(() => {
    if (masters && (projectId === undefined || !masters.projects.some((p) => p.id === projectId))) {
      setProjectId(masters.projects[0]?.id)
    }
  }, [masters, projectId])

  useEffect(() => {
    if (draftRef.current?.key !== currentKey) setDraft(undefined) // never show one day's form under another's header
    reloadDraft()
  }, [reloadDraft, currentKey])

  useEffect(() => {
    const goOnline = () => {
      setOnline(true)
      refreshMasters().then(syncNow)
    }
    const goOffline = () => setOnline(false)
    window.addEventListener('online', goOnline)
    window.addEventListener('offline', goOffline)
    const timer = setInterval(syncNow, 30_000)
    syncNow()
    return () => {
      window.removeEventListener('online', goOnline)
      window.removeEventListener('offline', goOffline)
      clearInterval(timer)
    }
  }, [refreshMasters, syncNow])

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
  const addLine = (s: Section) => {
    const line = NEW_LINE[s]()
    change((d) => void d[s].push({ ...line }))
  }
  const setField = (s: Section, lineId: string, field: string, value: string | number | null) =>
    change((d) => {
      const line = d[s].find((l) => l.uuid === lineId)
      if (line) line[field] = value
    })
  const removeLine = (s: Section, lineId: string) =>
    change((d) => {
      const i = d[s].findIndex((l) => l.uuid === lineId)
      if (i < 0) return
      d.deleted.push(lineId)
      d[s].splice(i, 1)
    })

  const addPhotos = async (files: FileList | null) => {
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
  }

  if (!masters) {
    return (
      <Shell>
        <div className="card empty">
          <HardHat size={40} aria-hidden />
          {needLogin ? (
            <>
              <p>Log in once to download your projects.</p>
              <a className="btn primary" href={LOGIN_URL}><LogIn size={20} aria-hidden /> Log in</a>
            </>
          ) : online ? <p>Loading your projects…</p> : <p>Connect to the internet once to download your projects. After that the app works offline.</p>}
        </div>
      </Shell>
    )
  }

  if (masters.user.can_store && mode === 'store') {
    return <StoreApp masters={masters} onMasters={setMasters} openLog={() => setMode('log')} />
  }

  const project = masters.projects.find((p) => p.id === projectId)
  const officeLog = masters.logs.find((l) => l.project_id === projectId && l.date === date)
  const serverState = draft?.server_state ?? officeLog?.state
  const locked = !!draft && !isDirty(draft) && (serverState === 'submitted' || serverState === 'approved')
  const incomplete = draft ? incompleteCount(draft) : 0
  const pick = <T extends { project_id: number }>(rows: T[]) => rows.filter((r) => r.project_id === projectId)
  const boq = pick(masters.boq_items)
  const locations = pick(masters.locations)

  const submit = () => {
    if (incomplete) return
    change((d) => void (d.submit = true))
    setTimeout(syncNow, 0)
  }

  return (
    <Shell
      user={masters.user.name}
      header={
        <>
          {masters.user.can_store && <button className="btn secondary" onClick={() => setMode('store')}>← Store</button>}
          <div className="row">
            <select aria-label="Project" value={projectId ?? ''} onChange={(e) => {
              setProjectId(Number(e.target.value))
              putPref('project', Number(e.target.value))
            }}>
              {masters.projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
            <input type="date" aria-label="Date" value={date} max={today()} onChange={(e) => setDate(e.target.value || today())} />
          </div>
          <BsPicker value={date} max={today()} onChange={setDate} />
          {draft && <SyncBadge draft={draft} online={online} incomplete={incomplete} onRetry={syncNow} />}
        </>
      }
    >
      {(needLogin || draft?.need_login) && (
        <div className="banner danger" role="alert">
          <span>Your login expired. Entries are safe on this phone.</span>
          <a className="btn small" href={LOGIN_URL}><LogIn size={18} aria-hidden /> Log in</a>
        </div>
      )}
      {saveError && <div className="banner danger" role="alert">Could not save on this phone (storage full?). Free some space and try again.</div>}
      {draft?.message && (
        <div className={`banner ${draft.status === 'failed' ? 'danger' : 'warn'}`} role={draft.status === 'failed' ? 'alert' : 'status'}>
          {draft.message}
        </div>
      )}
      {locked && <div className="banner ok" role="status"><Check size={18} aria-hidden /> This log is {serverState}. Changes are made in the office.</div>}
      {!project && <div className="card empty"><p>No projects are shared with you yet.</p></div>}

      {draft && project && (
        <fieldset disabled={locked}>
          <Card icon={<Ruler />} title="Work done" count={draft.work.length} onAdd={() => addLine('work')} addLabel="Add work">
            {draft.work.map((l, i) => {
              const item = boq.find((b) => b.id === l.boq_item_id)
              return (
                <LineBox key={l.uuid} label={`work line ${i + 1}`} incomplete={!isComplete('work', l)} onRemove={() => removeLine('work', l.uuid)}>
                  <Select label="BOQ item" value={l.boq_item_id} onChange={(v) => setField('work', l.uuid, 'boq_item_id', v)}
                    options={boq.map((b) => [b.id, `${b.code} · ${b.name}`])} />
                  <Select label="Location" value={l.location_id} onChange={(v) => setField('work', l.uuid, 'location_id', v)}
                    options={locations.map((x) => [x.id, x.name])} />
                  <Num label="Quantity" unit={item?.unit} value={l.quantity} onChange={(v) => setField('work', l.uuid, 'quantity', v)} />
                  {item?.photo_required && !draft.photos.length && (
                    <p className="hint warn"><Camera size={16} aria-hidden /> This item needs photos before submitting.</p>
                  )}
                </LineBox>
              )
            })}
          </Card>

          <Card icon={<Users />} title="Labour" count={draft.labour.reduce((n, l) => n + (Number(l.headcount) || 0), 0)}
            countLabel="workers" onAdd={() => addLine('labour')} addLabel="Add trade">
            {draft.labour.map((l, i) => (
              <LineBox key={l.uuid} label={`labour line ${i + 1}`} incomplete={!isComplete('labour', l)} onRemove={() => removeLine('labour', l.uuid)}>
                <Select label="Trade" value={l.trade} onChange={(v) => setField('labour', l.uuid, 'trade', v)} options={masters.trades} />
                <Stepper label="Workers" value={Number(l.headcount) || 0} onChange={(v) => setField('labour', l.uuid, 'headcount', v)} />
                <div className="row">
                  <Text label="Gang / Mistri" value={l.gang} onChange={(v) => setField('labour', l.uuid, 'gang', v)} />
                  <Num label="Overtime" unit="h" value={l.ot_hours} onChange={(v) => setField('labour', l.uuid, 'ot_hours', v)} />
                </div>
              </LineBox>
            ))}
          </Card>

          <Card icon={<Package />} title="Materials used" count={draft.material.length} onAdd={() => addLine('material')} addLabel="Add material">
            {draft.material.map((l, i) => (
              <LineBox key={l.uuid} label={`material line ${i + 1}`} incomplete={!isComplete('material', l)} onRemove={() => removeLine('material', l.uuid)}>
                <Select label="Material" value={l.product_id} onChange={(v) => setField('material', l.uuid, 'product_id', v)}
                  options={masters.products.map((p) => [p.id, p.name])} />
                <Num label="Quantity" unit={masters.products.find((p) => p.id === l.product_id)?.uom} value={l.quantity}
                  onChange={(v) => setField('material', l.uuid, 'quantity', v)} />
              </LineBox>
            ))}
          </Card>

          <Card icon={<Truck />} title="Equipment" count={draft.equipment.length} onAdd={() => addLine('equipment')} addLabel="Add equipment">
            {draft.equipment.map((l, i) => (
              <LineBox key={l.uuid} label={`equipment line ${i + 1}`} incomplete={!isComplete('equipment', l)} onRemove={() => removeLine('equipment', l.uuid)}>
                <Select label="Equipment" value={l.equipment_id} onChange={(v) => setField('equipment', l.uuid, 'equipment_id', v)}
                  options={masters.equipment.map((x) => [x.id, x.name])} />
                <div className="row three">
                  <Num label="Worked" unit="h" value={l.hours_worked} onChange={(v) => setField('equipment', l.uuid, 'hours_worked', v)} />
                  <Num label="Idle" unit="h" value={l.idle_hours} onChange={(v) => setField('equipment', l.uuid, 'idle_hours', v)} />
                  <Num label="Fuel" unit="L" value={l.fuel_litres} onChange={(v) => setField('equipment', l.uuid, 'fuel_litres', v)} />
                </div>
              </LineBox>
            ))}
          </Card>

          <Card icon={<TriangleAlert />} title="Delays" count={draft.delay.length} onAdd={() => addLine('delay')} addLabel="Add delay">
            {draft.delay.map((l, i) => (
              <LineBox key={l.uuid} label={`delay line ${i + 1}`} incomplete={!isComplete('delay', l)} onRemove={() => removeLine('delay', l.uuid)}>
                <Select label="Cause" value={l.cause} onChange={(v) => setField('delay', l.uuid, 'cause', v)} options={masters.delay_causes} />
                <Num label="Hours lost" unit="h" value={l.hours} onChange={(v) => setField('delay', l.uuid, 'hours', v)} />
                <Text label="What happened" value={l.note} onChange={(v) => setField('delay', l.uuid, 'note', v)} />
              </LineBox>
            ))}
          </Card>

          <Card icon={<Camera />} title="Photos" count={draft.photos.length}>
            <div className="photos">
              {draft.photos.map((p) => <Thumb key={p.uuid} id={p.uuid} uploaded={p.uploaded} />)}
            </div>
            <label className="btn secondary wide file-btn">
              <Camera size={20} aria-hidden /> Take or add photos
              <input className="visually-hidden" type="file" accept="image/*" capture="environment" multiple onChange={(e) => {
                addPhotos(e.target.files)
                e.target.value = ''
              }} />
            </label>
          </Card>

          <section className="card">
            <Text label="Remarks" multiline value={draft.remarks} onChange={(v) => change((d) => void (d.remarks = v))} />
          </section>
        </fieldset>
      )}

      {draft && project && !locked && (
        <footer className="actions">
          <button className="btn secondary" onClick={syncNow} disabled={!online}>
            <Send size={20} aria-hidden /> Send to office
          </button>
          {masters.user.can_submit && (
            <button className="btn primary" onClick={submit} disabled={incomplete > 0}
              title={incomplete ? 'Finish or remove the incomplete lines first' : undefined}>
              <Check size={20} aria-hidden /> Submit DPR
            </button>
          )}
        </footer>
      )}
    </Shell>
  )
}

function Shell({ header, user, children }: { header?: React.ReactNode; user?: string; children: React.ReactNode }) {
  return (
    <div className="app">
      <header className="top">
        <div className="brand-row">
          <h1 className="brand"><HardHat size={22} aria-hidden /> Site Log</h1>
          {user && (
            <a className="logout" href={LOGOUT_URL} aria-label={`Log out ${user}`}>
              <span>{user}</span> <LogOut size={18} aria-hidden />
            </a>
          )}
        </div>
        {header}
      </header>
      <main>{children}</main>
    </div>
  )
}

function SyncBadge({ draft, online, incomplete, onRetry }: {
  draft: Draft; online: boolean; incomplete: number; onRetry: () => void
}) {
  const dirty = isDirty(draft)
  const [cls, text] =
    draft.status === 'syncing' ? ['info', 'Syncing…']
      : draft.status === 'failed' ? ['danger', 'Not sent – tap to retry']
        : dirty ? ['warn', online ? 'Waiting to send' : 'Offline · will sync']
          : incomplete ? ['warn', `${incomplete} incomplete line${incomplete > 1 ? 's' : ''} – not sent`]
            : draft.server_id ? ['ok', `Synced · ${draft.server_state}`]
              : ['muted', 'Nothing entered yet']
  return (
    <button className={`badge ${cls}`} onClick={onRetry} aria-live="polite">
      {cls === 'ok' ? <Check size={16} aria-hidden /> : !online ? <CloudOff size={16} aria-hidden /> : <RefreshCw size={16} aria-hidden />}
      {text}
    </button>
  )
}

function Card(props: {
  icon: React.ReactNode; title: string; count: number; countLabel?: string; onAdd?: () => void; addLabel?: string
  children: React.ReactNode
}) {
  return (
    <section className="card">
      <h2>{props.icon}{props.title}{props.count > 0 && <span className="count">{props.count} {props.countLabel ?? ''}</span>}</h2>
      {props.children}
      {props.onAdd && (
        <button className="btn secondary wide" onClick={props.onAdd}><Plus size={20} aria-hidden /> {props.addLabel}</button>
      )}
    </section>
  )
}

function LineBox({ label, incomplete, onRemove, children }: {
  label: string; incomplete: boolean; onRemove: () => void; children: React.ReactNode
}) {
  return (
    <div className="line" role="group" aria-label={label}>
      {children}
      <div className="line-foot">
        {incomplete ? <span className="hint warn">Incomplete – not sent yet</span> : <span />}
        <button className="icon-btn" aria-label={`Remove ${label}`} onClick={onRemove}><Trash2 size={20} aria-hidden /></button>
      </div>
    </div>
  )
}

type Value = string | number | null | undefined

function Select({ label, value, options, onChange }: {
  label: string; value: Value; options: [string | number, string][]; onChange: (v: string | number | null) => void
}) {
  return (
    <label className="field">
      <span>{label}</span>
      <select value={value ?? ''} onChange={(e) => {
        const raw = e.target.value
        onChange(raw === '' ? null : typeof options[0]?.[0] === 'number' ? Number(raw) : raw)
      }}>
        <option value="">Choose…</option>
        {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
      </select>
    </label>
  )
}

function Num({ label, unit, value, onChange }: { label: string; unit?: string; value: Value; onChange: (v: number | null) => void }) {
  return (
    <label className="field">
      <span>{label}{unit ? ` (${unit})` : ''}</span>
      <input type="number" inputMode="decimal" min="0" step="any" value={value ?? ''}
        onChange={(e) => onChange(e.target.value === '' ? null : Number(e.target.value))} />
    </label>
  )
}

function Text({ label, value, multiline, onChange }: { label: string; value: Value; multiline?: boolean; onChange: (v: string) => void }) {
  return (
    <label className="field">
      <span>{label}</span>
      {multiline
        ? <textarea rows={3} value={value ?? ''} onChange={(e) => onChange(e.target.value)} />
        : <input value={value ?? ''} onChange={(e) => onChange(e.target.value)} />}
    </label>
  )
}

function Stepper({ label, value, onChange }: { label: string; value: number; onChange: (v: number) => void }) {
  return (
    <div className="field" role="group" aria-label={label}>
      <span aria-hidden>{label}</span>
      <div className="stepper">
        <button type="button" aria-label={`Fewer ${label.toLowerCase()}`} onClick={() => onChange(Math.max(1, value - 1))}><Minus size={22} /></button>
        <output aria-live="polite">{value}</output>
        <button type="button" aria-label={`More ${label.toLowerCase()}`} onClick={() => onChange(value + 1)}><Plus size={22} /></button>
      </div>
    </div>
  )
}

function Thumb({ id, uploaded }: { id: string; uploaded: boolean }) {
  const [url, setUrl] = useState<string>()
  useEffect(() => {
    let cancelled = false
    let objectUrl: string | undefined
    getPhoto(id).then((blob) => {
      if (!blob || cancelled) return
      objectUrl = URL.createObjectURL(blob)
      setUrl(objectUrl)
    })
    return () => {
      cancelled = true
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [id])
  return (
    <figure className="thumb">
      {url && <img src={url} alt="Site photo" />}
      <figcaption className={uploaded ? 'ok' : 'warn'}>{uploaded ? 'Sent' : 'On phone'}</figcaption>
    </figure>
  )
}

/** Pick the date the way site teams think: Bikram Sambat year / month / day. Kept in sync with the AD date. */
function BsPicker({ value, max, onChange }: { value: string; max: string; onChange: (iso: string) => void }) {
  const bs = toBs(value)
  const latest = toBs(max)
  if (!bs || !latest) return <p className="bs-na">BS date not available for this day</p>
  const pick = (year: number, month: number, day: number) => {
    const iso = toAd(year, month, Math.min(day, monthLength(year, month)))
    if (iso) onChange(iso > max ? max : iso) // no future site logs
  }
  const years = [latest.year - 1, latest.year]
  return (
    <div className="bs-row" role="group" aria-label="Date in Bikram Sambat (BS)">
      <span className="bs-tag" aria-hidden>BS</span>
      <select aria-label="BS day" value={bs.day} onChange={(e) => pick(bs.year, bs.month, Number(e.target.value))}>
        {Array.from({ length: monthLength(bs.year, bs.month) }, (_, i) => <option key={i} value={i + 1}>{i + 1}</option>)}
      </select>
      <select aria-label="BS month" value={bs.month} onChange={(e) => pick(bs.year, Number(e.target.value), bs.day)}>
        {MONTHS.map((name, i) => <option key={name} value={i + 1}>{name}</option>)}
      </select>
      <select aria-label="BS year" value={bs.year} onChange={(e) => pick(Number(e.target.value), bs.month, bs.day)}>
        {(years.includes(bs.year) ? years : [bs.year, ...years]).map((y) => <option key={y} value={y}>{y}</option>)}
      </select>
    </div>
  )
}
