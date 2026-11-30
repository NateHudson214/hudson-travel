// Test-only process owner. Never launches the normal backend/poller.
import { spawn } from 'node:child_process'
import { createServer } from 'node:net'
import { fileURLToPath } from 'node:url'
import process from 'node:process'
const root = fileURLToPath(new URL('../../', import.meta.url))
const backend = process.argv[2] === 'backend'
const port = Number(backend ? process.env.MARKET_TEST_BACKEND_PORT : process.env.MARKET_TEST_FRONTEND_PORT)
// Refuse occupied ports before creating databases; never attach to someone else's service.
await new Promise((resolve, reject) => {
  const probe = createServer()
  probe.once('error', reject)
  probe.listen(port, '127.0.0.1', () => probe.close(resolve))
})
const command = backend ? process.env.MARKET_TEST_PYTHON || `${root}backend/.venv/bin/python` : process.execPath
const args = backend ? ['-m', 'backend.scripts.market_browser_test', '--port', String(port)] : ['frontend/scripts/market-demo.mjs']
const child = spawn(command, args, { cwd: root, detached: true, stdio: 'inherit', env: { ...process.env,
  PYTHONDONTWRITEBYTECODE: '1', MARKET_DEMO_BACKEND_PORT: process.env.MARKET_TEST_BACKEND_PORT,
  MARKET_DEMO_FRONTEND_PORT: process.env.MARKET_TEST_FRONTEND_PORT } })
let stopping = false
for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => {
  if (stopping) return
  stopping = true
  child.kill(backend ? 'SIGTERM' : 'SIGINT')
})
child.on('error', error => { console.error(error.message); process.exitCode = 1 })
child.on('exit', code => { process.exitCode = stopping ? 0 : code || 1 })
