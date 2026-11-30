<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { createMarketClient, marketAge, marketUrl } from '../api/market.js'
import MarketCharts from './MarketCharts.vue'
const BacktestWorkstation = defineAsyncComponent(() => import('./BacktestWorkstation.vue'))
import { createIndicatorClient } from '../api/marketWorkstation.js'

const state = ref({ active: false, connection: 'disconnected', phase: 'cached', cursor: 0,
  candles: [], status: null, statusReceivedAt: null, error: null, cacheWarning: null })
const clock = ref(performance.now())
let controller, ticker, indicatorController
const fast = ref(5), slow = ref(20)
const indicators = ref({ loading: false, data: null, error: null })
const indicatorRows = computed(() => (indicators.value.data?.points ?? []).slice(-20).reverse())
watch([fast, slow], () => indicatorController?.update(state.value.candles, state.value.cursor, fast.value, slow.value))
const latest = computed(() => state.value.candles.at(-1))
const rows = computed(() => state.value.candles.slice(-20).reverse())
const currentStatus = computed(() => state.value.connection === 'connected' && state.value.status !== null)
const providerLabels = { unknown: 'Unknown', available: 'Available', degraded: 'Degraded', unavailable: 'Unavailable' }
const provider = computed(() => {
  const label = providerLabels[state.value.status?.provider_status] ?? 'Unknown'
  return state.value.status && !currentStatus.value ? `${label} (last reported; disconnected)` : label
})
const reasons = { timeout: 'Request timed out', rate_limited: 'Provider rate limit', access_denied: 'Provider denied access',
  no_data: 'No provider data', no_usable_candles: 'No usable candles', network_error: 'Provider connection failed',
  malformed_response: 'Invalid provider response', skipped_invalid_rows: 'Some unusable rows were skipped',
  http_error: 'Provider request failed', provider_error: 'Provider reported an error', unsupported_instrument: 'Unsupported instrument' }
const reason = computed(() => reasons[state.value.status?.provider_reason] ?? '')
const age = (field) => marketAge(state.value.status, state.value.statusReceivedAt, clock.value, field)
const displayTime = (value) => value ? new Date(value).toLocaleString() : 'Unknown'
const completion = (row) => !row.observation.complete ? 'Provisional' :
  row.observation.completion_basis === 'successor_observed' ? 'Complete (inferred)' : 'Complete (provider reported)'

onMounted(() => {
  let storage = null
  try { storage = window.localStorage } catch { /* live use remains available */ }
  indicatorController = createIndicatorClient({ onChange: next => { indicators.value = next } })
  controller = createMarketClient({ url: marketUrl(window.location).href, storage,
    onChange: (next) => { state.value = next; clock.value = performance.now(); indicatorController.update(next.candles, next.cursor, fast.value, slow.value) } })
  ticker = window.setInterval(() => { clock.value = performance.now() }, 1000)
  controller.start()
})
onBeforeUnmount(() => {
  window.clearInterval(ticker)
  controller?.dispose()
  indicatorController?.dispose()
})
</script>

