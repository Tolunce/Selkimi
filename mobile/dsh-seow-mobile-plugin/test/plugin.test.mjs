import test from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { handle, apply, PREFIX } from '../index.js'

function listen(server) {
  return new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server.address().port)))
}
async function close(server) { return new Promise((resolve) => server.close(resolve)) }
async function call(port, pathname, init) {
  const res = await fetch(`http://127.0.0.1:${port}${pathname}`, init)
  const text = await res.text()
  let body = null
  try { body = JSON.parse(text) } catch {}
  return { status: res.status, body }
}

test('host route forwards only the narrow contract and keeps the bearer on the PC', async () => {
  const calls = []
  const upstream = http.createServer(async (req, res) => {
    const chunks = []
    for await (const c of req) chunks.push(c)
    calls.push({ method: req.method, url: req.url, auth: req.headers.authorization, body: Buffer.concat(chunks).toString('utf8') })
    res.writeHead(200, { 'content-type': 'application/json; charset=utf-8' })
    res.end(JSON.stringify({ ok: true, path: req.url, method: req.method }))
  })
  const upPort = await listen(upstream)
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'seow-plugin-test-'))
  const infoFile = path.join(root, 'mobile-bridge.json')
  const token = 'unit-test-local-token-1234567890abcdef'
  fs.writeFileSync(infoFile, JSON.stringify({ service: 'seow-mobile', port: upPort, token }))
  const plugin = http.createServer((req, res) => { void handle(req, res, { infoFile }) })
  const port = await listen(plugin)
  try {
    let r = await call(port, PREFIX + '/v1/overview?task=' + 'a'.repeat(32))
    assert.equal(r.status, 200)
    assert.equal(r.body.path, '/v1/overview?task=' + 'a'.repeat(32))
    assert.equal(calls.at(-1).auth, 'Bearer ' + token)
    assert.ok(!JSON.stringify(r.body).includes(token))
    r = await call(port, PREFIX + '/v1/tasks/' + 'a'.repeat(32) + '/command', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ command_id: 'test-command-001', action: 'message', text: '继续' }),
    })
    assert.equal(r.status, 200)
    assert.equal(calls.at(-1).method, 'POST')
    assert.equal(calls.at(-1).auth, 'Bearer ' + token)
    assert.match(calls.at(-1).body, /"action":"message"/)
    r = await call(port, PREFIX + '/v1/meta')
    assert.equal(r.status, 200)
    assert.equal(calls.at(-1).url, '/v1/meta')
    r = await call(port, PREFIX + '/v1/tasks', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ command_id: 'new-task-000001', text: '整理桌面', workflow_id: 'builtin-review-loop' }),
    })
    assert.equal(r.status, 200)
    assert.equal(calls.at(-1).url, '/v1/tasks')
    assert.match(calls.at(-1).body, /builtin-review-loop/)
    // No generic Seow admin proxy or arbitrary host.
    r = await call(port, PREFIX + '/v1/admin')
    assert.equal(r.status, 404)
    r = await call(port, PREFIX + '/v1/tasks/not-a-task/command', { method: 'POST', headers: { 'content-type': 'application/json' }, body: '{}' })
    assert.equal(r.status, 404)
    r = await call(port, PREFIX + '/v1/overview', { method: 'POST', headers: { 'content-type': 'application/json' }, body: '{}' })
    assert.equal(r.status, 404)
    r = await call(port, PREFIX + '/v1/tasks/' + 'a'.repeat(32) + '/command', { method: 'POST', headers: { 'content-type': 'text/plain' }, body: '{}' })
    assert.equal(r.status, 415)
    // Seow not running => explicit offline response, not a cached success.
    fs.unlinkSync(infoFile)
    r = await call(port, PREFIX + '/v1/overview')
    assert.equal(r.status, 503)
    assert.equal(r.body.code, 'seow-offline')
  } finally {
    await close(plugin)
    await close(upstream)
    fs.rmSync(root, { recursive: true, force: true })
  }
})

test('host plugin registers one prefix route and disposes it', () => {
  const effects = []
  let route = null
  let disposed = false
  let dispose = null
  const scoped = {
    effect(fn, label) { effects.push(label); dispose = fn() },
    webServer: { register(value) { route = value; return () => { disposed = true } } },
  }
  apply({ inject(names, run) { assert.deepEqual(names, ['webServer']); run(scoped) } })
  assert.equal(route.kind, 'prefix')
  assert.equal(route.path, '/api/seow-mobile')
  assert.equal(typeof route.handler, 'function')
  assert.equal(effects.length, 1)
  assert.match(effects[0], /seow-mobile/)
  assert.equal(disposed, false)
  dispose()
  assert.equal(disposed, true)
})
