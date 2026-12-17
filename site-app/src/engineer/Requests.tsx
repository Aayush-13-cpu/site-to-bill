import { useState } from 'react'
import { Plus } from 'lucide-react'
import { Ctx } from '../App'
import { t } from '../i18n'
import { Op, outboxRemove } from '../outbox'
import { reopenRequest } from '../requests'
import { RequestDraft, removeRequest } from '../store'
import { Pill } from '../ui'
import { num, shortDate } from './logic'

const STATE: Record<string, [string, string]> = {
  draft: ['warn', 'Draft in office'], submitted: ['info', 'Waiting'], approved: ['ok', 'Approved'], rejected: ['danger', 'Rejected'], done: ['ok', 'Done'],
}

export function Requests(c: Ctx) {
  const { masters: m, projectId } = c
  const [confirm, setConfirm] = useState<string>()
  const item = (id: number | null) => m.boq_items.find((b) => b.id === id)?.name ?? 'No work item yet'
  const product = (id: number | null) => m.products.find((p) => p.id === id)
  const summary = (r: RequestDraft) => r.lines.map((l) => `${product(l.product_id)?.name ?? '?'} ${num(l.quantity ?? 0)} ${product(l.product_id)?.uom ?? ''}`).join(' · ')
  const mine = c.ops.filter((o) => o.action === 'requisition.upsert')
  const fix = async (op: Op) => { const r = await reopenRequest(op); await c.reload(); c.go('request', r) }
  return (
    <>
      <header className="home-head"><h1>{t('Requests')}</h1><Pill state={c.sync} onClick={c.syncNow} /></header>
      <main>
        <button className="btn primary wide" onClick={() => c.go('request')}><Plus size={20} aria-hidden /> {t('Request material')}</button>
        {c.ops.filter((o) => o.status === 'needs_attention').map((op) => {
          const r = op.action === 'requisition.upsert' ? (op.payload as RequestDraft) : undefined
          return (
            <section key={op.op_id} className="card attention-card"><strong>{r ? item(r.boq_item_id) : op.action === 'expense.upsert' ? `Expense: ${(op.payload as { description: string }).description}` : op.action === 'approval.decide' ? 'Your decision was not used' : 'An entry was not accepted'}</strong><p className="hint danger">{op.error?.message}</p>{r && <small>{summary(r)}</small>}
              <div className="row">{r && <button className="btn secondary" onClick={() => fix(op)}>{t('Correct it')}</button>}
                {confirm === op.op_id ? <button className="btn danger" onClick={() => outboxRemove(op.op_id).then(c.reload)}>{t('Yes, remove')}</button>
                  : <button className="btn secondary" onClick={() => setConfirm(op.op_id)}>{t('Remove')}</button>}</div></section>
          )
        })}
        {c.drafts.filter((r) => r.project_id === projectId).map((r) => (
          <div key={r.uuid} className="card note"><button className="open" onClick={() => c.go('request', r)}><strong>{item(r.boq_item_id)}</strong><small>{summary(r) || 'No items yet'}</small></button>
            {confirm === r.uuid ? <button className="badge danger" onClick={() => removeRequest(r).then(c.reload)}>{t('Delete?')}</button> : <button className="badge warn" onClick={() => setConfirm(r.uuid)} aria-label="Draft. Tap to delete">{t('Draft')}</button>}</div>
        ))}
        {mine.filter((o) => o.status === 'pending').map((o) => <div key={o.op_id} className="card note"><span><strong>{item((o.payload as RequestDraft).boq_item_id)}</strong><small>{summary(o.payload as RequestDraft)}</small></span><b className="badge warn">{t('Will send')}</b></div>)}
        {(m.requisitions ?? []).filter((r) => r.project_id === projectId).map((r) => (
          <div key={r.id} className="card note"><span><strong>{r.name} · {item(r.boq_item_id)}</strong>
            <small>{r.lines.map((l) => `${product(l.product_id)?.name ?? ''} ${num(l.quantity)} ${l.unit}`).join(' · ')}</small><small>{t('Needed by')} {shortDate(r.needed_by)}{r.reason ? ` · ${r.reason}` : ''}</small></span>
            <b className={`badge ${STATE[r.state]?.[0] ?? 'muted'}`}>{t(STATE[r.state]?.[1] ?? r.state)}</b></div>
        ))}
        {!c.drafts.length && !mine.length && !m.requisitions?.length && <p className="card empty">{t('No material requests yet.')}</p>}
      </main>
    </>
  )
}
