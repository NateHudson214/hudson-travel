// Explicit test harness only. Never imported by the normal Vite configuration.
import { createServer } from 'vite'
import process from 'node:process'
import { mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('..', import.meta.url))
const cacheDir = await mkdtemp(join(tmpdir(), 'market-demo-vite-'))
const backendPort = Number(process.env.MARKET_DEMO_BACKEND_PORT ?? 8767)
const port = Number(process.env.MARKET_DEMO_FRONTEND_PORT ?? 5188)
const target = `http://127.0.0.1:${backendPort}`
const banner = `<aside style="position:sticky;top:0;z-index:10000;padding:12px;background:#fff2bf;color:#3b3000;font:14px sans-serif">
<strong>CONTROLLED COURSEWORK DEMO — SYNTHETIC PRICES. NOT LIVE YAHOO DATA.</strong><br>
<button data-market-demo="outage">Simulate feed unavailable</button>
<button data-market-demo="recover">Restore controlled feed</button>
<button data-market-demo="revise">Apply late candle and revisions</button>
<button data-market-demo="restart">Restart service and replay</button>
<span id="market-demo-feedback" role="status"></span></aside>
<script>document.addEventListener('click', async event => {
  const action = event.target.dataset.marketDemo;
  if (!action) return;
  const feedback = document.getElementById('market-demo-feedback');
  try {
    const response = await fetch('/api/market-demo/' + action, {method:'POST'});
    if (!response.ok) throw new Error();
    feedback.textContent = 'Controlled action applied: ' + action + '. Allow the next two-second poll.';
  } catch { feedback.textContent = 'Controlled action failed.'; }
});</script>`
let server
try {
  server = await createServer({ root, configFile: join(root, 'vite.config.js'), configLoader: 'runner', cacheDir,
    server: { host: '127.0.0.1', port, strictPort: true,
      proxy: { '/api/market/ws': { target, ws: true }, '/api/market-demo': target, '/api': target } },
    plugins: [{ name: 'explicit-controlled-market-demo',
      transformIndexHtml: html => html.replace('<body>', `<body>${banner}`) }],
  })
  await server.listen()
  console.log(`CONTROLLED DEMO: http://127.0.0.1:${port}/#market`)
} catch (error) {
  await rm(cacheDir, { recursive: true, force: true })
  throw error
}
let closing = false
async function close() {
  if (closing) return
  closing = true
  try { await server.close() } finally { await rm(cacheDir, { recursive: true, force: true }) }
  process.exit(0)
}
process.on('SIGINT', close)
process.on('SIGTERM', close)
