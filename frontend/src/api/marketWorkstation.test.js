import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createBacktestClient, createIndicatorClient, evidenceRows, historicalIndicators, plotRatio } from './marketWorkstation.js'
const fixture = JSON.parse(readFileSync(new URL('../../../evidence/assignment4-part2-step4/controlled-backtest.json', import.meta.url))).run
const clone = value => JSON.parse(JSON.stringify(value))
function response(value, status = 200) { return { ok: status === 200, status, json: async () => clone(value) } }
function summary(id = 'run') {
  return { ...fixture, run_id: id, status: 'completed', dataset: { ...fixture.snapshot },
    stats: fixture.result.stats, candle_count: fixture.snapshot.candles.length, eligible_count: fixture.result.processed_bars }
}
function fakeServer(transform = value => value) {
  const calls = []
  const fetcher = async (address, options) => {
    calls.push({ address, options })
    const url = new URL(address, 'http://controlled.invalid')
    if (url.pathname === '/api/market/backtests' && options.method === 'POST') return response(summary(JSON.parse(options.body).run_id))
    if (url.pathname === '/api/market/backtests') return response({ items: [{ run_id: 'run' }], next_after_sequence: 1 })
    const id = url.pathname.split('/')[4]
    if (url.pathname.endsWith('/replay')) return response({ ...summary(id), replay_equal: true })
    if (url.pathname.includes('/items/')) {
      const section = url.pathname.split('/').at(-1), offset = Number(url.searchParams.get('offset'))
      const values = section === 'candles' ? fixture.snapshot.candles : section === 'gaps' ? [] : fixture.result[section]
      return response(transform({ run_id: id, section, snapshot_hash: fixture.snapshot_hash, total: values.length,
        items: clone(values.slice(offset, offset + 100)), next_offset: offset + 100 < values.length ? offset + 100 : null }))
    }
    return response(summary(id))
  }
  return { fetcher, calls }
}
function harness(fetcher, storage = null) {
  const states = []
  const client = createBacktestClient({ fetcher, storage, onChange: value => states.push(value) })
  return { client, states, last: () => states.at(-1) }
}
function indicatorHarness(fetcher) {
  const timers = new Map(), states = [], calls = [], active = []
  let counter = 0
  const client = createIndicatorClient({ fetcher: (address, options) => {
    calls.push(JSON.parse(options.body)); active.push(options.signal); return fetcher(address, options)
  }, onChange: value => states.push(value), setTimer: handler => { timers.set(++counter, handler); return counter }, clearTimer: id => timers.delete(id) })
  return { client, states, calls, active, timers, last: () => states.at(-1),
    async flush() { const pending = [...timers.values()]; timers.clear(); await Promise.all(pending.map(fn => fn())) } }
}
const rows = evidenceRows(fixture.snapshot.candles)
function indicatorData() {
  return { cursor: 6, fast: 1, slow: 2, projection_only: true, input_hash: fixture.snapshot_hash,
    points: historicalIndicators(fixture.result.decisions) }
}

test('loads all snapshot pages atomically, preserving exact values and original receipt evidence', async () => {
  const server = fakeServer(), h = harness(server.fetcher)
  await h.client.load('run')
  assert.equal(h.last().result.meta.stats.ending_cash, '10008')
  assert.equal(h.last().result.fills[0].evidence.observation.received_at, fixture.result.fills[0].evidence.observation.received_at)
  assert.equal(h.states[0].result, null); assert.equal(server.calls.length, 8)
  assert.equal(h.last().result.equity.length, 7)
})

test('loading another run immediately clears the old account and failed selection stays clear', async () => {
  const server = fakeServer(), h = harness(server.fetcher)
  await h.client.load('run')
  const invalid = h.client.load('../not-a-run')
  assert.equal(h.last().result, null)
  await invalid
  assert.match(h.last().error, /valid saved run ID/)
})

for (const fault of ['hash', 'incomplete', 'duplicate-fill', 'cursor', 'bad-amount']) {
  test(`rejects inconsistent historical pages: ${fault}`, async () => {
    const server = fakeServer(page => {
      if (fault === 'hash') page.snapshot_hash = 'f'.repeat(64)
      if (fault === 'incomplete' && page.section === 'candles') page.items.pop()
      if (fault === 'cursor') page.next_offset = 0
      if (fault === 'duplicate-fill' && page.section === 'fills') page.items[1] = clone(page.items[0])
      if (fault === 'bad-amount' && page.section === 'equity') page.items[0].valuation.equity = 10000
      return page
    }), h = harness(server.fetcher)
    await h.client.load('run'); assert.equal(h.last().result, null); assert.ok(h.last().error)
  })
}

test('superseded load cannot replace a newer account even if its fetch ignores abort', async () => {
  let resolve
  const server = fakeServer()
  const h = harness((path, options) => path === '/api/market/backtests/old' ? new Promise(done => { resolve = done }) : server.fetcher(path, options))
  const old = h.client.load('old')
  await h.client.load('new')
  resolve(response(summary('old'))); await old
  assert.equal(h.last().result.meta.run_id, 'new')
})

