// Close-sampled modeled equity only; exact currency strings stay in the table.
export function createEquityChart({ container, createChart, lineType,
  observeResize = callback => new ResizeObserver(callback), requestFrame = requestAnimationFrame,
  cancelFrame = cancelAnimationFrame, onError = () => {} }) {
  let chart, observer, series, frame = null, pending = [], disposed = false, signature = null
  const dispose = () => {
    if (disposed) return
    disposed = true
    if (frame !== null) cancelFrame(frame)
    observer?.disconnect(); chart?.remove()
  }
  try {
    chart = createChart(container, { layout: { background: { type: 'solid', color: '#ffffff' }, textColor: '#29473f', attributionLogo: true },
      timeScale: { timeVisible: true, secondsVisible: false } })
    series = chart.addSeries(lineType, { title: 'Modeled equity (USD)', color: '#237c63', lineWidth: 2, priceLineVisible: false })
    observer = observeResize(entries => {
      const size = entries.find(e => e.target === container)?.contentRect
      if (!disposed && size?.width > 0 && size.height > 0) chart.resize(Math.floor(size.width), Math.floor(size.height))
    })
    observer.observe(container)
  } catch (error) { dispose(); throw error }
  return {
    setPoints(points) {
      if (disposed) return
      pending = points
      if (frame !== null) return
      frame = requestFrame(() => {
        frame = null
        if (disposed) return
        try {
          const data = pending.map(point => ({ time: Date.parse(point.modeled_at) / 1000, value: Number(point.valuation.equity) }))
          if (data.some((p, i) => !Number.isFinite(p.time) || !Number.isFinite(p.value) || (i && p.time <= data[i - 1].time))) throw new Error('Invalid equity plot')
          const next = JSON.stringify(data)
          if (next === signature) return
          signature = next
          series.setData(data); if (data.length) chart.timeScale().fitContent()
        } catch { onError('Equity chart unavailable. Exact results remain in the equity table.'); dispose() }
      })
    }, dispose,
  }
}
