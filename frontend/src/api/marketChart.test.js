import test from 'node:test'
import assert from 'node:assert/strict'
import { createMarketChart, projectCandles } from './marketChart.js'

function row(sequence = 1, revision = 1, changes = {}) {
  return { sequence, revision, outcome: 'accepted', candle_id: `c${sequence}`,
    observation: { observation_id: `o${sequence}`, candle_start: '2026-11-12T15:00:00Z',
      open: '100', high: '105', low: '99', close: '102', volume: 20, complete: false,
      completion_basis: 'unknown', ...changes } }
}

function harness() {
  const frames = new Map(), calls = { price: [], volume: [], panes: [], resize: [], fit: 0, remove: 0,
    ranges: [], logicalRanges: [], unsubscribed: null }, container = {}
  let callback, inspect, counter = 0
  const scale = {
    visible: null, logical: null,
    getVisibleRange() { return this.visible }, getVisibleLogicalRange() { return this.logical },
    fitContent() { calls.fit++ }, setVisibleRange(range) { calls.ranges.push(range) },
    setVisibleLogicalRange(range) { calls.logicalRanges.push(range) },
  }
  const price = { setData: data => calls.price.push(data) }, volume = { setData: data => calls.volume.push(data) }
  const chart = { addSeries(type, options, pane) { calls.panes.push(pane); return pane === 0 ? price : volume },
    panes: () => [{ setStretchFactor() {} }, { setStretchFactor() {} }],
    subscribeCrosshairMove(handler) { inspect = handler },
    unsubscribeCrosshairMove(handler) { calls.unsubscribed = handler },
    remove() { calls.remove++ }, resize: (...size) => calls.resize.push(size), timeScale: () => scale }
  const observer = { observe(target) { assert.equal(target, container) }, disconnects: 0,
    disconnect() { this.disconnects++ } }
  const selected = [], errors = []
  const controller = createMarketChart({ container, createChart: () => chart,
    candlestickType: 'price', histogramType: 'volume',
    observeResize: handler => { callback = handler; return observer },
    requestFrame: handler => { frames.set(++counter, handler); return counter }, cancelFrame: id => frames.delete(id),
    onInspect: value => selected.push(value), onError: value => errors.push(value) })
  return { controller, calls, scale, price, volume, frames, observer, selected, errors,
    hover: event => inspect(event), resize: (width, height) => callback([{ target: container, contentRect: { width, height } }]),
    flush() { const pending = [...frames.values()]; frames.clear(); pending.forEach(handler => handler()) } }
}

test('projection aligns both panes by source time, handles late arrivals and ignores audit rows', () => {
  const later = row(1, 1, { candle_start: '2026-11-12T15:01:00Z' })
  const earlier = row(2), rejected = { ...row(3), outcome: 'stale' }
  const data = projectCandles([later, rejected, earlier])
  assert.deepEqual(data.candles.map(c => c.time), data.volume.map(v => v.time))
  assert.ok(data.candles[0].time < data.candles[1].time)
  assert.equal(data.candles.length, 2)
})

test('duplicate timestamps and revised candles produce a single corrected volume snapshot', () => {
  const data = projectCandles([row(), row(2, 2, { volume: 25, close: '103' }), row()])
  assert.equal(data.candles.length, 1)
  assert.equal(data.candles[0].close, 103)
  assert.equal(data.volume[0].value, 25)
  assert.equal(data.metadata.values().next().value.revision, 2)
})

test('provisional styling differs from inferred completion and exact strings are untouched', () => {
  const pending = row(1, 1, { close: '102.1234567890123456789', volume: 0 })
  const snapshot = JSON.stringify(pending)
  const provisional = projectCandles([pending])
  const inferred = projectCandles([row(2, 2, { complete: true, completion_basis: 'successor_observed' })])
  assert.notEqual(provisional.candles[0].borderColor, inferred.candles[0].borderColor)
  assert.equal(provisional.volume[0].value, 0)
  assert.equal(JSON.stringify(pending), snapshot)
  assert.equal(provisional.metadata.values().next().value.observation.close, pending.observation.close)
})

test('invalid chart numbers fail visibly rather than making invented points', () => {
  for (const changes of [{ open: 'Infinity' }, { volume: -1 }, { candle_start: 'broken' }]) {
    assert.throws(() => projectCandles([row(1, 1, changes)]))
  }
})