test('dispose aborts active requests and ignores late completions', async () => {
  let resolve, signal
  const h = harness((path, options) => { signal = options.signal; return new Promise(done => { resolve = done }) })
  const load = h.client.load('run'), count = h.states.length
  h.client.dispose(); assert.equal(signal.aborted, true)
  resolve(response(summary())); await load
  assert.equal(h.states.length, count)
})

test('creation retry preserves the exact run ID and immutable payload despite caller edits', async () => {
  const calls = [], server = fakeServer()
  let fail = true
  const h = harness(async (path, options) => {
    if (path === '/api/market/backtests' && options.method === 'POST') {
      calls.push(options.body); if (fail) { fail = false; return response(null, 503) }
    }
    return server.fetcher(path, options)
  })
  const body = { run_id: 'run', config: { fee: '1' }, data: { kind: 'market_journal' } }
  await h.client.create(body); body.config.fee = '999'
  assert.equal(h.last().result, null)
  await h.client.retry()
  assert.equal(calls[0], calls[1]); assert.equal(h.last().result.meta.run_id, 'run')
})

test('restores only a run selection, reloads the account from the server and verifies replay', async () => {
  const server = fakeServer(), saved = []
  const h = harness(server.fetcher, { getItem: () => JSON.stringify({ version: 1, run_id: 'run' }),
    setItem: (key, value) => saved.push([key, JSON.parse(value)]) })
  await h.client.restore(); await h.client.replay()
  assert.match(h.last().replay, /matched/)
  assert.deepEqual(saved.at(-1)[1], { version: 1, run_id: 'run' })
  assert.equal(h.last().result.meta.stats.ending_cash, '10008')
})

test('malformed selection or storage failure cannot manufacture balances', async () => {
  const server = fakeServer(), h = harness(server.fetcher, { getItem: () => '{broken', setItem: () => { throw new Error('quota') } })
  await h.client.restore(); assert.equal(h.last().result, null)
  await h.client.load('run'); assert.equal(h.last().result.meta.stats.ending_cash, '10008')
})

for (const status of [404, 409, 413, 422, 503]) {
  test(`failed creation ${status} produces a visible safe error with no stale account`, async () => {
    const h = harness(async () => response(null, status))
    await h.client.create({ run_id: 'run' })
    assert.equal(h.last().result, null); assert.ok(h.last().error)
  })
}

test('indicator update debounces, validates revisions, excludes no data by itself and does not mutate heads', async () => {
  const before = JSON.stringify(rows), h = indicatorHarness(async () => response(indicatorData()))
  h.client.update(rows, 6, 1, 2); h.client.update(rows, 7, 1, 2)
  assert.equal(h.timers.size, 1); await h.flush()
  assert.equal(h.calls.length, 1); assert.equal(h.last().data.points.length, 6)
  assert.equal(JSON.stringify(rows), before)
})

test('new revisions clear lines immediately and superseded indicator responses are ignored', async () => {
  const pending = [], h = indicatorHarness(() => new Promise(resolve => pending.push(resolve)))
  h.client.update(rows, 6, 1, 2); const first = h.flush()
  const revised = clone(rows); revised[0].revision++
  h.client.update(revised, 7, 1, 2)
  assert.equal(h.last().data, null); assert.equal(h.active[0].aborted, true)
  pending[0](response(indicatorData())); await first
  assert.equal(h.last().loading, true); h.client.dispose()
})

test('duplicate or mismatched indicator points never reach the chart', async () => {
  const data = indicatorData(); data.points[0] = clone(data.points[1])
  const h = indicatorHarness(async () => response(data))
  h.client.update(rows, 6, 1, 2); await h.flush()
  assert.equal(h.last().data, null); assert.match(h.last().error, /revisions/)
})

test('indicator retry, limits and cleanup retain no late responses or pending timers', async () => {
  let failed = true
  const h = indicatorHarness(async () => { if (failed) { failed = false; return response(null, 503) } return response(indicatorData()) })
  h.client.update(rows, 6, 1, 2); await h.flush(); assert.ok(h.last().error)
  h.client.retry(); await h.flush(); assert.ok(h.last().data)
  h.client.update(rows, 6, 2, 2); assert.equal(h.last().data, null); assert.ok(h.last().error)
  h.client.update([...rows, ...Array(1000).fill(rows[0])], 6); assert.ok(h.last().error)
  h.client.update([], 0); assert.equal(h.last().loading, false)
  h.client.update(rows, 6, 1, 2); h.client.dispose(); await h.flush()
  assert.equal(h.timers.size, 0)
})

test('exact ratios are converted only for rendering and invalid chart numbers fail', () => {
  assert.equal(plotRatio('5/2'), 2.5); assert.equal(plotRatio(null), null)
  assert.throws(() => plotRatio('1/0')); assert.throws(() => plotRatio('-1'))
  assert.equal(historicalIndicators(fixture.result.decisions)[0].fast_exact, fixture.result.decisions[0].fast_exact)
})
