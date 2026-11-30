import { plotRatio } from './marketWorkstation.js'

// Presentation only. Never changes observations, revisions, or replay cursors.
export function projectCandles(rows) {
  const byTime = new Map()
  for (const row of rows) {
    if (row.outcome !== 'accepted') continue
    const o = row.observation
    const time = Date.parse(o.candle_start) / 1000
    const prices = ['open', 'high', 'low', 'close'].map(key => Number(o[key]))
    if (!Number.isFinite(time) || prices.some(value => !Number.isFinite(value) || value < 0) ||
        !Number.isSafeInteger(o.volume) || o.volume < 0) throw new Error('Unplottable market data')
    const previous = byTime.get(time)
    if (!previous || row.revision > previous.revision ||
        (row.revision === previous.revision && row.sequence > previous.sequence)) byTime.set(time, row)
  }
  const sorted = [...byTime].sort(([a], [b]) => a - b)
  const candles = [], volume = [], metadata = new Map()
  for (const [time, row] of sorted) {
    const o = row.observation
    const up = Number(o.close) >= Number(o.open)
    const color = up ? '#237c63' : '#b64b50'
    const faded = up ? 'rgba(35,124,99,0.45)' : 'rgba(182,75,80,0.45)'
    candles.push({ time, open: Number(o.open), high: Number(o.high), low: Number(o.low), close: Number(o.close),
      color: o.complete ? color : faded, borderColor: o.complete ? color : '#a56b13',
      wickColor: o.complete ? color : '#a56b13' })
    volume.push({ time, value: o.volume, color: o.complete ? color : faded })
    metadata.set(time, row)
  }
  return { candles, volume, metadata,
    signature: JSON.stringify(sorted.map(([time, row]) => [time, row.revision, row.sequence, row.observation])) }
}

export function projectIndicators(points, metadata) {
  const fast = [], slow = [], markers = [], seen = new Set()
  for (const point of [...points].sort((a, b) => Date.parse(a.candle_start) - Date.parse(b.candle_start))) {
    const time = Date.parse(point.candle_start) / 1000, row = metadata.get(time)
    if (!row || !row.observation.complete || row.sequence !== point.sequence || row.revision !== point.revision || seen.has(time)) continue
    seen.add(time)
    for (const [key, output] of [['fast_exact', fast], ['slow_exact', slow]]) {
      const value = plotRatio(point[key])
      output.push(value === null ? { time } : { time, value })
    }
    if (point.crossover) markers.push({ time, position: point.crossover === 'bullish' ? 'belowBar' : 'aboveBar',
      shape: point.crossover === 'bullish' ? 'arrowUp' : 'arrowDown',
      color: point.crossover === 'bullish' ? '#6945b5' : '#a85c10', text: point.crossover === 'bullish' ? 'Bullish cross' : 'Bearish cross' })
  }
  return { fast, slow, markers }
}

