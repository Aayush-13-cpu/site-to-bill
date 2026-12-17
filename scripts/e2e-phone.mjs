// End-to-end phone test in real Chrome: mockup screenshots, real network loss, reload, reconnect, sync exactly once.
// usage: node scripts/e2e-phone.mjs <base url> <db> <demo password> <screenshot folder>     (database from scripts/seed_demo.py)
import { spawn } from 'node:child_process'
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const [base, db, password, out] = process.argv.slice(2)
mkdirSync(out, { recursive: true })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const results = []
const check = (name, ok, detail = '') => { results.push(ok); console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}${ok ? '' : ` ${detail}`}`) }

async function browser() {
  const port = 9300 + Math.floor(Math.random() * 600)
  const chrome = spawn(process.env.CHROME || 'google-chrome', ['--headless=new', `--remote-debugging-port=${port}`, '--no-first-run', '--no-sandbox',
    '--hide-scrollbars', `--user-data-dir=${mkdtempSync(join(tmpdir(), 'cm-e2e-'))}`, 'about:blank'], { stdio: 'ignore' })
  let target
  for (let i = 0; i < 60 && !target; i++) {
    await sleep(200)
    try { target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === 'page') } catch {}
  }
  const ws = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise((r) => ws.addEventListener('open', r))
  let seq = 0
  const pending = new Map(), errors = []
  ws.addEventListener('message', ({ data }) => {
    const m = JSON.parse(data)
    if (m.id) { pending.get(m.id)?.(m); pending.delete(m.id) }
    if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description ?? 'exception')
  })
  const send = (method, params = {}) => new Promise((ok, no) => {
    const id = ++seq
    pending.set(id, (m) => (m.error ? no(new Error(`${method}: ${m.error.message}`)) : ok(m.result)))
    ws.send(JSON.stringify({ id, method, params }))
  })
  await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable')
  const size = (width, height) => send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 2, mobile: true })
  await size(390, 844)
  const js = async (expression) => {
    const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text)
    return r.result.value
  }
  const wait = async (what, ms = 15000) => {
    for (let i = 0; i < ms / 150; i++) { try { if (await js(what)) return true } catch {} await sleep(150) }
    return false
  }
  const page = {
    js, wait, errors, size,
    go: async (url) => { await send('Page.navigate', { url: base + url }); await wait(`document.readyState === 'complete'`) },
    has: (text, ms) => wait(`document.body.innerText.includes(${JSON.stringify(text)})`, ms),
    click: async (text) => {
      const done = await wait(`(() => { const e = [...document.querySelectorAll('button, a, summary')].filter((b) => (b.innerText || b.getAttribute('aria-label') || '').trim().includes(${JSON.stringify(text)}) && !b.disabled).pop(); if (!e) return false; e.click(); return true })()`, 8000)
      if (!done) throw new Error(`no button "${text}"`)
      await sleep(250)
    },
    fill: async (label, value) => {
      const done = await wait(`(() => { const e = [...document.querySelectorAll('input, select, textarea')].filter((i) => (i.getAttribute('aria-label') || i.closest('label')?.innerText || '').includes(${JSON.stringify(label)})).pop(); if (!e) return false
        const p = e.tagName === 'SELECT' ? HTMLSelectElement : e.tagName === 'TEXTAREA' ? HTMLTextAreaElement : HTMLInputElement
        const v = e.tagName === 'SELECT' ? [...e.options].find((o) => o.text.includes(${JSON.stringify(String(value))}))?.value : ${JSON.stringify(String(value))}
        if (v === undefined) return false
        Object.getOwnPropertyDescriptor(p.prototype, 'value').set.call(e, v); e.dispatchEvent(new Event(e.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true })); return true })()`, 8000)
      if (!done) throw new Error(`no field "${label}" for "${value}"`)
      await sleep(250)
    },
    online: async (yes) => { await send('Network.emulateNetworkConditions', { offline: !yes, latency: 0, downloadThroughput: -1, uploadThroughput: -1 }); await js(`window.dispatchEvent(new Event('${yes ? 'online' : 'offline'}'))`); await sleep(400) },
    shot: async (name) => { await sleep(300); writeFileSync(join(out, `${name}.png`), Buffer.from((await send('Page.captureScreenshot', { format: 'png' })).data, 'base64')) },
    rpc: (model, method, args = [], kwargs = {}) => js(`fetch('/web/dataset/call_kw', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ jsonrpc: '2.0', params: { model: '${model}', method: '${method}', args: ${JSON.stringify(args)}, kwargs: ${JSON.stringify(kwargs)} } }) }).then((r) => r.json()).then((j) => { if (j.error) throw new Error(j.error.data.message); return j.result })`),
    login: async (login) => {
      await page.go('/web/login')
      const name = await js(`fetch('/web/session/authenticate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ jsonrpc: '2.0', params: { db: ${JSON.stringify(db)}, login: '${login}', password: ${JSON.stringify(password)} } }) }).then((r) => r.json()).then((j) => j.result?.name)`)
      if (!name) throw new Error(`login failed for ${login}`)
      await page.go('/cm_site_app/static/app/index.html')
    },
    overflow: () => js(`document.documentElement.scrollWidth - window.innerWidth`),
    close: () => { ws.close(); chrome.kill() },
  }
  return page
}