<template>
  <main class="market-view">
    <header>
      <p class="market-eyebrow">Assignment 4.1 + 4.2 · Market workstation</p>
      <h1>AAPL market observations</h1>
      <p>Yahoo Finance · one-minute candles · regular-session request</p>
      <p class="market-note">Availability does not confirm real-time prices. Provider update time and timeliness may be unknown.</p>
    </header>

    <section aria-label="Market feed status" class="market-status">
      <div><span>Source</span><strong>Yahoo Finance</strong></div>
      <div><span>Symbol</span><strong>AAPL</strong></div>
      <div><span>Connection</span><strong>{{ state.connection }}</strong></div>
      <div><span>Provider availability</span><strong>{{ provider }}</strong></div>
      <div><span>Candle age (from opening time)</span><strong>{{ age('candle_age_seconds') }}</strong></div>
      <div><span>Receipt age (last stored observation)</span><strong>{{ age('receipt_age_seconds') }}</strong></div>
      <div><span>Source update time</span><strong>{{ displayTime(state.status?.freshness?.source_time) }}</strong></div>
      <div><span>Source update age</span><strong>{{ age('provider_update_age_seconds') }}</strong></div>
    </section>

    <p class="market-feed-message" role="status">
      {{ state.phase === 'replaying' ? 'Restoring saved market history…' :
        state.phase === 'live' ? 'History caught up; waiting for new observations.' : 'Showing cached observations while the feed is not caught up.' }}
      <span v-if="reason"> {{ reason }}.</span>
    </p>
    <p v-if="!currentStatus && state.status" class="market-note">Availability and ages use the last server report; they do not confirm a current feed.</p>
    <p v-if="state.status?.runtime_error || state.status?.storage_status === 'unavailable'" role="alert">The backend reported a storage or feed-service problem. Saved observations remain visible.</p>
    <p v-if="state.status?.freshness?.clock_skew" role="alert">The server reported clock skew. Observation ages may be unreliable.</p>
    <p v-if="state.error" role="alert">{{ state.error }}</p>
    <p v-if="state.cacheWarning" role="status">{{ state.cacheWarning }}</p>

    <div class="market-actions">
      <button v-if="state.active" type="button" @click="controller.stop()">Disconnect market feed</button>
      <button v-else type="button" @click="controller.start()">Reconnect market feed</button>
      <button type="button" @click="controller.rebuild()">Rebuild saved market data</button>
    </div>
    <p class="market-note">Rebuild restores the server journal from the beginning. It only replaces this browser’s market cache.</p>

    <section aria-labelledby="current-indicators-heading">
      <h2 id="current-indicators-heading">Completed-candle moving averages</h2>
      <div class="indicator-controls">
        <label>Current fast SMA<input v-model.number="fast" type="number" min="1" max="999" step="1"></label>
        <label>Current slow SMA<input v-model.number="slow" type="number" min="2" max="1000" step="1"></label>
        <button type="button" @click="indicatorController.retry()">Recalculate indicators</button>
      </div>
      <p class="market-note">Backend-calculated annotations of the current {{ state.phase }} candle heads. Revisions can change past crossovers; these are not executed trades. Unfinished candles are excluded. Windows count observed completed candles, including across gaps.</p>
      <p v-if="indicators.loading" role="status">Recalculating completed-candle indicators…</p>
      <p v-if="indicators.error" role="alert">{{ indicators.error }}</p>
      <p v-if="indicators.data">{{ indicators.data.eligible_count }} completed candles · {{ indicators.data.excluded_unfinished_count }} unfinished excluded · settings {{ indicators.data.fast }}/{{ indicators.data.slow }}</p>
    </section>
    <MarketCharts :rows="state.candles" :phase="state.phase" :indicators="indicators.data?.points ?? []" :fast="Number(fast)" :slow="Number(slow)" />
    <div v-if="indicatorRows.length" class="market-table-wrap">
      <table><caption>Latest completed-candle indicators. Chart timestamps label the opening; a crossover is established at that completed candle’s close. Fractions are exact; decimal output is rounded to 34 significant digits.</caption>
        <thead><tr><th scope="col">Candle opening (UTC)</th><th scope="col">Fast SMA</th><th scope="col">Slow SMA</th><th scope="col">Exact fast / slow</th><th scope="col">Crossover</th><th scope="col">Revision / completion</th></tr></thead>
        <tbody><tr v-for="point in indicatorRows" :key="point.candle_id"><th scope="row">{{ new Date(point.candle_start).toISOString() }}</th>
          <td>{{ point.fast_decimal ?? 'Warming up' }}</td><td>{{ point.slow_decimal ?? 'Warming up' }}</td><td>{{ point.fast_exact ?? '—' }} / {{ point.slow_exact ?? '—' }}</td>
          <td>{{ point.crossover ?? 'None' }}</td><td>{{ point.revision }} / {{ point.completion_basis }}</td></tr></tbody>
      </table>
    </div>
    <BacktestWorkstation :rows="state.candles" />

    <section aria-labelledby="market-observations-heading">
      <h2 id="market-observations-heading">Saved candle observations</h2>
      <p>{{ state.candles.length }} {{ state.candles.length === 1 ? 'candle' : 'candles' }} · showing the latest {{ rows.length }}</p>
      <p v-if="latest">Latest candle: {{ displayTime(latest.observation.candle_start) }} · close {{ latest.observation.close }} · {{ completion(latest) }}</p>
      <p v-if="!rows.length">No market observations are stored in this view yet. No sample prices are substituted when the feed is unavailable.</p>
      <div v-else class="market-table-wrap">
        <table>
          <caption>Stored observations; completion may be inferred and completed candles may still receive corrections.</caption>
          <thead><tr><th scope="col">Candle opening time</th><th scope="col">Open</th><th scope="col">High</th><th scope="col">Low</th><th scope="col">Close</th><th scope="col">Volume</th><th scope="col">Revision</th><th scope="col">Completion</th></tr></thead>
          <tbody><tr v-for="row in rows" :key="row.candle_id">
            <th scope="row">{{ displayTime(row.observation.candle_start) }}</th>
            <td>{{ row.observation.open }}</td><td>{{ row.observation.high }}</td><td>{{ row.observation.low }}</td><td>{{ row.observation.close }}</td>
            <td>{{ row.observation.volume }}</td><td>{{ row.revision }}</td><td>{{ completion(row) }}</td>
          </tr></tbody>
        </table>
      </div>
    </section>
  </main>
</template>

<style scoped>
.market-view { max-width: 1120px; margin: 0 auto; padding: 2rem 1.25rem 4rem; color: #203d37; }
.market-eyebrow { color: #506f67; font-size: .85rem; letter-spacing: .08em; text-transform: uppercase; }
h1 { margin: .4rem 0; font-size: clamp(1.7rem, 4vw, 2.5rem); }
.market-note, caption { color: #50645f; font-size: .9rem; line-height: 1.6; }
.market-status { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; margin: 1.75rem 0; }
.market-status div { border: 1px solid #cbd9d2; border-radius: .65rem; padding: 1rem; background: white; }
.market-status span, .market-status strong { display: block; }
.market-status span { font-size: .85rem; margin-bottom: .45rem; }
.market-status strong { overflow-wrap: anywhere; }
.market-feed-message { padding: 1rem; background: #e9f0ec; border-radius: .5rem; }
.market-actions { display: flex; flex-wrap: wrap; gap: .75rem; margin-top: 1rem; }
button { border: 1px solid #48695f; padding: .65rem 1rem; border-radius: .4rem; background: white; color: #203d37; cursor: pointer; }
button:hover:not(:disabled) { background: #e9f0ec; color: #203d37; }
button:focus-visible { outline: 3px solid #527b72; outline-offset: 3px; }
.indicator-controls { display: flex; flex-wrap: wrap; gap: .8rem; align-items: end; }
.indicator-controls label { font-size: .85rem; }
.indicator-controls input { display: block; width: 7rem; max-width: 100%; padding: .5rem; margin-top: .3rem; }
.market-table-wrap { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-size: .9rem; }
caption { text-align: left; padding: .75rem 0; }
th, td { text-align: left; white-space: nowrap; padding: .7rem; border-bottom: 1px solid #d4ddd7; }
thead { background: #edf2ef; }
</style>
