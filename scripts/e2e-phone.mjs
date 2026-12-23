// End-to-end phone test in real Chrome: mockup screenshots, real network loss, reload, reconnect, sync exactly once.
// usage: node scripts/e2e-phone.mjs <base url> <db> <demo password> <screenshot folder>     (fresh database from scripts/seed_demo.py)
// Each screenshot is compared with docs/prd-v2/screens/b-<name>.png (DES-10). After an intended change: UPDATE_SCREENS=1, then review the images.
import { spawn } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const [base, db, password, out] = process.argv.slice(2)
const screens = new URL('../docs/prd-v2/screens/', import.meta.url)
const MAX_CHANGED = 0.01 // a new date changes about 0.1%, another label 1.6%, a missing button 5.7%
mkdirSync(out, { recursive: true })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const results = []
const check = (name, ok, detail = '') => { results.push(ok); console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}${ok ? '' : ` ${detail}`}`) }

async function browser() {
  const port = 9300 + Math.floor(Math.random() * 600)
  const chrome = spawn(process.env.CHROME || 'google-chrome', ['--headless=new', `--remote-debugging-port=${port}`, '--no-first-run', '--no-sandbox',
    '--hide-scrollbars', '--font-render-hinting=none', `--user-data-dir=${mkdtempSync(join(tmpdir(), 'cm-e2e-'))}`, 'about:blank'], { stdio: 'ignore' })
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
    shot: async (name) => {
      await sleep(300)
      const now = (await send('Page.captureScreenshot', { format: 'png' })).data, known = new URL(`b-${name}.png`, screens)
      writeFileSync(join(out, `${name}.png`), Buffer.from(now, 'base64'))
      if (process.env.UPDATE_SCREENS && !name.startsWith('failure')) writeFileSync(known, Buffer.from(now, 'base64'))
      if (!existsSync(known)) return
      const changed = await js(`(async () => {
        const pixels = async (b64) => { const i = new Image(); i.src = 'data:image/png;base64,' + b64; await i.decode(); const c = new OffscreenCanvas(i.width, i.height).getContext('2d'); c.drawImage(i, 0, 0); return c.getImageData(0, 0, i.width, i.height) }
        const [a, b] = [await pixels('${now}'), await pixels('${readFileSync(known).toString('base64')}')]
        if (a.width !== b.width || a.height !== b.height) return 1
        let n = 0
        for (let i = 0; i < a.data.length; i += 4) if (Math.abs(a.data[i] - b.data[i]) + Math.abs(a.data[i + 1] - b.data[i + 1]) + Math.abs(a.data[i + 2] - b.data[i + 2]) > 90) n++
        return n / (a.width * a.height)
      })()`)
      check(`looks as approved: ${name}`, changed <= MAX_CHANGED, `${(changed * 100).toFixed(1)}% of the screen changed`)
    },
    rpc: (model, method, args = [], kwargs = {}) => js(`fetch('/web/dataset/call_kw', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ jsonrpc: '2.0', params: { model: '${model}', method: '${method}', args: ${JSON.stringify(args)}, kwargs: ${JSON.stringify(kwargs)} } }) }).then((r) => r.json()).then((j) => { if (j.error) throw new Error(j.error.data.message); return j.result })`),
    login: async (login, secret = password) => {
      await page.go('/web/login')
      const name = await js(`fetch('/web/session/authenticate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ jsonrpc: '2.0', params: { db: ${JSON.stringify(db)}, login: '${login}', password: ${JSON.stringify(secret)} } }) }).then((r) => r.json()).then((j) => j.result?.name)`)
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
  check('the first visit saves every app file', await asha.js(`(async () => {
    const files = Object.values(await (await fetch('./assets.json')).json()).flatMap((f) => [f.file, ...(f.css ?? []), ...(f.assets ?? [])])
    return files.length > 2 && (await Promise.all(['index.html', ...files].map((f) => caches.match('./' + f)))).every(Boolean)
  })()`))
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

  // The truck arrives: the storekeeper receives part of that order and issues steel, with no signal (mockups M1 to M3)
  const ramesh = await browser()
  try {
    await ramesh.login('ramesh')
    check('the storekeeper starts in the store', (await ramesh.has('Receive material')) && (await ramesh.has('Issue material')))
    await ramesh.wait(`navigator.serviceWorker?.ready.then(() => true)`)
    await ramesh.go('/cm_site_app/static/app/index.html'); await ramesh.has('Synced')
    await ramesh.shot('m1-store-home')
    await ramesh.online(false)
    await ramesh.click('Receive material')
    await ramesh.fill('Purchase order', 'Cement'); await ramesh.fill('Quantity received', 250); await ramesh.fill('Vehicle no.', 'Ba 2 Kha 4821'); await ramesh.fill('Challan no.', '1174')
    check('shows what is still to come', await ramesh.has('Balance after this receipt: 150'))
    await ramesh.shot('m2-receive-material')
    await ramesh.click('Confirm receipt')
    await ramesh.click('Issue material')
    await ramesh.fill('Other material', 'Rebar').catch(() => ramesh.click('Rebar')); await ramesh.fill('Issue to work item', 'Rebar fixing'); await ramesh.fill('Quantity issued', 500); await ramesh.fill('Received by', 'Hari Tamang')
    check('checks the plan before issuing', await ramesh.has('Within plan'))
    await ramesh.shot('m3-issue-material')
    await ramesh.click('Confirm issue')
    check('both wait on the phone', await ramesh.has('Offline · will sync'))
    await ramesh.online(true)
    check('the store syncs by itself', await ramesh.has('Synced', 25000), await ramesh.js('document.body.innerText'))
    const [line] = await boss.rpc('purchase.order.line', 'search_read', [[['order_id', 'in', orders]]], { fields: ['product_qty', 'qty_received'] })
    check('the office sees 250 of 400 received', line.product_qty === 400 && line.qty_received === 250, JSON.stringify(line))
    const issued = await boss.rpc('stock.move', 'search_read', [[['cm_boq_item_id', '!=', false], ['state', '=', 'done']]], { fields: ['quantity'] })
    check('one issue of 500', issued.length === 1 && issued[0].quantity === 500, JSON.stringify(issued))
    await ramesh.click('More'); await ramesh.click('नेपाली'); await ramesh.click('गृह'); await ramesh.has('सामग्री निकासी'); await ramesh.shot('store-home-nepali')
    for (const w of [320, 390]) { await ramesh.size(w, 640); for (const [tab, heading] of [['मौज्दात', 'Cement'], ['गृह', 'आज प्राप्त']]) { await ramesh.click(tab); await ramesh.has(heading); check(`no sideways scroll at ${w}px: store ${heading}`, (await ramesh.overflow()) <= 0, String(await ramesh.overflow())) } }
    check('no script errors for the storekeeper', ramesh.errors.length === 0, ramesh.errors.join(' | '))
  } catch (e) { check('storekeeper flow finished', false, e.message); await ramesh.shot('failure-storekeeper') } finally { ramesh.close() }
} catch (e) { check('manager flow finished', false, e.message); await boss.shot('failure-manager') } finally { boss.close() }

