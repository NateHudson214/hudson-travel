import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { projectCandles, projectIndicators, createMarketChart } from './marketChart.js'
import { createEquityChart } from './equityChart.js'
import { evidenceRows, historicalIndicators } from './marketWorkstation.js'
const fixture = JSON.parse(readFileSync(new URL('../../../evidence/assignment4-part2-step4/controlled-backtest.json', import.meta.url))).run
const rows = evidenceRows(fixture.snapshot.candles), points = historicalIndicators(fixture.result.decisions)

test('backend SMA ratios and crossings align with completed bars, without treating markers as fills', () => {
  const base = projectCandles(rows), projected = projectIndicators(points, base.metadata)
  assert.equal(projected.fast[0].value, 3)
  assert.equal(projected.slow[0].value, undefined)
  assert.equal(projected.markers.length, 3)
  assert.equal(fixture.result.fills.length, 2)
  assert.deepEqual(projected.markers.map(m => m.shape), ['arrowUp', 'arrowDown', 'arrowUp'])
})

test('duplicate delivery is deduplicated and unmatched revisions or provisional heads have no overlay', () => {
  const base = projectCandles(rows), duplicate = projectIndicators([...points, ...points], base.metadata)
  assert.equal(duplicate.fast.length, rows.length)
  const revised = structuredClone(rows); revised[2].revision++
  const changed = projectIndicators(points, projectCandles(revised).metadata)
  assert.equal(changed.markers.length, 2)
  const provisional = structuredClone(rows); provisional[2].observation.complete = false
  assert.equal(projectIndicators(points, projectCandles(provisional).metadata).markers.length, 2)
})

function harness() {
  const frames = new Map(), series = [], calls = { removed: 0, unsubscribed: 0, detached: 0, fitted: 0, resized: [] }, container = {}
  let resize, crosshair, frameId = 0, markers = []
  const observer = { observe() {}, disconnects: 0, disconnect() { this.disconnects++ } }
  const chart = { addSeries(type, options, pane) {
    const s = { type, options, pane, data: [], setData(data) { this.data.push(data) }, applyOptions(next) { this.options = next } }
    series.push(s); return s
  }, panes: () => [{ setStretchFactor() {} }, { setStretchFactor() {} }],
  subscribeCrosshairMove(handler) { crosshair = handler }, unsubscribeCrosshairMove() { calls.unsubscribed++ },
  remove() { calls.removed++ }, resize(...value) { calls.resized.push(value) },
  timeScale: () => ({ getVisibleRange: () => null, getVisibleLogicalRange: () => null, fitContent() { calls.fitted++ } }) }
  const common = { container, createChart: () => chart, observeResize: callback => { resize = callback; return observer },
    requestFrame: callback => { frames.set(++frameId, callback); return frameId }, cancelFrame: id => frames.delete(id) }
  return { common, chart, series, calls, observer, frames, hover: value => crosshair?.(value),
    resize: size => resize([{ target: container, contentRect: size }]),
    createMarkers: () => ({ setMarkers(value) { markers = value }, detach() { calls.detached++ } }),
    markers: () => markers, flush() { const values = [...frames.values()]; frames.clear(); values.forEach(fn => fn()) } }
}

test('SMA lines use the price pane, markers replace after revision, and overlay refresh preserves zoom', () => {
  const h = harness()
  const controller = createMarketChart({ ...h.common, candlestickType: 'candle', histogramType: 'volume', lineType: 'line', createMarkers: h.createMarkers })
  controller.setRows(rows, 'historical', points, 1, 2); h.flush()
  assert.deepEqual(h.series.map(s => s.pane), [0, 1, 0, 0])
  assert.equal(h.series[2].options.title, 'SMA 1'); assert.equal(h.markers().length, 3)
  controller.setRows(rows, 'historical', [], 1, 2); h.flush()
  assert.deepEqual(h.markers(), []); assert.equal(h.calls.fitted, 1)
  assert.equal(h.series[0].data.length, 1)
  controller.setRows(rows, 'historical', points, 1, 2)
  controller.dispose(); controller.dispose(); h.flush(); h.hover({ time: 1 })
  assert.equal(h.calls.detached, 1); assert.equal(h.calls.removed, 1); assert.equal(h.calls.unsubscribed, 1)
  assert.equal(h.observer.disconnects, 1); assert.equal(h.frames.size, 0)
})

test('equity chart plots close-sampled points once, resizes, and cleans up scheduled work', () => {
  const h = harness(), controller = createEquityChart({ ...h.common, lineType: 'line' })
  controller.setPoints(fixture.result.equity); h.flush()
  assert.equal(h.series[0].data[0].at(-1).value, 10008)
  controller.setPoints(structuredClone(fixture.result.equity)); h.flush()
  assert.equal(h.series[0].data.length, 1); assert.equal(h.calls.fitted, 1)
  h.resize({ width: 400, height: 260 }); assert.deepEqual(h.calls.resized, [[400, 260]])
  controller.setPoints(fixture.result.equity); controller.dispose(); h.flush()
  h.resize({ width: 600, height: 300 })
  assert.equal(h.calls.resized.length, 1); assert.equal(h.calls.removed, 1); assert.equal(h.observer.disconnects, 1)
})

test('unplottable equity removes the chart but never rounds or rewrites exact values', () => {
  const h = harness(), errors = [], controller = createEquityChart({ ...h.common, lineType: 'line', onError: value => errors.push(value) })
  const input = structuredClone(fixture.result.equity); input[0].valuation.equity = '1e1000'
  controller.setPoints(input); h.flush()
  assert.equal(errors.length, 1); assert.equal(h.calls.removed, 1); assert.equal(input[0].valuation.equity, '1e1000')
})
