import test from 'node:test'
import assert from 'node:assert/strict'
import { createMarketClient, marketAge, marketUrl } from './market.js'

const url = 'ws://localhost:5173/api/market/ws'
const start = '2026-11-11T15:00:00Z'
const candleId = JSON.stringify(['yahoo finance', 'AAPL', 60, '2026-11-11T15:00:00+00:00'])
function row(sequence = 1, revision = 1, changes = {}) {
  return { type: 'observation', mode: 'replay', sequence, revision, candle_id: candleId, outcome: 'accepted',
    observation: { observation_id: `id${sequence}`, source: 'yahoo finance', symbol: 'AAPL', interval_seconds: 60,
      candle_start: start, received_at: '2026-11-11T15:01:01Z', source_time: null,
      open: '100', high: '105', low: '99', close: '102', volume: 20, complete: false,
      completion_basis: 'unknown', completion_evidence_time: null }, ...changes }
}
const hello = (after = 0, through = 1) => ({ type: 'connected', protocol_version: 1, symbol: 'AAPL',
  connection_status: 'connected', after_sequence: after, replay_through: through })
const status = (provider_status = 'available') => ({ type: 'status', symbol: 'AAPL', source: 'yahoo finance',
  connection_status: 'connected', provider_status, provider_reason: provider_status === 'unavailable' ? 'timeout' : null,
  storage_status: 'available', runtime_error: null, freshness: { timeliness: 'unknown',
    as_of: '2026-11-11T15:01:05Z', latest_candle_start: start, last_received_at: '2026-11-11T15:01:01Z',
    source_time: null, candle_age_seconds: 65, receipt_age_seconds: 4, provider_update_age_seconds: null } })

function harness(options = {}) {
  const sockets = [], timers = new Map(), stored = new Map(), snapshots = []
  let id = 0
  const storage = { getItem: key => stored.get(key) ?? null, setItem: (key, value) => stored.set(key, value) }
  const config = { url, storage, now: () => 1000,
    setTimer: (fn, delay) => { timers.set(++id, { fn, delay }); return id }, clearTimer: key => timers.delete(key),
    socketFactory: address => {
      const socket = { address, closes: 0, close() { this.closes++ }, message(frame) { this.onmessage?.({ data: JSON.stringify(frame) }) } }
      sockets.push(socket)
      return socket
    }, onChange: snapshot => snapshots.push(snapshot), ...options }
  const controller = createMarketClient(config)
  function runTimer(delay) {
    const entry = [...timers].find(([, timer]) => timer.delay === delay)
    assert.ok(entry, `Missing ${delay} ms timer`)
    timers.delete(entry[0]); entry[1].fn()
  }
  return { controller, sockets, timers, stored, snapshots, config, storage, runTimer,
    state: () => snapshots.at(-1), socket: () => sockets.at(-1) }
}

test('URL uses the page origin and secure WebSocket protocol without hash/query', () => {
  assert.equal(marketUrl({ href: 'https://example.test/app?x=1#market' }).href, 'wss://example.test/api/market/ws')
  assert.equal(marketUrl({ href: 'http://localhost:5173/#market' }).href, url)
})

test('startup is explicit and a handshake, not socket creation, establishes connection', () => {
  const h = harness()
  assert.equal(h.sockets.length, 0)
  h.controller.start(); h.controller.start()
  assert.equal(h.sockets.length, 1)
  assert.equal(h.state().connection, 'connecting')
  h.socket().message(hello())
  assert.equal(h.state().connection, 'connected')
  assert.equal(h.state().phase, 'replaying')
})

test('replay and live revisions replace values; audit outcomes advance cursor without changing candles', () => {
  const h = harness(); h.controller.start(); h.socket().message(hello())
  h.socket().message(row())
  h.socket().message({ type: 'replay_complete', cursor: 1 })
  const revision = row(2, 2, { mode: 'live' }); revision.observation.volume = 25
  h.socket().message(revision)
  for (const [index, outcome] of ['duplicate', 'stale', 'incomplete_regression'].entries()) {
    h.socket().message(row(index + 3, 2, { mode: 'live', outcome }))
  }
  assert.equal(h.state().candles[0].observation.volume, 25)
  assert.equal(h.state().candles[0].revision, 2)
  assert.equal(h.state().cursor, 5)
  assert.equal(h.state().phase, 'live')
})

test('redelivery cannot rewind state or increment revisions', () => {
  const h = harness(); h.controller.start(); h.socket().message(hello(0, 2))
  h.socket().message(row()); h.socket().message(row(2, 2)); h.socket().message(row())
  assert.equal(h.state().cursor, 2)
  assert.equal(h.state().candles[0].revision, 2)
})

