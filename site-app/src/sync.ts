import { OfflineError, Rpc, RpcError, rpc } from './api'
import { Draft, SECTIONS, draftKeys, getDraft, getPhoto, isComplete, isDirty, updateDraft } from './store'

async function toBase64(blob: Blob): Promise<string> {
  const bytes = new Uint8Array(await blob.arrayBuffer())
  let binary = ''
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
  return btoa(binary)
}

/** Send one day's log (and its photos). Never deletes local data; safe to call repeatedly. */
export async function syncDraft(key: string, call: Rpc = rpc): Promise<Draft | undefined> {
  const start = await getDraft(key)
  if (!start || !isDirty(start)) return start
  await updateDraft(key, (d) => ({ ...d, status: 'syncing' }))

  let patch: Partial<Draft> = {}
  let confirmed = false
  const uploaded: string[] = []
  const missing: string[] = [] // photo file gone from phone storage: nothing left to send
  try {
    // Submitting locks the log, so photos still on the phone go first and the submit follows them.
    const submitLast = start.submit && start.photos.some((p) => !p.uploaded)
    const payload = {
      uuid: start.uuid, project_id: start.project_id, date: start.date, remarks: start.remarks,
      ...(start.weather ? { weather: start.weather } : {}),
      submit: start.submit && !submitLast, deleted: start.deleted,
      ...Object.fromEntries(SECTIONS.map((s) => [s, start[s].filter((line) => isComplete(s, line))])),
    }
    const res = await call('/cm/api/v1/logs/push', { log: payload })
    patch = { server_id: res.id, server_state: res.state, message: res.error || res.warning, need_login: false }
    if (res.error) {
      patch.status = 'failed' // the server refused; keep everything on the phone and tell the user
    } else {
      confirmed = true
      for (const photo of start.photos.filter((p) => !p.uploaded)) {
        const blob = await getPhoto(photo.uuid)
        if (!blob) {
          missing.push(photo.uuid)
          continue
        }
        const sent = await call('/cm/api/v1/photos/push', {
          log_id: res.id, uuid: photo.uuid, name: photo.name,
          mimetype: blob.type || 'image/jpeg', data: await toBase64(blob),
        })
        if (sent?.id) uploaded.push(photo.uuid) // only a confirmed upload counts as sent
      }
      if (submitLast) {
        const sent = await call('/cm/api/v1/logs/push', { log: { ...payload, submit: true } })
        patch = { ...patch, server_state: sent.state, message: sent.error || sent.warning }
      }
      patch.status = 'idle'
    }
  } catch (e) {
    patch = e instanceof OfflineError
      ? { status: 'idle' } // just offline: stays "Offline · will sync"
      : { status: 'failed', message: (e as Error).message, need_login: e instanceof RpcError && e.sessionExpired }
  }

  // Merge onto the latest copy: the user may have kept typing while we were sending.
  return updateDraft(key, (latest) => {
    const merged: Draft = { ...latest, ...patch }
    merged.photos = latest.photos
      .filter((p) => !missing.includes(p.uuid))
      .map((p) => (uploaded.includes(p.uuid) ? { ...p, uploaded: true } : p))
    if (confirmed) {
      merged.synced_rev = start.rev
      merged.deleted = latest.deleted.filter((u) => !start.deleted.includes(u))
      if (latest.rev === start.rev) merged.submit = false // submit is one-shot
    }
    return merged
  })
}

let running: Promise<void> | undefined

/** Sync this user's drafts. Single-flight: timer, online event and buttons share one run. */
export function syncAll(userId: number, call: Rpc = rpc): Promise<void> {
  running ??= (async () => {
    try {
      for (const key of await draftKeys(userId)) await syncDraft(key, call)
    } finally {
      running = undefined
    }
  })()
  return running
}
