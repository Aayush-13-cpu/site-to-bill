// Storekeeper shell: Store home, Receive, Issue (Site app mockups.pdf pp. 1–3) and minimal Stock, Transfer, Count,
// Requests, More (no mockup; same components, PRD v2 DESIGN.md "Additional screens"). Works fully offline:
// every confirm writes an op to the IndexedDB outbox first (outbox.ts) and syncs when the network allows.
import { useCallback, useEffect, useRef, useState } from 'react'
import { Briefcase,
  ArrowDownToLine, ArrowLeftRight, ArrowUpFromLine, Box, Camera, Check, ChevronLeft, ClipboardCheck, CloudOff,
  House, List, LogIn, LogOut, Menu, Minus, Plus, RefreshCw, TriangleAlert,
} from 'lucide-react'
import { RpcError, rpc } from './api'
import { formatBs } from './bs'
import { getLang, setLang, t as tr } from './i18n'
import { Op, enqueue, flushOutbox, opsFor, outboxRemove, outboxRetry } from './outbox'
import { compressPhoto } from './photo'
import { Masters, OpenReceipt, delPhoto, getPhoto, getPref, putMasters, putPhoto, putPref, uuid } from './store'
import {
  AttentionRow, Plan, attentionRows, backoff, bumpFrequent, clearFormDraft, confirmReceipt, fmt, frequentProducts,
  getFormDraft, pendingDelta, pendingReceived, planFor, putFormDraft, serverStock, today, todayTotals,
} from './stores'
import { Chips } from './ui'

const LOGIN_URL = '/web/login?redirect=/site'
const LOGOUT_URL = '/web/session/logout?redirect=/site'
type Screen = 'home' | 'stock' | 'requests' | 'more' | 'receive' | 'issue' | 'transfer' | 'count'