export function createMarketChart({ container, createChart, candlestickType, histogramType, lineType = null, createMarkers = null,
  observeResize = callback => new ResizeObserver(callback),
  requestFrame = requestAnimationFrame, cancelFrame = cancelAnimationFrame,
  onInspect = () => {}, onError = () => {},
}) {
  let chart, observer, candleSeries, volumeSeries, fastSeries, slowSeries, markerPlugin, frame = null, pending = null
  let disposed = false, previousSignature = null, previousCount = 0, previousPhase = null
  let metadata = new Map(), selectedTime = null, previousOverlay = null
  function inspect(event) {
    if (!disposed) { selectedTime = event.time ?? null; onInspect(metadata.get(selectedTime) ?? null) }
  }
  function dispose() {
    if (disposed) return
    disposed = true
    if (frame !== null) cancelFrame(frame)
    frame = pending = null
    observer?.disconnect()
    markerPlugin?.detach()
    if (chart) { chart.unsubscribeCrosshairMove(inspect); chart.remove() }
    metadata.clear()
  }
  try {
    chart = createChart(container, {
      autoSize: false,
      layout: { background: { type: 'solid', color: '#ffffff' }, textColor: '#29473f', attributionLogo: true,
        panes: { separatorColor: '#d9e3de', separatorHoverColor: '#aec6ba', enableResize: true } },
      grid: { vertLines: { color: '#edf2ef' }, horzLines: { color: '#edf2ef' } },
      timeScale: { timeVisible: true, secondsVisible: false, rightOffset: 2 },
      localization: { timeFormatter: time => new Date(time * 1000).toISOString().replace('T', ' ').slice(0, 16) + ' UTC' },
    })
    candleSeries = chart.addSeries(candlestickType, { title: 'Price', priceLineVisible: false }, 0)
    volumeSeries = chart.addSeries(histogramType, { title: 'Volume', priceFormat: { type: 'volume' },
      priceLineVisible: false }, 1)
    if (lineType) {
      fastSeries = chart.addSeries(lineType, { title: 'Fast SMA', color: '#6945b5', lineWidth: 2, priceLineVisible: false }, 0)
      slowSeries = chart.addSeries(lineType, { title: 'Slow SMA', color: '#a85c10', lineWidth: 2, priceLineVisible: false }, 0)
    }
    if (createMarkers) markerPlugin = createMarkers(candleSeries, [])
    chart.panes()[0].setStretchFactor(3)
    chart.panes()[1].setStretchFactor(1)
    chart.subscribeCrosshairMove(inspect)
    observer = observeResize(entries => {
      if (disposed) return
      const size = entries.find(entry => entry.target === container)?.contentRect
      if (size?.width > 0 && size?.height > 0) chart.resize(Math.floor(size.width), Math.floor(size.height))
    })
    observer.observe(container)
  } catch (error) { dispose(); throw error }

  function paint() {
    frame = null
    if (disposed || !pending) return
    const { rows, phase, indicators, fast, slow } = pending
    pending = null
    try {
      const data = projectCandles(rows)
      const phaseChanged = previousPhase !== phase
      previousPhase = phase
      const overlay = JSON.stringify([indicators, fast, slow])
      if (data.signature === previousSignature && !phaseChanged && overlay === previousOverlay) return
      const timeScale = chart.timeScale()
      const visible = timeScale.getVisibleRange()
      const logical = timeScale.getVisibleLogicalRange()
      const following = logical && logical.to >= previousCount - 1
      if (data.signature !== previousSignature) {
        candleSeries.setData(data.candles)
        volumeSeries.setData(data.volume)
        metadata = data.metadata
        onInspect(metadata.get(selectedTime) ?? null)
      }
      if (overlay !== previousOverlay || data.signature !== previousSignature) {
        const projection = projectIndicators(indicators, data.metadata)
        fastSeries?.applyOptions({ title: `SMA ${fast}` }); slowSeries?.applyOptions({ title: `SMA ${slow}` })
        fastSeries?.setData(projection.fast); slowSeries?.setData(projection.slow)
        markerPlugin?.setMarkers(projection.markers)
      }
      if (data.candles.length && (data.signature !== previousSignature || phaseChanged)) {
        if (!previousCount || phase === 'replaying' || (phaseChanged && phase === 'live')) timeScale.fitContent()
        else if (following && logical) {
          const to = data.candles.length - 1 + 2
          timeScale.setVisibleLogicalRange({ from: to - (logical.to - logical.from), to })
        } else if (visible) timeScale.setVisibleRange(visible)
      }
      previousCount = data.candles.length
      previousSignature = data.signature
      previousOverlay = overlay
    } catch {
      onError('The charts could not display these observations. The stored table remains available.')
      dispose()
    }
  }
  return {
    setRows(rows, phase, indicators = [], fast = 5, slow = 20) {
      if (disposed) return
      pending = { rows, phase, indicators, fast, slow }
      if (frame === null) frame = requestFrame(paint)
    },
    fit() { if (!disposed && previousCount) chart.timeScale().fitContent() },
    dispose,
  }
}