// The crusher manager opens on the crusher, and the login screen stays away after one login
const hira = await browser()
try {
  const app = '/cm_site_app/static/app/index.html'
  await hira.go(app)
  check('asks for a login once', await hira.has('Log in once'))
  await hira.js(`fetch('/web/session/authenticate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ jsonrpc: '2.0', params: { db: ${JSON.stringify(db)}, login: 'hira', password: ${JSON.stringify(password)} } }) }).then((r) => r.json())`)
  await hira.js(`document.dispatchEvent(new Event('visibilitychange'))`)
  check('coming back after the login opens the app', await hira.has('Crusher manager'), await hira.js('document.body.innerText'))
  check('no store or supervisor screen for a crusher manager', !(await hira.js(`/No store|Supervisor|site log/i.test(document.body.innerText)`)))
  const [project] = await hira.rpc('project.project', 'search', [[]], { limit: 1 })
  await hira.rpc('cm.location', 'create', [[{ name: 'Trishuli crusher', project_id: project, site_type: 'crusher' }]])
  await hira.go(app)
  check('shows their crusher', (await hira.has('Trishuli crusher')) && (await hira.has('IN THE YARD')), await hira.js('document.body.innerText'))
  check('no sideways scroll: crusher', (await hira.overflow()) <= 0)
  await hira.shot('crusher-home')
  await hira.online(false); await hira.go(app)
  check('the crusher home opens offline', (await hira.has('Trishuli crusher')) && (await hira.has('from the last update')))
  await hira.online(true)
  await hira.go('/web/login')
  check('no login form while logged in', await hira.wait(`location.pathname.startsWith('/cm_site_app/')`), await hira.js('location.href'))
  await hira.go('/odoo/action-cm_crusher.action_cm_crusher_home')
  check('an office address opens the phone app instead', (await hira.wait(`location.pathname.startsWith('/cm_site_app/')`)) && (await hira.has('Trishuli crusher')), await hira.js('location.href'))
  check('no script errors for the crusher manager', hira.errors.length === 0, hira.errors.join(' | '))
} catch (e) { check('crusher flow finished', false, e.message); await hira.shot('failure-crusher') } finally { hira.close() }

