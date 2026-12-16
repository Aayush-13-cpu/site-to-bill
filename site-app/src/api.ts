// Odoo JSON-RPC client. Contract: docs/api/sync.md

/** No network (or server unreachable): the data stays on the phone and is retried later. */
export class OfflineError extends Error {}

/** The server answered with an error the user must see. */
export class RpcError extends Error {
  constructor(message: string, public sessionExpired = false) {
    super(message)
  }
}

export type Rpc = (route: string, params?: object) => Promise<any>

export const rpc: Rpc = async (route, params = {}) => {
  let res: Response
  try {
    res = await fetch(route, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ jsonrpc: '2.0', method: 'call', id: Date.now(), params }),
    })
  } catch {
    throw new OfflineError('offline')
  }
  if (res.status >= 500 || res.status === 0) throw new OfflineError(`server ${res.status}`) // retried later
  if (!res.ok) throw new RpcError(`The server refused the request (${res.status}).`) // shown to the user
  const body = await res.json().catch(() => {
    throw new RpcError('The server sent an unexpected answer.')
  })
  if (body.error) {
    const name: string = body.error.data?.name ?? ''
    const expired = body.error.code === 100 || name.includes('SessionExpired')
    throw new RpcError(body.error.data?.message || body.error.message || 'Server error', expired)
  }
  return body.result
}