const asha = await browser()
try {
  await asha.login('asha')
  check('home shows the plan from the schedule', await asha.has('of 24 m³') || await asha.has('of 24 cum'), await asha.js('document.body.innerText'))
  check('cement days left', await asha.has('1.5 days'))
  await asha.js(`document.querySelector('[aria-label="Close tip"]')?.click()`)

  // Report, online first so the service worker has the app
  await asha.wait(`navigator.serviceWorker?.controller || navigator.serviceWorker?.ready.then(() => true)`)
  await asha.go('/cm_site_app/static/app/index.html')
  await asha.has('Daily report')
  await asha.online(false)
  check('offline pill', await asha.has('Offline · will sync'))
  await asha.click('Daily report')
  await asha.click('Clear')
  await asha.fill('Done, Pier P2 footing', 18); await asha.fill('Done, Rebar fixing', 2.1); await asha.fill('Done, Pier P2 shuttering', 60)
  check('suggests cement and steel from recipes', (await asha.has('135')) && (await asha.has('2,100')))
  await asha.js(`document.querySelector('[aria-label="Close tip"]')?.click()`)
  await asha.shot('m5-daily-report')
  await asha.click('Next: Labour'); await asha.click('Add workers'); await asha.fill('Worker', 'Hari'); await asha.shot('report-labour')
  await asha.click('Next: Machines'); await asha.click('Add a machine'); await asha.fill('Machine', 'EX-03'); await asha.fill('Worked', 6.5)
  await asha.click('Add a machine'); await asha.fill('Machine', 'TM-02'); await asha.fill('Idle', 2); await asha.shot('report-machines')
  await asha.click('Next: Photos'); await asha.shot('report-photos')
  await asha.click('Save draft')

  // Phone restarts with no signal
  await asha.go('/cm_site_app/static/app/index.html')
  check('app opens with no network after a restart', await asha.has('Daily report'))
  check('the draft survived', (await asha.has('18 of 24')) && (await asha.has('6.5 h worked')))
  await asha.shot('m4-engineer-home-offline')

  // Request offline
  await asha.click('Request material')
  await asha.fill('For work item', 'Pier P2 footing')
  await asha.click('Add another item'); await asha.fill('Material', 'Cement'); await asha.fill('Quantity', 300)
  await asha.click('Add another item'); await asha.fill('Material', 'Aggregate'); await asha.fill('Quantity', 12)
  await asha.js(`document.querySelectorAll('[aria-label="Close tip"]').forEach((b) => b.click())`)
  check('each item shows its own route', (await asha.has('becomes an internal transfer')) && (await asha.has('goes to purchasing')))
  await asha.click('Send for approval')
  check('queued, not lost', await asha.has('Will send'))

  const before = await asha.js(`1`) && 0
  void before
  await asha.online(true)
  check('reconnect sends everything by itself', await asha.has('Synced', 25000), await asha.js('document.body.innerText'))
  const today = new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kathmandu' })
  const logs = await asha.rpc('cm.site.log', 'search_read', [[['date', '=', today]]], { fields: ['weather', 'work_ids', 'labour_ids', 'equipment_ids', 'state'] })
  check('one report on the server', logs.length === 1 && logs[0].weather === 'clear' && logs[0].work_ids.length === 3 && logs[0].labour_ids.length === 1 && logs[0].equipment_ids.length === 2, JSON.stringify(logs))
  const reqs = () => asha.rpc('cm.requisition', 'search_read', [[['client_uuid', '!=', false]]], { fields: ['name', 'state', 'line_ids'] })
  check('one request, waiting for approval', (await reqs()).length === 1 && (await reqs())[0].state === 'submitted', JSON.stringify(await reqs()))
  await asha.online(false); await asha.online(true); await sleep(2500)
  check('syncing again changes nothing', (await reqs()).length === 1)
  await asha.shot('requests')

  await asha.click('Home'); await asha.has('Synced')
  await asha.shot('m4-engineer-home')
  await asha.click('Request material'); await asha.fill('For work item', 'Pier P2 footing'); await asha.click('Add another item'); await asha.fill('Material', 'Cement'); await asha.fill('Quantity', 300)
  await asha.click('Add another item'); await asha.fill('Material', 'Aggregate'); await asha.fill('Quantity', 12); await asha.js(`document.activeElement.blur()`)
  await asha.js(`document.querySelectorAll('.note').length`); await asha.click('Save draft'); await asha.click('Pier P2 footing'); await asha.shot('m6-request-material')
  await asha.go('/cm_site_app/static/app/index.html#more'); await asha.has('Language'); await asha.click('नेपाली'); await asha.click('गृह'); await asha.has('आजको प्रगति'); await asha.shot('home-nepali')
  for (const w of [320, 390]) {
    await asha.size(w, 640)
    for (const s of ['', 'report', 'request', 'requests', 'more']) { await asha.go(`/cm_site_app/static/app/index.html#${s}`); await asha.has('Pier', 4000); check(`no sideways scroll at ${w}px: ${s || 'home'}`, (await asha.overflow()) <= 0, String(await asha.overflow())) }
  }
  check('no script errors', asha.errors.length === 0, asha.errors.join(' | '))
} catch (e) { check('engineer flow finished', false, e.message); await asha.shot('failure-engineer') } finally { asha.close() }

const boss = await browser()
try {
  await boss.login('bikash')
  check('manager sees what is waiting', await boss.has('waiting for your approval'))
  await boss.click('Approvals')
  check('card shows price and budget left', (await boss.has('Budget left')) && (await boss.has('790')))
  await boss.shot('manager-approvals')
  const orders = await boss.rpc('purchase.order', 'search', [[['state', '=', 'to approve']]])
  for (let i = 0; i < 6 && (await boss.rpc('purchase.order', 'search_count', [[['state', '=', 'to approve']]])) > 0; i++) { await boss.js(`[...document.querySelectorAll('.approval')].find((x) => x.innerText.includes('Purchase order'))?.querySelector('.btn.primary')?.click()`); await sleep(2500) }
  const [order] = await boss.rpc('purchase.order', 'read', [orders, ['state']])
  check('approved on the phone, ordered in the office', order.state === 'purchase', JSON.stringify(order))
  check('no script errors for the manager', boss.errors.length === 0, boss.errors.join(' | '))
} catch (e) { check('manager flow finished', false, e.message); await boss.shot('failure-manager') } finally { boss.close() }

console.log(`${results.filter(Boolean).length} of ${results.length} checks passed`)
process.exit(results.every(Boolean) ? 0 : 1)
