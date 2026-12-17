import { useEffect, useState } from 'react'
import { ArrowLeft, Check, CloudOff, Info, Minus, Plus, RefreshCw, Trash2, TriangleAlert, X } from 'lucide-react'
import { MONTHS, monthLength, toAd, toBs } from './bs'
import { getPhoto, getPref, putPref } from './store'
import { t } from './i18n'

export type SyncState = 'synced' | 'offline' | 'syncing' | 'waiting' | 'attention'
const PILL: Record<SyncState, [string, string]> = {
  synced: ['ok', 'Synced'], offline: ['warn', 'Offline · will sync'], syncing: ['info', 'Syncing…'],
  waiting: ['warn', 'Waiting to send'], attention: ['danger', 'Needs attention'],
}
export function Pill({ state, onClick }: { state: SyncState; onClick: () => void }) {
  const [cls, text] = PILL[state]
  const Icon = state === 'synced' ? Check : state === 'offline' ? CloudOff : state === 'attention' ? TriangleAlert : RefreshCw
  return <button className={`badge ${cls}`} onClick={onClick} aria-live="polite"><Icon size={14} aria-hidden /> {t(text)}</button>
}

export function ScreenHeader({ title, onBack, right }: { title: string; onBack: () => void; right?: React.ReactNode }) {
  return (
    <header className="screen-head">
      <button className="back" onClick={onBack} aria-label="Back"><ArrowLeft size={24} aria-hidden /></button>
      <h1>{t(title)}</h1>
      <span className="right">{right}</span>
    </header>
  )
}

export function Chips<T extends string | number>({ label, options, value, onChange, disabled }: {
  label: string; options: [T, string][]; value?: T | null; onChange: (v: T) => void; disabled?: boolean
}) {
  return (
    <div className="chips" role="radiogroup" aria-label={label}>
      {options.map(([v, text]) => (
        <button key={v} type="button" role="radio" aria-checked={v === value} disabled={disabled} className={`chip ${v === value ? 'on' : ''}`}
          onClick={() => onChange(v)}>{t(text)}</button>
      ))}
    </div>
  )
}

/** A short hint, shown until the user closes it once. */
export function Tip({ id, children }: { id: string; children: React.ReactNode }) {
  const [show, setShow] = useState(false)
  useEffect(() => void getPref<boolean>(`tip:${id}`).then((seen) => setShow(!seen)), [id])
  if (!show) return null
  return (
    <p className="tip" role="note"><Info size={18} aria-hidden /> <span>{children}</span>
      <button aria-label="Close tip" onClick={() => { setShow(false); putPref(`tip:${id}`, true) }}><X size={18} aria-hidden /></button></p>
  )
}

export function LineBox({ label, incomplete, onRemove, children }: {
  label: string; incomplete: boolean; onRemove: () => void; children: React.ReactNode
}) {
  return (
    <div className="line" role="group" aria-label={label}>
      {children}
      <div className="line-foot">
        {incomplete ? <span className="hint warn">{t('Incomplete – not sent yet')}</span> : <span />}
        <button className="icon-btn" aria-label={`Remove ${label}`} onClick={onRemove}><Trash2 size={20} aria-hidden /></button>
      </div>
    </div>
  )
}

export type Value = string | number | null | undefined

export function Select({ label, value, options, onChange }: {
  label: string; value: Value; options: [string | number, string][]; onChange: (v: string | number | null) => void
}) {
  return (
    <label className="field">
      <span>{t(label)}</span>
      <select value={value ?? ''} onChange={(e) => {
        const raw = e.target.value
        onChange(raw === '' ? null : typeof options[0]?.[0] === 'number' ? Number(raw) : raw)
      }}>
        <option value="">{t('Choose…')}</option>
        {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
      </select>
    </label>
  )
}

export function Num({ label, unit, value, onChange }: { label: string; unit?: string; value: Value; onChange: (v: number | null) => void }) {
  return (
    <label className="field">
      <span>{t(label)}{unit ? ` (${unit})` : ''}</span>
      <input type="number" inputMode="decimal" min="0" step="any" value={value ?? ''}
        onChange={(e) => onChange(e.target.value === '' ? null : Number(e.target.value))} />
    </label>
  )
}

export function Text({ label, value, multiline, onChange }: { label: string; value: Value; multiline?: boolean; onChange: (v: string) => void }) {
  return (
    <label className="field">
      <span>{t(label)}</span>
      {multiline
        ? <textarea rows={3} value={value ?? ''} onChange={(e) => onChange(e.target.value)} />
        : <input value={value ?? ''} onChange={(e) => onChange(e.target.value)} />}
    </label>
  )
}

export function Stepper({ label, value, onChange }: { label: string; value: number; onChange: (v: number) => void }) {
  return (
    <div className="field" role="group" aria-label={label}>
      <span aria-hidden>{t(label)}</span>
      <div className="stepper">
        <button type="button" aria-label={`Fewer ${label.toLowerCase()}`} onClick={() => onChange(Math.max(1, value - 1))}><Minus size={22} /></button>
        <output aria-live="polite">{value}</output>
        <button type="button" aria-label={`More ${label.toLowerCase()}`} onClick={() => onChange(value + 1)}><Plus size={22} /></button>
      </div>
    </div>
  )
}

export function Thumb({ id, uploaded }: { id: string; uploaded: boolean }) {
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
      <figcaption className={uploaded ? 'ok' : 'warn'}>{t(uploaded ? 'Sent' : 'On phone')}</figcaption>
    </figure>
  )
}

/** Pick the date the way site teams think: Bikram Sambat year / month / day. Kept in sync with the AD date. */
export function BsPicker({ value, max, onChange }: { value: string; max: string; onChange: (iso: string) => void }) {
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