test('late historical candles sort by source opening time independently of receipt order', () => {
  const h = harness(); h.controller.start(); h.socket().message(hello(0, 2)); h.socket().message(row())
  const old = row(2)
  old.observation.candle_start = '2026-11-11T14:59:00Z'
  old.candle_id = JSON.stringify(['yahoo finance', 'AAPL', 60, old.observation.candle_start])
  h.socket().message(old)
  assert.deepEqual(h.state().candles.map(c => c.sequence), [2, 1])
})

test('checkpoint atomically saves candle state with its global cursor and reload resumes it', () => {
  const h = harness(); h.controller.start(); h.socket().message(hello(0, 3)); h.socket().message(row())
  assert.equal(h.stored.size, 0)
  h.socket().message({ type: 'replay_complete', cursor: 3 })
  const saved = JSON.parse([...h.stored.values()][0])
  assert.equal(saved.cursor, 3); assert.equal(saved.candles[0].sequence, 1)
  const restored = harness({ storage: h.storage })
  assert.equal(restored.state().candles.length, 1)
  restored.controller.start()
  assert.match(restored.socket().address, /after_sequence=3$/)
  restored.socket().message(hello(3, 3)); restored.socket().message({ type: 'replay_complete', cursor: 3 })
  restored.socket().message(row(4, 2, { mode: 'live' }))
  assert.equal(restored.state().candles[0].revision, 2)
})

test('disconnect mid-replay resumes applied in-memory state and cursor together', () => {
  const h = harness(); h.controller.start(); h.socket().message(hello(0, 5)); h.socket().message(row())
  h.socket().onclose({ code: 1006 })
  assert.equal(h.state().connection, 'reconnecting')
  h.runTimer(1000)
  assert.match(h.socket().address, /after_sequence=1$/)
  h.socket().message(hello(1, 5)); h.socket().message(row(2, 2))
  assert.equal(h.state().candles[0].revision, 2)
})

test('storage write failure leaves the previous snapshot consistent and live memory usable', () => {
  const h = harness(); h.controller.start(); h.socket().message(hello()); h.socket().message(row())
  h.socket().message({ type: 'replay_complete', cursor: 1 })
  const previous = [...h.stored.values()][0]
  h.storage.setItem = () => { throw new Error('quota') }
  h.socket().message(row(2, 2, { mode: 'live' })); h.socket().message({ type: 'checkpoint', cursor: 2 })
  assert.equal([...h.stored.values()][0], previous)
  assert.equal(h.state().cursor, 2)
  assert.match(h.state().cacheWarning, /could not be saved/)
})

test('invalid saved state or mismatched candle/cursor starts replay at zero', () => {
  for (const raw of ['{', JSON.stringify({ version: 1, scope: url, symbol: 'AAPL', cursor: 0, candles: [row()] }),
    JSON.stringify({ version: 99, scope: url, symbol: 'AAPL', cursor: 999, candles: [] })]) {
    const h = harness({ storage: { getItem: () => raw, setItem() {} } }); h.controller.start()
    assert.match(h.socket().address, /after_sequence=0$/)
    assert.equal(h.state().candles.length, 0)
    assert.match(h.state().cacheWarning, /Replaying from the beginning/)
  }
})

test('unavailable browser storage never blocks connecting or applying observations', () => {
  const h = harness({ storage: { getItem() { throw new Error('blocked') }, setItem() { throw new Error('blocked') } } })
  h.controller.start(); h.socket().message(hello()); h.socket().message(row())
  h.socket().message({ type: 'replay_complete', cursor: 1 })
  assert.equal(h.state().phase, 'live'); assert.equal(h.state().candles.length, 1)
})

test('provider outage leaves socket connected and candles visible with unknown update age', () => {
  const h = harness(); h.controller.start(); h.socket().message(hello()); h.socket().message(row())
  h.socket().message(status('unavailable'))
  assert.equal(h.state().connection, 'connected')
  assert.equal(h.state().status.provider_status, 'unavailable')
  assert.equal(h.state().candles.length, 1)
  assert.equal(marketAge(h.state().status, 1000, 6000, 'receipt_age_seconds'), '9 s')
  assert.equal(marketAge(h.state().status, 1000, 6000, 'provider_update_age_seconds'), 'Unknown')
})