test('one shared chart creates price and volume in separate panes and batches replay paints', () => {
  const h = harness()
  h.controller.setRows([row()], 'replaying')
  h.controller.setRows([row(), row(2, 1, { candle_start: '2026-11-12T15:01:00Z' })], 'replaying')
  assert.equal(h.frames.size, 1)
  h.flush()
  assert.deepEqual(h.calls.panes, [0, 1])
  assert.equal(h.calls.price.length, 1); assert.equal(h.calls.volume.length, 1)
  assert.equal(h.calls.price[0].length, 2)
  assert.equal(h.calls.fit, 1)
})

test('unchanged snapshots do not repaint or reset zoom; replay completion fits once', () => {
  const h = harness(); h.controller.setRows([row()], 'replaying'); h.flush()
  h.controller.setRows([row()], 'replaying'); h.flush()
  assert.equal(h.calls.price.length, 1); assert.equal(h.calls.fit, 1)
  h.controller.setRows([row()], 'live'); h.flush()
  assert.equal(h.calls.price.length, 1); assert.equal(h.calls.fit, 2)
  h.controller.setRows([row()], 'live'); h.flush()
  assert.equal(h.calls.fit, 2)
})

test('late insertion and historical correction preserve a user-selected time window', () => {
  const h = harness(); h.controller.setRows([row()], 'live'); h.flush()
  h.scale.visible = { from: 1794490000, to: 1794490050 }
  h.scale.logical = { from: -8, to: -1 }
  h.controller.setRows([row(2, 2), row(3, 1, { candle_start: '2026-11-12T14:59:00Z' })], 'live'); h.flush()
  assert.deepEqual(h.calls.ranges[0], h.scale.visible)
  assert.equal(h.calls.fit, 1)
})

test('new candles follow the right edge only when the user was following it', () => {
  const h = harness(); h.controller.setRows([row()], 'live'); h.flush()
  h.scale.logical = { from: -5, to: 2 }
  h.controller.setRows([row(), row(2, 1, { candle_start: '2026-11-12T15:01:00Z' })], 'live'); h.flush()
  assert.deepEqual(h.calls.logicalRanges[0], { from: -4, to: 3 })
})

test('crosshair metadata retains identity, revision and completion without changing state', () => {
  const h = harness(), record = row(1, 3, { complete: true, completion_basis: 'successor_observed' })
  h.controller.setRows([record], 'live'); h.flush()
  h.hover({ time: Date.parse(record.observation.candle_start) / 1000 })
  assert.equal(h.selected.at(-1), record)
  const corrected = row(2, 4, { complete: true, completion_basis: 'successor_observed', volume: 25 })
  h.controller.setRows([corrected], 'live'); h.flush()
  assert.equal(h.selected.at(-1).revision, 4)
  assert.equal(h.selected.at(-1).observation.volume, 25)
  h.hover({}); assert.equal(h.selected.at(-1), null)
})

test('resize ignores hidden/zero-sized containers and stops after disposal', () => {
  const h = harness()
  h.resize(0, 500); h.resize(400, 0); assert.equal(h.calls.resize.length, 0)
  h.resize(799.8, 450.2); assert.deepEqual(h.calls.resize[0], [799, 450])
  h.controller.dispose(); h.resize(100, 100)
  assert.equal(h.calls.resize.length, 1)
})

test('cleanup cancels pending paint, detaches crosshair and removes the chart once', () => {
  const h = harness(); h.controller.setRows([row()], 'live')
  h.controller.dispose(); h.controller.dispose(); h.controller.setRows([row()], 'live'); h.controller.fit()
  h.flush(); h.hover({ time: 1 })
  assert.equal(h.frames.size, 0); assert.equal(h.calls.price.length, 0)
  assert.equal(h.observer.disconnects, 1); assert.equal(h.calls.remove, 1)
  assert.equal(typeof h.calls.unsubscribed, 'function')
  assert.equal(h.selected.length, 0)
})

test('a render failure removes both panes and reports fallback to the table', () => {
  const h = harness(); h.volume.setData = () => { throw new Error('canvas failure') }
  h.controller.setRows([row()], 'live'); h.flush()
  assert.equal(h.errors.length, 1); assert.match(h.errors[0], /table/)
  assert.equal(h.calls.remove, 1); assert.equal(h.observer.disconnects, 1)
})

test('empty history clears both panes and does not fit invented candles', () => {
  const h = harness(); h.controller.setRows([], 'cached'); h.flush()
  assert.deepEqual(h.calls.price[0], []); assert.deepEqual(h.calls.volume[0], [])
  assert.equal(h.calls.fit, 0)
  h.controller.setRows([row()], 'live'); h.flush()
  h.controller.setRows([], 'replaying'); h.flush()
  assert.deepEqual(h.calls.price.at(-1), []); assert.deepEqual(h.calls.volume.at(-1), [])
})
