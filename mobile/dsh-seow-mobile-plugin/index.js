/**
 * DSH host half of the whole-workspace Seow mobile extension.
 *
 * The paired AI-HUB bridge gives its extension pages a narrow data channel.
 * This plugin claims only /api/seow-mobile/ on the DSH web server and
 * forwards an even narrower allow-list to Seow's loopback mobile bridge.
 * The bearer token stays in the per-process DualDeskData file on this PC.
 */
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

export const name = 'dsh-seow-mobile-plugin'
export const inject = ['webServer']

export const PREFIX = '/api/seow-mobile'
const MAX_BODY = 64 * 1024
const TASK = '[a-f0-9]{32}'
const GET_ROUTES = [
  /^\/v1\/health$/,
  /^\/v1\/meta$/,
  /^\/v1\/overview$/,
  /^\/v1\/commands$/,
  new RegExp('^/v1/tasks/' + TASK + '$'),
]
const POST_ROUTES = [/^\/v1\/tasks$/, new RegExp('^/v1/tasks/' + TASK + '/command$')]

export function seowDataDir(env = process.env) {
  return env.SEOW_MOBILE_DATA_DIR || path.join(env.LOCALAPPDATA || path.join(os.homedir(), 'AppData', 'Local'), 'DualDeskData')
}

export function readBridge(infoFile) {
  try {
    const data = JSON.parse(fs.readFileSync(infoFile, 'utf8'))
    if (data?.service !== 'seow-mobile') return null
    if (!Number.isInteger(data.port) || data.port < 1 || data.port > 65535) return null
    if (typeof data.token !== 'string' || data.token.length < 24) return null
    return data
  } catch {
    return null
  }
}

function respond(res, status, payload, contentType = 'application/json; charset=utf-8') {
  const body = typeof payload === 'string' ? payload : JSON.stringify(payload)
  res.writeHead(status, {
    'Content-Type': contentType,
    'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff',
  })
  res.end(body)
}

function unavailable(res) {
  return respond(res, 503, {
    ok: false,
    code: 'seow-offline',
    message: 'Seow 电脑端未运行，或手机桥接尚未启动。',
  })
}

async function readBody(req) {
  const declared = Number(req.headers?.['content-length'] || 0)
  if (declared > MAX_BODY) throw Object.assign(new Error('request too large'), { status: 413 })
  const chunks = []
  let size = 0
  for await (const chunk of req) {
    size += chunk.length
    if (size > MAX_BODY) throw Object.assign(new Error('request too large'), { status: 413 })
    chunks.push(chunk)
  }
  return Buffer.concat(chunks).toString('utf8')
}

/**
 * Exported for unit tests. `options.infoFile` and `options.fetchImpl` are
 * injectable; production always uses the local file and Node's fetch.
 */
export async function handle(req, res, options = {}) {
  const url = new URL(req.url || '/', 'http://127.0.0.1')
  const pathname = url.pathname
  if (!pathname.startsWith(PREFIX + '/')) return respond(res, 404, { ok: false, code: 'not-found' })
  const sub = pathname.slice(PREFIX.length)
  const method = String(req.method || 'GET').toUpperCase()
  if (method === 'GET') {
    if (!GET_ROUTES.some((rx) => rx.test(sub))) return respond(res, 404, { ok: false, code: 'not-found' })
  } else if (method === 'POST') {
    if (!POST_ROUTES.some((rx) => rx.test(sub))) return respond(res, 404, { ok: false, code: 'not-found' })
  } else {
    res.setHeader?.('Allow', 'GET, POST')
    return respond(res, 405, { ok: false, code: 'method-not-allowed' })
  }
  let raw = ''
  if (method === 'POST') {
    try {
      raw = await readBody(req)
      if (!raw || raw.length > MAX_BODY) throw new Error('empty')
      JSON.parse(raw)
      if (!String(req.headers?.['content-type'] || '').toLowerCase().startsWith('application/json')) {
        return respond(res, 415, { ok: false, code: 'content-type', message: '需要 application/json。' })
      }
    } catch (error) {
      return respond(res, error.status === 413 ? 413 : 400, { ok: false, code: 'bad-request', message: '指令请求无效。' })
    }
  }
  const infoFile = options.infoFile || path.join(seowDataDir(options.env), 'mobile-bridge.json')
  const info = readBridge(infoFile)
  if (!info) return unavailable(res)
  const fetchImpl = options.fetchImpl || globalThis.fetch
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 8000)
  try {
    const target = `http://127.0.0.1:${info.port}${sub}${url.search}`
    const upstream = await fetchImpl(target, {
      method,
      headers: { Authorization: `Bearer ${info.token}`, ...(method === 'POST' ? { 'Content-Type': 'application/json' } : {}) },
      body: method === 'POST' ? raw : undefined,
      signal: controller.signal,
    })
    const text = await upstream.text()
    const type = upstream.headers?.get?.('content-type') || 'application/json; charset=utf-8'
    return respond(res, upstream.status, text, type)
  } catch (error) {
    return unavailable(res)
  } finally {
    clearTimeout(timer)
  }
}

export function apply(ctx) {
  // A missing webServer must not take down the DSH process; the inject helper
  // runs this setup when the carrier service becomes available.
  ctx.inject(['webServer'], (scoped) => {
    scoped.effect(() => scoped.webServer.register({
      kind: 'prefix',
      path: PREFIX,
      handler: (req, res) => { void handle(req, res) },
    }), 'seow-mobile: narrow loopback bridge route')
  })
}