export function StoreApp({ masters, onMasters, otherLabel, openOther, onWork }: {
  masters: Masters; onMasters: (m: Masters) => void; otherLabel: string; openOther: () => void; onWork?: () => void
}) {
  const uid = masters.user.id
  const [screen, setScreen] = useState<Screen>('home')
  const [ops, setOps] = useState<Op[]>([])
  const [online, setOnline] = useState(navigator.onLine)
  const [syncing, setSyncing] = useState(false)
  const [lastSync, setLastSync] = useState<number>()
  const [needLogin, setNeedLogin] = useState(false)
  const [notice, setNotice] = useState<string>()
  const [storeId, setStoreId] = useState<number>()
  const [, redraw] = useState(0)
  const failures = useRef(0)
  const timer = useRef<ReturnType<typeof setTimeout>>()
  const running = useRef(false)

  const stores = masters.stores ?? []
  const mySites = masters.user.site_ids ?? []
  const store = stores.find((s) => s.id === storeId) ?? stores.find((s) => mySites.includes(s.location_id)) ?? stores[0]

  const reloadOps = useCallback(async () => setOps(await opsFor(uid)), [uid])

  /** Push the outbox, then pull fresh figures. Single-flight; retries with bounded exponential backoff. */
  const sync = useCallback(async () => {
    clearTimeout(timer.current)
    if (running.current) return
    running.current = true
    let ok = false
    if (navigator.onLine) {
      setSyncing(true)
      try {
        await flushOutbox(uid)
        const fresh: Masters = await rpc('/cm/api/v1/masters')
        await putMasters(fresh)
        onMasters(fresh)
        const now = Date.now()
        await putPref(`lastSync:${uid}`, now)
        setLastSync(now)
        setNeedLogin(false)
        ok = true
      } catch (e) {
        if (e instanceof RpcError && e.sessionExpired) setNeedLogin(true)
      }
      setSyncing(false)
    }
    // Offline is not a failure: wait for the online event (or the next 30 s tick) instead of backing off.
    if (ok || !navigator.onLine) failures.current = 0
    else failures.current += 1
    await reloadOps()
    running.current = false
    timer.current = setTimeout(sync, backoff(failures.current))
  }, [uid, onMasters, reloadOps])

  useEffect(() => {
    getPref<number>(`lastSync:${uid}`).then(setLastSync)
    getPref<number>(`store:${uid}`).then((id) => id && setStoreId(id))
    reloadOps()
    const up = () => { setOnline(true); failures.current = 0; sync() }
    const down = () => setOnline(false)
    const visible = () => document.visibilityState === 'visible' && sync() // app foreground
    window.addEventListener('online', up)
    window.addEventListener('offline', down)
    document.addEventListener('visibilitychange', visible)
    sync()
    return () => {
      clearTimeout(timer.current)
      window.removeEventListener('online', up)
      window.removeEventListener('offline', down)
      document.removeEventListener('visibilitychange', visible)
    }
  }, [uid, sync, reloadOps])

  /** After a durable local save: show it, go home, try to send. */
  const saved = async (text: string) => {
    setNotice(text)
    setScreen('home')
    await reloadOps()
    sync()
  }

  if (!store) {
    return (
      <div className="app"><main><div className="card empty"><Box size={40} aria-hidden />
        <p>No store is set up for your projects yet. The office links a store to your site in Inventory → Warehouses.</p>
        <button className="btn secondary" onClick={openOther}>{tr(otherLabel)}</button></div></main></div>
    )
  }
  const pending = ops.filter((o) => o.status === 'pending')
  const attention = ops.filter((o) => o.status === 'needs_attention')
  const pill = <SyncPill online={online} syncing={syncing} pending={pending.length} attention={attention.length} onTap={sync} />
  const ctx: Ctx = { m: masters, ops: pending, uid, storeId: store.id, storeName: store.name, saved }
  const back = () => setScreen('home')

  return (
    <div className="app store" lang={getLang()}>
      {needLogin && (
        <div className="banner danger" role="alert">
          <span>Your login expired. Entries are safe on this phone.</span>
          <a className="btn small" href={LOGIN_URL}><LogIn size={18} aria-hidden /> {tr('Log in')}</a>
        </div>
      )}
      {screen === 'home' && (
        <Home ctx={ctx} pill={pill} lastSync={lastSync} notice={notice} clearNotice={() => setNotice(undefined)}
          rows={attentionRows(masters, ops, store.id)} go={setScreen}
          retry={async (op) => { await outboxRetry(op); await reloadOps(); sync() }}
          discard={async (op) => {
            if (!confirm('Discard this entry? It will not reach the office.')) return
            await outboxRemove(op.op_id)
            await reloadOps()
          }} />
      )}
      {screen === 'receive' && <Receive ctx={ctx} pill={pill} back={back} />}
      {screen === 'issue' && <Issue ctx={ctx} pill={pill} back={back} />}
      {screen === 'transfer' && <Transfer ctx={ctx} pill={pill} back={back} />}
      {screen === 'count' && <Count ctx={ctx} pill={pill} back={back} />}
      {screen === 'stock' && <Stock ctx={ctx} pill={pill} />}
      {screen === 'requests' && <Requests ctx={ctx} pill={pill} />}
      {screen === 'more' && (
        <section>
          <Top title="More" pill={pill} />
          <main>
            <div className="card">
              {stores.length > 1 && (
                <label className="field"><span>{tr('Store')}</span>
                  <select value={store.id} onChange={(e) => { setStoreId(Number(e.target.value)); putPref(`store:${uid}`, Number(e.target.value)) }}>
                    {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                </label>
              )}
              <div className="field"><span>{tr('Language')}</span><Chips label="Language" options={[['en', 'English'], ['ne', 'नेपाली']]} value={getLang()} onChange={(l) => { setLang(l); putPref('lang', l); redraw((n) => n + 1) }} /></div>
              <p className="muted">Last successful sync: {lastSync ? new Date(lastSync).toLocaleString() : 'not yet'}.
                {' '}{pending.length} waiting to send, {attention.length} need attention.</p>
              <button className="btn secondary wide" onClick={sync} disabled={!online}><RefreshCw size={20} aria-hidden /> {tr('Sync now')}</button>
              {onWork && <button className="btn secondary wide" onClick={onWork}><Briefcase size={20} aria-hidden /> {tr('Work')}</button>}
              <button className="btn secondary wide" onClick={openOther}><ClipboardCheck size={20} aria-hidden /> {tr(otherLabel)}</button>
              <a className="btn secondary wide" href={LOGOUT_URL}><LogOut size={20} aria-hidden /> {tr('Log out')} {masters.user.name}</a>
              <p className="muted">Logging out keeps entries that are not sent yet on this phone.</p>
            </div>
          </main>
        </section>
      )}
      {['home', 'stock', 'requests', 'more'].includes(screen) && (
        <nav className="bottom-nav" aria-label="Main">
          {([['home', 'Home', House], ['stock', 'Stock', Box], ['requests', 'Requests', List], ['more', 'More', Menu]] as const).map(([id, label, Icon]) => (
            <button key={id} className={screen === id ? 'active' : ''} aria-current={screen === id ? 'page' : undefined} onClick={() => setScreen(id)}>
              <Icon size={22} aria-hidden /><span>{tr(label)}</span>
            </button>
          ))}
        </nav>
      )}
    </div>
  )
}

type Ctx = { m: Masters; ops: Op[]; uid: number; storeId: number; storeName: string; saved: (text: string) => Promise<void> }

function SyncPill({ online, syncing, pending, attention, onTap }: { online: boolean; syncing: boolean; pending: number; attention: number; onTap: () => void }) {
  const [cls, text] = attention ? ['danger', 'Needs attention']
    : !online ? ['warn', 'Offline · will sync']
      : syncing && pending ? ['info', 'Syncing…']
        : pending ? ['warn', 'Waiting to sync'] : ['ok', 'Synced']
  return (
    <button className={`pill ${cls}`} onClick={onTap} aria-live="polite">
      {cls === 'ok' ? null : !online ? <CloudOff size={14} aria-hidden /> : cls === 'danger' ? <TriangleAlert size={14} aria-hidden /> : <RefreshCw size={14} aria-hidden />}
      {tr(text)}
    </button>
  )
}

function Top({ title, pill, back }: { title: string; pill: React.ReactNode; back?: () => void }) {
  return (
    <header className="sub-top">
      {back && <button className="icon-btn ink" aria-label="Back" onClick={back}><ChevronLeft size={26} /></button>}
      <h1>{tr(title)}</h1>
      {pill}
    </header>
  )
}

function Home({ ctx, pill, lastSync, notice, clearNotice, rows, go, retry, discard }: {
  ctx: Ctx; pill: React.ReactNode; lastSync?: number; notice?: string; clearNotice: () => void; rows: AttentionRow[]
  go: (s: Screen) => void; retry: (op: Op) => void; discard: (op: Op) => void
}) {
  const { m, ops, storeId } = ctx
  const store = m.stores!.find((s) => s.id === storeId)!
  const project = m.projects.find((p) => p.id === store.project_id)?.name
  const site = m.locations.find((l) => l.id === store.location_id)?.name
  const t = todayTotals(m, ops, storeId)
  const now = new Date()
  const day = now.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' }).replace(',', '')
  return (
    <section>
      <header className="home-top">
        <div>
          <p className="eyebrow">{tr('Store')} · {day} <span className="bs">({formatBs(today())} BS)</span></p>
          <h1>{[project, site].filter(Boolean).join(', ')}</h1>
        </div>
        {pill}
      </header>
      <main>
        {notice && <div className="banner ok" role="status" onClick={clearNotice}><Check size={18} aria-hidden /> {notice}</div>}
        <div className="tiles">
          <button className="tile accent" onClick={() => go('receive')}>
            <ArrowDownToLine size={28} aria-hidden /><span><b>Receive material</b><small lang="ne">सामग्री प्राप्त</small></span>
          </button>
          <button className="tile dark" onClick={() => go('issue')}>
            <ArrowUpFromLine size={28} aria-hidden /><span><b>Issue material</b><small lang="ne">सामग्री निकासी</small></span>
          </button>
        </div>
        <div className="mini-tiles">
          <button onClick={() => go('stock')}><Box size={20} aria-hidden /> {tr('Stock')}</button>
          <button onClick={() => go('transfer')}><ArrowLeftRight size={20} aria-hidden /> {tr('Transfer')}</button>
          <button onClick={() => go('count')}><ClipboardCheck size={20} aria-hidden /> {tr('Count')}</button>
        </div>
        <div className="card today">
          <div><strong>{t.received}</strong><span>{tr('Received today')}</span>{t.waitingIn > 0 && <em>+{t.waitingIn} waiting to sync</em>}</div>
          <div><strong>{t.issued}</strong><span>{tr('Issued today')}</span>{t.waitingOut > 0 && <em>+{t.waitingOut} waiting to sync</em>}</div>
        </div>
        <h2 className="section-title">{tr('Needs attention')}</h2>
        {!rows.length && <p className="muted">{tr('Nothing needs attention.')}</p>}
        {rows.map((r) => (
          <div key={r.key} className="attention">
            <div>
              <b>{r.title}</b>
              <span>{r.detail}</span>
              {r.op && (
                <div className="row-actions">
                  <button className="btn secondary" onClick={() => retry(r.op!)}>{tr('Send again')}</button>
                  <button className="btn secondary" onClick={() => discard(r.op!)}>{tr('Discard')}</button>
                </div>
              )}
            </div>
            <span className={`chip ${r.tone}`}>{tr(r.chip)}</span>
          </div>
        ))}
        <p className="muted small">Last successful sync: {lastSync ? new Date(lastSync).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : 'not yet'}</p>
      </main>
    </section>
  )
}

function QtyStepper({ value, unit, onChange, label }: { value: number; unit: string; onChange: (v: number) => void; label: string }) {
  return (
    <div className="qty" role="group" aria-label={label}>
      <button type="button" aria-label={`Less ${label.toLowerCase()}`} onClick={() => onChange(Math.max(0, value - 1))}><Minus size={24} /></button>
      <label><input type="number" inputMode="decimal" min="0" step="any" aria-label={label} value={value || ''}
        onChange={(e) => onChange(Math.max(0, Number(e.target.value) || 0))} /><span>{unit}</span></label>
      <button type="button" aria-label={`More ${label.toLowerCase()}`} onClick={() => onChange(value + 1)}><Plus size={24} /></button>
    </div>
  )
}

type ReceiveForm = { receipt_line_id?: number; quantity: number; vehicle: string; challan: string; condition: 'good' | 'damaged' | 'short'; note: string; photo?: string }

function Receive({ ctx, pill, back }: { ctx: Ctx; pill: React.ReactNode; back: () => void }) {
  const { m, ops, uid, storeId } = ctx
  const [f, setF] = useState<ReceiveForm>({ quantity: 0, vehicle: '', challan: '', condition: 'good', note: '' })
  const [error, setError] = useState<string>()
  const [photoUrl, setPhotoUrl] = useState<string>()
  const lines = (m.open_receipts ?? []).filter((r) => r.store_id === storeId && r.remaining - pendingReceived(ops, r.id) > 0)
  const line = lines.find((r) => r.id === f.receipt_line_id)
  const product = m.products.find((p) => p.id === line?.product_id)
  const unit = product?.uom ?? ''
  const open = line ? line.remaining - pendingReceived(ops, line.id) : 0
  const pick = (r: OpenReceipt | undefined, base = f) => setF({ ...base, receipt_line_id: r?.id, quantity: r ? r.remaining - pendingReceived(ops, r.id) : 0 })

  useEffect(() => { getFormDraft<ReceiveForm>(uid, 'receive').then((d) => d && setF(d)) }, [uid])
  useEffect(() => {
    let url: string | undefined
    if (f.photo) getPhoto(f.photo).then((b) => b && setPhotoUrl((url = URL.createObjectURL(b))))
    else setPhotoUrl(undefined)
    return () => { if (url) URL.revokeObjectURL(url) }
  }, [f.photo])

  const takePhoto = async (file?: File) => {
    if (!file) return
    try {
      const id = uuid()
      await putPhoto(id, await compressPhoto(file))
      setF((x) => ({ ...x, photo: id }))
    } catch { setError('Could not save the photo on this phone (storage full?).') }
  }
  const confirmIt = async () => {
    if (!line || !(f.quantity > 0)) return
    try {
      const photo = f.photo ? await getPhoto(f.photo) : undefined
      await confirmReceipt(uid, { store_id: storeId, receipt_line_id: line.id, quantity: f.quantity, vehicle: f.vehicle.trim(),
        challan: f.challan.trim(), condition: f.condition, note: f.note.trim() }, photo)
      if (f.photo) await delPhoto(f.photo)
      await clearFormDraft(uid, 'receive')
      ctx.saved(`Receipt saved on phone: ${fmt(f.quantity)} ${unit} ${product?.name ?? ''}`)
    } catch { setError('Could not save on this phone (storage full?). Nothing was recorded.') }
  }
  const saveDraft = async () => {
    try {
      await putFormDraft(uid, 'receive', f)
      ctx.saved('Draft kept on this phone. It is not sent until you confirm.')
    } catch { setError('Could not save the draft on this phone.') }
  }

  return (
    <section>
      <Top title="Receive material" pill={pill} back={back} />
      <main className="form">
        {error && <div className="banner danger" role="alert">{error}</div>}
        <label className="field"><span>{tr('Purchase order')}</span>
          <select value={f.receipt_line_id ?? ''} onChange={(e) => pick(lines.find((r) => r.id === Number(e.target.value)))}>
            <option value="">{lines.length ? tr('Choose…') : 'No open purchase orders for this store'}</option>
            {lines.map((r) => <option key={r.id} value={r.id}>{r.reference} · {m.products.find((p) => p.id === r.product_id)?.name}</option>)}
          </select>
        </label>
        <div className="field"><span>{tr('Received today')}</span>
          <QtyStepper label="Quantity received" value={f.quantity} unit={unit} onChange={(quantity) => setF({ ...f, quantity })} /></div>
        {line && (
          <div className="info">
            <span>Ordered {fmt(line.ordered)} {unit}{line.vendor ? ` from ${line.vendor}` : ''}</span>
            {open - f.quantity >= 0
              ? <b>Balance after this receipt: {fmt(open - f.quantity)} {unit}</b>
              : <b className="red">{fmt(f.quantity - open)} {unit} more than ordered — the office will check</b>}
          </div>
        )}
        <div className="row">
          <label className="field"><span>{tr('Vehicle no.')}</span><input value={f.vehicle} onChange={(e) => setF({ ...f, vehicle: e.target.value })} /></label>
          <label className="field"><span>{tr('Challan no.')}</span><input value={f.challan} onChange={(e) => setF({ ...f, challan: e.target.value })} /></label>
        </div>
        <div className="field"><span>{tr('Condition')}</span>
          <div className="chips" role="radiogroup" aria-label="Condition">
            {(['good', 'damaged', 'short'] as const).map((c) => (
              <button key={c} role="radio" aria-checked={f.condition === c} className={`chip-btn ${f.condition === c ? 'on' : ''}`}
                onClick={() => setF({ ...f, condition: c })}>{tr(c[0].toUpperCase() + c.slice(1))}</button>
            ))}
          </div>
          {f.condition !== 'good' && <p className="hint warn">The office decides what to do with {f.condition} material.</p>}
        </div>
        <label className="dashed">
          {photoUrl ? <img src={photoUrl} alt="Challan photo" /> : <Camera size={20} aria-hidden />}
          {tr(photoUrl ? 'Retake photo of challan' : 'Take photo of challan')}
          <input className="visually-hidden" type="file" accept="image/*" capture="environment"
            onChange={(e) => { takePhoto(e.target.files?.[0]); e.target.value = '' }} />
        </label>
        <label className="field"><span>{tr('Note (optional)')}</span>
          <input placeholder="Anything the office should know" value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></label>
      </main>
      <footer className="actions stack">
        <button className="btn primary" disabled={!line || !(f.quantity > 0)} onClick={confirmIt}>{tr('Confirm receipt')}</button>
        <button className="btn link" onClick={saveDraft}>{tr('Save as draft')}</button>
      </footer>
    </section>
  )
}

function PlanCard({ plan, left, unit }: { plan: Plan; left: number; unit: string }) {
  if (plan.status === 'no_plan')
    return <div className="plan grey"><b>{tr('No plan')}</b><span>No material recipe is set for this work item.</span><span>{tr('Left in store after this')}: {fmt(left)} {unit}</span></div>
  return (
    <div className={`plan ${plan.status === 'within' ? 'green' : 'red'}`}>
      <b>{tr(plan.status === 'within' ? 'Within plan' : 'Exceeds plan')}</b>
      <span>{tr('BOQ allowance')}: {fmt(plan.allowance)} {unit}</span>
      <span>{tr('Issued so far')}: {fmt(plan.issued_before)} {unit} · {tr('after this')}: {fmt(plan.issued_after)} {unit}</span>
      <span>{tr('Left in store after this')}: {fmt(left)} {unit}</span>
    </div>
  )
}

type IssueForm = { product_id?: number; boq_item_id?: number; quantity: number; recipient: string }

function Issue({ ctx, pill, back }: { ctx: Ctx; pill: React.ReactNode; back: () => void }) {
  const { m, ops, uid, storeId, storeName } = ctx
  const [f, setF] = useState<IssueForm>({ quantity: 0, recipient: '' })
  const [frequent, setFrequent] = useState<number[]>([])
  const [recipients, setRecipients] = useState<string[]>([])
  const [error, setError] = useState<string>()
  const store = m.stores!.find((s) => s.id === storeId)!
  useEffect(() => {
    frequentProducts(m, uid, storeId).then(setFrequent)
    getPref<string[]>(`recipients:${uid}`).then((r) => setRecipients(r ?? []))
    getPref<number>(`lastItem:${uid}`).then((id) => id && setF((x) => ({ ...x, boq_item_id: x.boq_item_id ?? id })))
  }, [m, uid, storeId])
  const product = m.products.find((p) => p.id === f.product_id)
  const unit = product?.uom ?? ''
  const avail = product ? serverStock(m, storeId, product.id) + pendingDelta(m, ops, storeId, product.id) : 0
  const items = m.boq_items.filter((b) => b.project_id === store.project_id)
  const item = items.find((b) => b.id === f.boq_item_id)
  const code = m.cost_codes?.find((c) => c.id === item?.cost_code_id)
  const plan = product && item ? planFor(m, ops, item.id, product.id, f.quantity) : undefined
  const tooMuch = f.quantity > avail + 1e-9
  const stocked = (m.stock ?? []).filter((s) => s.store_id === storeId).map((s) => s.product_id)

  const confirmIt = async () => {
    if (!product || !item || !(f.quantity > 0) || tooMuch) return
    try {
      await enqueue(uid, 'stock.issue', { uuid: uuid(), store_id: storeId, product_id: product.id, boq_item_id: item.id,
        quantity: f.quantity, recipient: f.recipient.trim(), note: '' })
      await bumpFrequent(uid, product.id)
      await putPref(`lastItem:${uid}`, item.id)
      if (f.recipient.trim()) await putPref(`recipients:${uid}`, [f.recipient.trim(), ...recipients.filter((r) => r !== f.recipient.trim())].slice(0, 10))
      ctx.saved(`Issue saved on phone: ${fmt(f.quantity)} ${unit} ${product.name}`)
    } catch { setError('Could not save on this phone (storage full?). Nothing was recorded.') }
  }

  return (
    <section>
      <Top title="Issue material" pill={pill} back={back} />
      <main className="form">
        {error && <div className="banner danger" role="alert">{error}</div>}
        <div className="field"><span>{tr('Frequent items')}</span>
          <div className="chips">
            {frequent.map((id) => (
              <button key={id} className={`chip-btn ${f.product_id === id ? 'on' : ''}`} aria-pressed={f.product_id === id}
                onClick={() => setF({ ...f, product_id: id })}>{m.products.find((p) => p.id === id)?.name}</button>
            ))}
          </div>
          <select aria-label="Other material" value={f.product_id && !frequent.includes(f.product_id) ? f.product_id : ''}
            onChange={(e) => setF({ ...f, product_id: Number(e.target.value) || undefined })}>
            <option value="">{tr('Other material…')}</option>
            {m.products.filter((p) => stocked.includes(p.id)).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </div>
        {product && (
          <div className="info big"><b>{product.name}</b><span>{tr('In stock')}: {fmt(avail)} {unit} · {storeName}
            {pendingDelta(m, ops, storeId, product.id) !== 0 && ' (incl. entries waiting to sync)'}</span></div>
        )}
        <label className="field"><span>{tr('Issue to work item')}</span>
          <select value={f.boq_item_id ?? ''} onChange={(e) => setF({ ...f, boq_item_id: Number(e.target.value) || undefined })}>
            <option value="">{tr('Choose…')}</option>
            {items.map((b) => <option key={b.id} value={b.id}>{b.code} · {b.name}</option>)}
          </select>
          {item && <small className="muted">{code ? `Cost code ${code.code}, filled in automatically` : 'This work item has no cost code yet'}</small>}
        </label>
        <div className="field"><span>{tr('Quantity issued')}</span>
          <QtyStepper label="Quantity issued" value={f.quantity} unit={unit} onChange={(quantity) => setF({ ...f, quantity })} /></div>
        {tooMuch && product && <p className="hint danger">Only {fmt(avail)} {unit} in store.</p>}
        {plan && <PlanCard plan={plan} left={avail - f.quantity} unit={unit} />}
        <label className="field"><span>{tr('Received by')}</span>
          <input list="recipients" placeholder="Foreman or gang" value={f.recipient} onChange={(e) => setF({ ...f, recipient: e.target.value })} />
          <datalist id="recipients">{recipients.map((r) => <option key={r} value={r} />)}</datalist>
        </label>
      </main>
      <footer className="actions stack">
        <button className="btn primary" disabled={!product || !item || !(f.quantity > 0) || tooMuch} onClick={confirmIt}>{tr('Confirm issue')}</button>
        <button className="btn link" onClick={back}>{tr('Cancel')}</button>
      </footer>
    </section>
  )
}

function Stock({ ctx, pill }: { ctx: Ctx; pill: React.ReactNode }) {
  const { m, ops, storeId, storeName } = ctx
  const ids = new Set([...(m.stock ?? []).filter((s) => s.store_id === storeId).map((s) => s.product_id),
    ...m.products.filter((p) => pendingDelta(m, ops, storeId, p.id) !== 0).map((p) => p.id)])
  return (
    <section>
      <Top title={`${tr('Stock')} · ${storeName}`} pill={pill} />
      <main>
        {!ids.size && <div className="card empty"><p>No stock recorded in this store yet.</p></div>}
        {[...ids].map((id) => {
          const p = m.products.find((x) => x.id === id)
          const delta = pendingDelta(m, ops, storeId, id)
          return (
            <div key={id} className="attention">
              <div><b>{p?.name}</b>{delta !== 0 && <span>{delta > 0 ? '+' : ''}{fmt(delta)} {p?.uom} waiting to sync</span>}</div>
              <b className="num">{fmt(serverStock(m, storeId, id))} {p?.uom}</b>
            </div>
          )
        })}
      </main>
    </section>
  )
}

function Requests({ ctx, pill }: { ctx: Ctx; pill: React.ReactNode }) {
  const rows = attentionRows(ctx.m, [], ctx.storeId).filter((r) => r.chip === 'Ready')
  return (
    <section>
      <Top title="Requests" pill={pill} />
      <main>
        {!rows.length && <div className="card empty"><p>No approved requests to issue. Approved material requests for this store appear here.</p></div>}
        {rows.map((r) => <div key={r.key} className="attention"><div><b>{r.title}</b><span>{r.detail}</span></div><span className="chip green">{tr('Ready')}</span></div>)}
      </main>
    </section>
  )
}

function Transfer({ ctx, pill, back }: { ctx: Ctx; pill: React.ReactNode; back: () => void }) {
  const { m, ops, uid, storeId } = ctx
  const [to, setTo] = useState<number>()
  const [productId, setProductId] = useState<number>()
  const [qty, setQty] = useState(0)
  const [got, setGot] = useState<Record<string, number>>({})
  const [error, setError] = useState<string>()
  const product = m.products.find((p) => p.id === productId)
  const avail = productId ? serverStock(m, storeId, productId) + pendingDelta(m, ops, storeId, productId) : 0
  const queuedReceive = new Set(ops.filter((o) => o.action === 'stock.transfer').map((o) => (o.payload as { dispatch_uuid?: string }).dispatch_uuid))
  const arriving = (m.in_transit ?? []).filter((t) => t.to_store_id === storeId && !queuedReceive.has(t.uuid))
  const stocked = (m.stock ?? []).filter((s) => s.store_id === storeId).map((s) => s.product_id)
  const save = async (payload: object, text: string) => {
    try {
      await enqueue(uid, 'stock.transfer', { uuid: uuid(), note: '', ...payload })
      ctx.saved(text)
    } catch { setError('Could not save on this phone (storage full?). Nothing was recorded.') }
  }
  return (
    <section>
      <Top title="Transfer" pill={pill} back={back} />
      <main className="form">
        {error && <div className="banner danger" role="alert">{error}</div>}
        <h2 className="section-title">{tr('Arriving here')}</h2>
        {!arriving.length && <p className="muted">Nothing on the way to this store.</p>}
        {arriving.map((t) => {
          const p = m.products.find((x) => x.id === t.product_id)
          const q = got[t.uuid] ?? t.quantity
          return (
            <div key={t.uuid} className="card">
              <b>{p?.name} · {fmt(t.quantity)} {p?.uom}</b>
              <span className="muted">From {m.stores?.find((s) => s.id === t.from_store_id)?.name ?? 'another store'}, sent {t.date}</span>
              <QtyStepper label="Quantity received" value={q} unit={p?.uom ?? ''} onChange={(v) => setGot({ ...got, [t.uuid]: v })} />
              <button className="btn primary" disabled={!(q > 0) || q > t.quantity}
                onClick={() => save({ step: 'receive', dispatch_uuid: t.uuid, quantity: q }, `Transfer received on phone: ${fmt(q)} ${p?.uom}`)}>{tr('Confirm received')}</button>
            </div>
          )
        })}
        <h2 className="section-title">{tr('Send to another store')}</h2>
        <div className="card">
          <label className="field"><span>{tr('To store')}</span>
            <select value={to ?? ''} onChange={(e) => setTo(Number(e.target.value) || undefined)}>
              <option value="">{tr('Choose…')}</option>
              {(m.stores ?? []).filter((s) => s.id !== storeId).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
          <label className="field"><span>{tr('Material')}</span>
            <select value={productId ?? ''} onChange={(e) => setProductId(Number(e.target.value) || undefined)}>
              <option value="">{tr('Choose…')}</option>
              {m.products.filter((p) => stocked.includes(p.id)).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>
          {product && <span className="muted">{tr('In stock')}: {fmt(avail)} {product.uom}</span>}
          <QtyStepper label="Quantity sent" value={qty} unit={product?.uom ?? ''} onChange={setQty} />
          <button className="btn primary" disabled={!to || !product || !(qty > 0) || qty > avail + 1e-9}
            onClick={() => save({ step: 'dispatch', store_id: storeId, to_store_id: to, product_id: productId, quantity: qty },
              `Dispatch saved on phone: ${fmt(qty)} ${product?.uom} ${product?.name}`)}>{tr('Dispatch')}</button>
        </div>
      </main>
    </section>
  )
}

function Count({ ctx, pill, back }: { ctx: Ctx; pill: React.ReactNode; back: () => void }) {
  const { m, uid, storeId } = ctx
  const [lines, setLines] = useState<{ product_id: number; counted: number }[]>([])
  const [productId, setProductId] = useState<number>()
  const [counted, setCounted] = useState(0)
  const [error, setError] = useState<string>()
  const stocked = (m.stock ?? []).filter((s) => s.store_id === storeId).map((s) => s.product_id)
  const choices = m.products.filter((p) => !lines.some((l) => l.product_id === p.id) && stocked.includes(p.id))
  const submit = async () => {
    try {
      await enqueue(uid, 'stock.count', { uuid: uuid(), store_id: storeId, lines })
      ctx.saved(`Count of ${lines.length} item${lines.length > 1 ? 's' : ''} saved on phone. The office applies it.`)
    } catch { setError('Could not save on this phone (storage full?). Nothing was recorded.') }
  }
  return (
    <section>
      <Top title="Stock count" pill={pill} back={back} />
      <main className="form">
        {error && <div className="banner danger" role="alert">{error}</div>}
        <div className="card">
          <label className="field"><span>{tr('Material')}</span>
            <select value={productId ?? ''} onChange={(e) => setProductId(Number(e.target.value) || undefined)}>
              <option value="">{tr('Choose…')}</option>
              {choices.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>
          <QtyStepper label="Counted" value={counted} unit={m.products.find((p) => p.id === productId)?.uom ?? ''} onChange={setCounted} />
          <button className="btn secondary" disabled={!productId} onClick={() => {
            setLines([...lines, { product_id: productId!, counted }])
            setProductId(undefined)
            setCounted(0)
          }}><Plus size={20} aria-hidden /> {tr('Add to count')}</button>
        </div>
        {lines.map((l) => {
          const p = m.products.find((x) => x.id === l.product_id)
          return (
            <div key={l.product_id} className="attention">
              <div><b>{p?.name}</b><span>{tr('Counted')} {fmt(l.counted)} {p?.uom} · system {fmt(serverStock(m, storeId, l.product_id))} {p?.uom}</span></div>
              <button className="icon-btn" aria-label={`Remove ${p?.name}`} onClick={() => setLines(lines.filter((x) => x !== l))}><Minus size={20} /></button>
            </div>
          )
        })}
        <p className="muted">The difference is kept for the office, which applies the count.</p>
      </main>
      <footer className="actions stack">
        <button className="btn primary" disabled={!lines.length} onClick={submit}>{tr('Submit count')}</button>
      </footer>
    </section>
  )
}