// Work pages: every role gets its own features on the phone, the administrator gets all of them
const deskGroups = (p) => p.js(`[...document.querySelectorAll('main section h2')].map((h) => h.innerText.toLowerCase())`)
const work = async (login, flow, secret) => {
  const p = await browser()
  try { await p.login(login, secret); await flow(p); check(`no script errors on the work pages: ${login}`, p.errors.length === 0, p.errors.join(' | ')) }
  catch (e) { check(`work pages finished: ${login}`, false, `${e.message} | ${await p.js('document.body.innerText').catch(() => '')}`); await p.shot(`failure-work-${login}`) } finally { p.close() }
}
await Promise.all([
  work('hira', async (p) => {
    const [project] = await p.rpc('project.project', 'search', [[]], { limit: 1 })
    if (!(await p.rpc('cm.location', 'search', [[['name', '=', 'Trishuli crusher']]])).length) await p.rpc('cm.location', 'create', [[{ name: 'Trishuli crusher', project_id: project, site_type: 'crusher' }]])
    await p.go('/cm_site_app/static/app/index.html')
    await p.click('Record production')
    check('crusher manager: production, loads and stock', await p.has('Grade Stock'), await p.js('document.body.innerText'))
    check('crusher manager: nothing of finance or payroll', !(await deskGroups(p)).some((g) => /finance|payroll|purchasing|contracts/.test(g)), String(await deskGroups(p)))
    await p.click('Production'); await p.click('New')
    await p.has('Raw material')
    await p.click('Choose…'); await p.click('Trishuli crusher')
    await p.fill('Raw material', 50)
    await p.click('Add a line'); await p.fill('Size / grade', '20 mm'); await p.fill('Quantity', 30)
    await p.click('Save')
    check('production is saved', await p.has('BATCH/'), await p.js('document.body.innerText'))
    await p.shot('work-production')
    await p.click('Confirm')
    check('production is confirmed', await p.has('Confirmed'), await p.js('document.body.innerText'))
    await p.js('history.back()')
    check('the phone Back button goes back one page', await p.wait(`!!document.querySelector('.desk-search')`))
  }),
  work('sunita', async (p) => {
    check('finance starts on the work pages', (await p.has('Vendor Bills')) && (await p.has('Payroll')), await p.js('document.body.innerText'))
    check('finance: no crusher, audit trail or daily site work', !(await p.js(`/Grade Stock|Audit Trail|Daily Site Logs/.test(document.body.innerText)`)))
    await p.shot('work-finance')
    await p.click('Reports')
    check('finance reads a report', await p.has('Amounts in'))
    check('no sideways scroll: report', (await p.overflow()) <= 0)
    await p.js('history.back()'); await p.has('Site Expenses')
    await p.click('Site Expenses'); await p.click('New'); await p.has('Still needed')
    check('Save waits for the required boxes', await p.js(`[...document.querySelectorAll('button')].find((b) => b.innerText === 'Save').disabled`))
    for (const w of [320, 390]) { await p.size(w, 640); check(`no sideways scroll at ${w}px: work form`, (await p.overflow()) <= 0, String(await p.overflow())) }
  }),
])
await Promise.all([
  work('gopal', async (p) => {
    check('purchasing starts on the work pages', (await p.has('Purchase Orders')) && (await p.has('Vendors')), await p.js('document.body.innerText'))
    check('purchasing: no finance, payroll or crusher', !(await p.js(`/Payroll|Journal Entries|Grade Stock/.test(document.body.innerText)`)))
    await p.go('/odoo'); check('purchasing cannot open the office', await p.wait(`location.pathname.startsWith('/cm_site_app/')`), await p.js('location.href'))
  }),
  work('bikash', async (p) => {
    await p.click('Work')
    check('project manager: contracts and orders, no payroll', (await p.has('Subcontracts')) && (await p.has('Purchase Orders')) && !(await p.js(`/Payroll|Journal Entries|Audit Trail/.test(document.body.innerText)`)))
    await p.click('Purchase Orders'); check('project manager opens an order', await p.has('Total'), await p.js('document.body.innerText'))
  }),
])
await work('admin', async (p) => {
  await p.has('Audit Trail')
  const all = ['daily work', 'boq and billing', 'contracts', 'purchasing', 'finance', 'labour and payroll', 'crusher', 'equipment', 'quality and documents', 'audit']
  check('the administrator has every feature', String(await deskGroups(p)) === String(all), String(await deskGroups(p)))
  // office forms: Save and Discard are buttons with words (cm_theme/static/src/controls)
  await p.size(1440, 900)
  const [action] = await p.rpc('ir.model.data', 'search_read', [[['module', '=', 'cm_base'], ['name', '=', 'cm_company_action']], ['res_id']])
  const street = '.o_field_widget[name=street] input', saved = async () => (await p.rpc('res.company', 'read', [[1], ['street']]))[0].street
  const type = (v) => p.wait(`(() => { const e = document.querySelector('${street}'); if (!e) return false; e.focus(); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(e, '${v}'); e.dispatchEvent(new Event('input', { bubbles: true })); return true })()`)
  await p.go(`/odoo/action-${action.res_id}`)
  await type('thrown away'); await p.click('Discard'); await sleep(800)
  check('office: Discard keeps the old value', (await saved()) !== 'thrown away')
  await type('New Road'); await p.click('Save'); await sleep(1200)
  check('office: Save stores the value', (await saved()) === 'New Road', String(await saved()))
}, 'admin') // a fresh database: Odoo's own first password

console.log(`${results.filter(Boolean).length} of ${results.length} checks passed`)
process.exit(results.every(Boolean) ? 0 : 1)