test('transport error does not invent provider unavailability and uses capped reconnect delays', () => {
  const h = harness(); h.controller.start()
  for (const delay of [1000, 2000, 4000, 8000, 15000, 15000]) {
    h.socket().onerror()
    assert.equal(h.state().status, null)
    h.runTimer(delay)
  }
  assert.equal(h.sockets.length, 7)
})

test('handshake/heartbeat watchdog closes stalled transport and reconnects', () => {
  const h = harness(); h.controller.start(); const first = h.socket()
  h.runTimer(15000)
  assert.equal(first.closes, 1); assert.equal(h.state().connection, 'reconnecting')
  h.runTimer(1000); assert.equal(h.sockets.length, 2)
})

test('stop cancels timers, closes socket once, saves state and ignores late events', () => {
  const h = harness(); h.controller.start(); const first = h.socket(), late = first.onmessage
  first.message(hello()); first.message(row())
  h.controller.stop()
  const count = h.snapshots.length
  late({ data: JSON.stringify(row(2, 2)) })
  assert.equal(h.snapshots.length, count)
  assert.equal(h.timers.size, 0); assert.equal(first.closes, 1)
  assert.equal(h.state().connection, 'disconnected')
  assert.equal(JSON.parse([...h.stored.values()][0]).cursor, 1)
})

test('dispose during backoff cancels reconnect and prevents later work', () => {
  const h = harness(); h.controller.start(); h.socket().onclose({ code: 1006 })
  h.controller.dispose(); const count = h.snapshots.length
  assert.equal(h.timers.size, 0)
  h.controller.start(); h.controller.rebuild(); h.controller.stop()
  assert.equal(h.snapshots.length, count); assert.equal(h.sockets.length, 1)
})

test('cursor-ahead requires an explicit rebuild which clears only the market snapshot', () => {
  const h = harness(); h.stored.set('other application', 'preserve')
  h.controller.start(); h.socket().message({ type: 'error', reason: 'cursor_ahead' })
  assert.equal(h.state().active, false); assert.equal(h.timers.size, 0)
  assert.match(h.state().error, /Rebuild/)
  h.controller.rebuild()
  assert.match(h.socket().address, /after_sequence=0$/)
  assert.equal(h.stored.get('other application'), 'preserve')
})

test('temporary server error reconnects without erasing applied state', () => {
  const h = harness(); h.controller.start(); h.socket().message(hello()); h.socket().message(row())
  h.socket().message({ type: 'error', reason: 'storage_unavailable' })
  assert.equal(h.state().candles.length, 1); h.runTimer(1000)
  assert.match(h.socket().address, /after_sequence=1$/)
})

test('protocol violations cannot advance state/cursor and stop automatic retries', () => {
  const violations = [
    h => h.socket().message(row()),
    h => h.socket().message({ ...hello(), protocol_version: 2 }),
    h => { h.socket().message(hello()); h.socket().message(row(2)) },
    h => { h.socket().message(hello()); h.socket().message(row(1, 3)) },
    h => { h.socket().message(hello()); h.socket().message({ type: 'checkpoint', cursor: 10 }) },
    h => { h.socket().message(hello()); h.socket().message({ type: 'replay_complete', cursor: 2 }) },
    h => { h.socket().message(hello()); const invalid = row(); invalid.observation.source = 'fake'; h.socket().message(invalid) },
    h => { h.socket().message(hello()); const invalid = status(); invalid.freshness.provider_update_age_seconds = 2; h.socket().message(invalid) },
    h => h.socket().onmessage({ data: '{' }),
  ]
  for (const violate of violations) {
    const h = harness(); h.controller.start(); violate(h)
    assert.equal(h.state().connection, 'error'); assert.equal(h.state().cursor, 0)
    assert.equal(h.state().candles.length, 0); assert.equal(h.timers.size, 0)
  }
})

test('old socket callbacks cannot affect a replacement connection', () => {
  const h = harness(); h.controller.start(); const late = h.socket().onmessage
  h.socket().onerror(); h.runTimer(1000)
  late({ data: JSON.stringify(hello()) })
  assert.equal(h.state().connection, 'reconnecting')
  h.socket().message(hello()); assert.equal(h.state().connection, 'connected')
})

test('age formatting retains unknown values and flags clock skew', () => {
  assert.equal(marketAge(null, null, 100, 'candle_age_seconds'), 'Unknown')
  assert.equal(marketAge(status(), 1000, 6000, 'candle_age_seconds'), '1 min 10 s')
  const skew = status(); skew.freshness.candle_age_seconds = -20
  assert.match(marketAge(skew, 1000, 1000, 'candle_age_seconds'), /Clock skew/)
})
