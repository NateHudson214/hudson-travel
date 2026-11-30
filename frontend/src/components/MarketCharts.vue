<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { createChart, CandlestickSeries, HistogramSeries, LineSeries, createSeriesMarkers } from 'lightweight-charts'
import { createMarketChart } from '../api/marketChart.js'

const props = defineProps({ rows: { type: Array, required: true }, phase: { type: String, required: true },
  indicators: { type: Array, default: () => [] }, fast: { type: Number, default: 5 }, slow: { type: Number, default: 20 },
  chartId: { type: String, default: 'market' }, title: { type: String, default: 'Price, volume and SMAs' } })
const container = ref(null), selected = ref(null), error = ref(null)
let controller
const inspected = computed(() => selected.value ?? props.rows.at(-1))
const completion = computed(() => !inspected.value?.observation.complete ? 'Provisional' :
  inspected.value.observation.completion_basis === 'successor_observed' ? 'Complete (inferred)' : 'Complete (provider reported)')
const time = computed(() => inspected.value ? new Date(inspected.value.observation.candle_start).toISOString().replace('T', ' ') : '')
onMounted(() => {
  try {
    controller = createMarketChart({ container: container.value, createChart,
      candlestickType: CandlestickSeries, histogramType: HistogramSeries, lineType: LineSeries, createMarkers: createSeriesMarkers,
      onInspect: row => { selected.value = row }, onError: message => { error.value = message } })
    controller.setRows(props.rows, props.phase, props.indicators, props.fast, props.slow)
  } catch { error.value = 'Charts are unavailable in this browser. Use the stored observations table below.' }
})
watch(() => [props.rows, props.phase, props.indicators, props.fast, props.slow],
  () => controller?.setRows(props.rows, props.phase, props.indicators, props.fast, props.slow))
onBeforeUnmount(() => controller?.dispose())
</script>

<template>
  <section class="market-charts" :aria-labelledby="`${chartId}-charts-title`">
    <div class="chart-heading">
      <h2 :id="`${chartId}-charts-title`">{{ title }}</h2>
      <button type="button" :disabled="!rows.length || !!error" @click="controller?.fit()">Fit all candles</button>
    </div>
    <p class="chart-note">Price above · reported candle volume below · shared time axis in UTC. Pan or zoom either pane to explore both.</p>
    <p class="chart-note"><span class="fast-key">Purple: SMA {{ fast }}</span> · <span class="slow-key">Amber: SMA {{ slow }}</span>. Arrows mark backend-calculated crossovers, never executed trades. Unfinished candles do not enter SMA windows.</p>
    <p class="chart-note">Faded candles with amber outlines are provisional. Solid candles may be complete by inference and can still be revised.</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <div ref="container" class="chart-canvas" role="img" aria-label="Candlestick, volume and SMA chart with a shared time axis; exact values, crossovers and completion states have tabular alternatives." />
    <p v-if="!rows.length" class="chart-empty">No stored candles to chart. Waiting for usable observations; no sample prices are substituted.</p>
    <p v-if="inspected" class="chart-inspection">
      <strong>{{ selected ? 'Selected' : 'Latest' }} candle · {{ time }} · {{ completion }}</strong><br>
      Open {{ inspected.observation.open }} · High {{ inspected.observation.high }} · Low {{ inspected.observation.low }} ·
      Close {{ inspected.observation.close }} · Volume {{ inspected.observation.volume }} · Revision {{ inspected.revision }}
    </p>
    <p class="chart-note">Chart values use browser numeric precision; exact stored price strings are retained in the table.</p>
    <p class="chart-attribution">TradingView Lightweight Charts™ · Copyright (с) 2025 TradingView, Inc.
      <a href="https://www.tradingview.com/" target="_blank" rel="noopener noreferrer">TradingView</a></p>
  </section>
</template>

<style scoped>
.market-charts { background: white; border: 1px solid #cbd9d2; border-radius: .65rem; padding: 1rem; margin: 1.5rem 0; min-width: 0; }
.chart-heading { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: .5rem; }
h2 { margin: .25rem 0; }
.chart-canvas { width: 100%; height: clamp(380px, 45vw, 500px); }
.chart-note, .chart-attribution { font-size: .85rem; line-height: 1.6; color: #50645f; }
.chart-inspection { font-size: .9rem; line-height: 1.8; min-height: 3.6em; }
.fast-key { color: #6945b5; font-weight: 650; }
.slow-key { color: #8a4b09; font-weight: 650; }
.chart-empty { color: #50645f; }
button { border: 1px solid #48695f; padding: .6rem .9rem; border-radius: .4rem; background: white; color: #203d37; cursor: pointer; }
button:hover:not(:disabled) { background: #e9f0ec; color: #203d37; }
button:focus-visible { outline: 3px solid #527b72; outline-offset: 3px; }
button:disabled { opacity: .5; cursor: default; }
</style>
