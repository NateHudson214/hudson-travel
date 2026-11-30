<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { createBacktestClient, evidenceRows, historicalIndicators } from '../api/marketWorkstation.js'
import MarketCharts from './MarketCharts.vue'
import EquityChart from './EquityChart.vue'

const props = defineProps({ rows: { type: Array, required: true } })
const state = ref({ loading: false, listing: false, result: null, error: null, runs: [], replay: null })
const freshId = () => `history-${crypto.randomUUID()}`
const form = ref({ run_id: freshId(), mode: 'market_journal', provenance: 'submitted_historical',
  fast: 5, slow: 20, cash: '10000', fee: '0', slippage: '0', start: '', end: '' })
const savedId = ref(''), section = ref('orders'), page = ref(0)
let controller
const result = computed(() => state.value.result)
const meta = computed(() => result.value?.meta)
const chartRows = computed(() => evidenceRows(result.value?.candles ?? []))
const chartIndicators = computed(() => historicalIndicators(result.value?.decisions ?? []))
const fmtTime = value => value ? new Date(value).toISOString().replace('T', ' ') : 'Unknown'
const completed = row => row.observation.complete ? row.observation.completion_basis === 'successor_observed' ? 'Complete (inferred)' : 'Complete (provider)' : 'Provisional'
const columns = {
  orders: [['Side', r => r.side], ['Shares', r => r.quantity], ['Status', r => r.status], ['Reason', r => r.reason],
    ['Modeled decision (UTC)', r => fmtTime(r.decision_at)], ['Signal candle / revision', r => `${fmtTime(r.frontier.observation.candle_start)} / ${r.frontier.revision}`]],
  fills: [['Side', r => r.side], ['Shares', r => r.quantity], ['Modeled fill (UTC)', r => fmtTime(r.modeled_at)],
    ['Reference open', r => r.reference_open], ['Execution price', r => r.execution_price], ['Fee', r => r.fee], ['Realized change', r => r.realized_change],
    ['Original receipt (not modeled fill)', r => fmtTime(r.evidence.observation.received_at)]],
  trades: [['Entry execution', r => r.entry_price], ['Exit execution', r => r.exit_price], ['Entry fee', r => r.entry_fee],
    ['Exit fee', r => r.exit_fee], ['Realized P/L', r => r.realized_pnl]],
  decisions: [['Modeled close (UTC)', r => fmtTime(r.modeled_at)], ['Fast SMA (exact)', r => r.fast_exact ?? 'Warming up'],
    ['Slow SMA (exact)', r => r.slow_exact ?? 'Warming up'], ['Crossover', r => r.crossover ?? 'None'], ['Reason', r => r.reason]],
  equity: [['Modeled time (UTC)', r => fmtTime(r.modeled_at)], ['Cash', r => r.balance.cash], ['Shares', r => r.balance.quantity],
    ['Open basis', r => r.balance.cost_basis], ['Realized P/L', r => r.valuation.realized], ['Unrealized P/L', r => r.valuation.unrealized], ['Equity', r => r.valuation.equity]],
  gaps: [['Previous candle end', r => fmtTime(r.previous_end)], ['Next selected candle start', r => fmtTime(r.next_start)]],
  candles: [['Opening time (UTC)', r => fmtTime(r.observation.candle_start)], ['Open', r => r.observation.open],
    ['Close', r => r.observation.close], ['Volume snapshot', r => r.observation.volume], ['Revision', r => r.revision],
    ['Completion', completed], ['Provider update time', r => fmtTime(r.observation.source_time)]],
}
const currentRows = computed(() => result.value?.[section.value] ?? [])
const visibleRows = computed(() => currentRows.value.slice(page.value * 20, (page.value + 1) * 20))
const stats = computed(() => meta.value ? [
  ['Starting cash', `${meta.value.stats.starting_cash} USD`], ['Cash', `${meta.value.stats.ending_cash} USD`],
  ['Position (shares)', meta.value.stats.ending_quantity], ['Open cost basis', `${meta.value.stats.ending_cost_basis} USD`],
  ['Realized P/L', `${meta.value.stats.realized_pnl} USD`], ['Unrealized P/L', `${meta.value.stats.unrealized_pnl} USD`],
  ['Equity', `${meta.value.stats.ending_equity} USD`], ['Total P/L', `${meta.value.stats.total_pnl} USD`],
  ['Return', `${meta.value.stats.return_percent}%`], ['Close-sampled max drawdown', `${meta.value.stats.max_drawdown_percent}%`],
  ['Completed round trips', meta.value.stats.closed_trades], ['Win rate (completed exits)', meta.value.stats.win_rate_percent === null ? 'N/A — no completed exits' : `${meta.value.stats.win_rate_percent}%`],
  ['Pending orders', meta.value.stats.pending_orders], ['Rejected orders', meta.value.stats.rejected_orders],
] : [])
function requestBody() {
  const data = { kind: form.value.mode }
  for (const key of ['start', 'end']) {
    const value = form.value[key].trim()
    if (value && (!/(?:Z|[+-]\d{2}:\d{2})$/i.test(value) || !Number.isFinite(Date.parse(value)))) throw new Error('Enter range timestamps with an explicit timezone, such as 2026-11-18T14:30:00Z.')
    if (value) data[key] = value
  }
  if (data.kind === 'snapshot') {
    if (!props.rows.length || props.rows.length > 1000) throw new Error('A browser snapshot needs 1–1,000 saved candles.')
    data.provenance = form.value.provenance
    data.candles = props.rows.map(({ sequence, revision, observation }) => ({ sequence, revision, observation }))
  }
  const o = props.rows[0]?.observation
  return { run_id: form.value.run_id, config: { dataset_identity: form.value.run_id,
    source: o?.source ?? 'yahoo finance', symbol: o?.symbol ?? 'AAPL', interval_seconds: o?.interval_seconds ?? 60,
    fast: form.value.fast, slow: form.value.slow, starting_cash: form.value.cash,
    fee: form.value.fee, slippage_bps: form.value.slippage }, data }
}
async function submit() {
  page.value = 0
  try { await controller.create(requestBody()); if (state.value.result) await controller.list() }
  catch (error) { await controller.reject(error.message) }
}
function selectSection(value) { section.value = value; page.value = 0 }
onMounted(() => {
  let storage = null
  try { storage = window.localStorage } catch { /* no saved selection */ }
  controller = createBacktestClient({ storage, onChange: next => { state.value = next; if (next.result) savedId.value = next.result.meta.run_id } })
  controller.restore()
})
onBeforeUnmount(() => controller?.dispose())
</script>

<template>
  <section class="workstation" aria-labelledby="historical-workstation-heading">
    <header>
      <p class="eyebrow">Assignment 4.2 · Historical workstation</p>
      <h2 id="historical-workstation-heading">Crossover strategy and simulated account</h2>
      <p>Historical simulation only. Current feed changes do not place orders or change a saved run.</p>
    </header>
    <form class="run-form" @submit.prevent="submit">
      <fieldset :disabled="state.loading">
        <legend>Create an immutable historical run</legend>
        <div class="form-grid">
          <label>Run ID<input v-model="form.run_id" required maxlength="128" pattern="[A-Za-z0-9_.:-]+"></label>
          <label>Historical input<select v-model="form.mode"><option value="market_journal">Local market journal</option><option value="snapshot">Current browser candle snapshot</option></select></label>
          <label v-if="form.mode === 'snapshot'">Snapshot provenance<select v-model="form.provenance"><option value="submitted_historical">Supplied historical observations</option><option value="controlled">Controlled synthetic data</option></select></label>
          <label>Backtest fast SMA<input v-model.number="form.fast" type="number" min="1" max="999" step="1" required></label>
          <label>Backtest slow SMA<input v-model.number="form.slow" type="number" min="2" max="1000" step="1" required></label>
          <label>Starting cash (USD)<input v-model="form.cash" inputmode="decimal" required></label>
          <label>Fee per fill (USD)<input v-model="form.fee" inputmode="decimal" required></label>
          <label>Slippage (basis points)<input v-model="form.slippage" inputmode="decimal" required></label>
          <label>Range start (ISO with timezone; optional)<input v-model="form.start" placeholder="2026-11-18T14:30:00Z"></label>
          <label>Range end (ISO with timezone; optional)<input v-model="form.end" placeholder="2026-11-18T21:00:00Z"></label>
        </div>
        <p class="note">Maximum 1,000 heads. The local journal option reads saved data only; unavailable history never triggers a provider fetch. Editing settings does not change a loaded run.</p>
        <div class="actions"><button type="submit">Run historical backtest</button><button type="button" @click="form.run_id = freshId()">New run ID</button><button type="button" @click="controller.retry()">Retry last request unchanged</button></div>
      </fieldset>
    </form>
    <div class="saved-controls">
      <label>Saved runs (first 100)<select v-model="savedId" :disabled="state.loading"><option value="">Choose or enter an ID</option><option v-for="r in state.runs" :key="r.run_id" :value="r.run_id">{{ r.run_id }}</option></select></label>
      <label>Saved run ID<input v-model="savedId" :disabled="state.loading" maxlength="128"></label>
      <button type="button" :disabled="state.loading || !savedId" @click="page = 0; controller.load(savedId)">Open saved run</button>
      <button type="button" :disabled="state.listing" @click="controller.list()">Refresh saved runs</button>
    </div>
    <p v-if="state.loading" role="status">Loading a complete, verified run snapshot…</p>
    <p v-if="state.error" role="alert">{{ state.error }}</p>
    <p v-if="state.replay" role="status">{{ state.replay }}</p>
    <section v-if="result" class="run-result" aria-label="Historical backtest result">
      <h3>Saved run {{ meta.run_id }}</h3>
      <p v-if="meta.dataset.provenance === 'controlled'" class="synthetic-label">CONTROLLED SYNTHETIC BACKTEST — NOT LIVE YAHOO OR ACTUAL TRADING</p>
      <p v-else class="historical-label">FROZEN RETROSPECTIVE SNAPSHOT — NOT POINT-IN-TIME OBSERVATION REPLAY</p>
      <p>{{ meta.dataset.provenance }} · source label {{ meta.dataset.source }} · {{ meta.dataset.symbol }} · {{ meta.dataset.interval_seconds }}-second candles</p>
      <p>Range {{ fmtTime(meta.dataset.start) }} to {{ fmtTime(meta.dataset.end) }} · captured {{ fmtTime(meta.dataset.captured_at) }} · journal boundary {{ meta.dataset.through_sequence ?? 'Not supplied' }}</p>
      <p>{{ meta.eligible_count }} completed candles · {{ meta.excluded_unfinished_count }} unfinished excluded · {{ meta.gap_count }} gaps. Missing and provisional intervals are not filled.</p>
      <p>Frozen SMA {{ meta.config.fast }}/{{ meta.config.slow }} · fee {{ meta.config.fee }} USD/fill · slippage {{ meta.config.slippage_bps }} bps · currency {{ meta.config.currency }}</p>
      <p class="hash">Snapshot SHA-256: {{ meta.snapshot_hash }}</p>
      <div class="account-grid" aria-label="Simulated account summary"><div v-for="[label, value] in stats" :key="label"><span>{{ label }}</span><strong>{{ value }}</strong></div></div>
      <p class="note">One whole share; no shorting/borrowing. Signal at modeled close, fill at the next selected completed candle’s open. Final orders stay pending; positions are not forcibly sold. Original receipt times can be much later than modeled fills.</p>
      <ul class="note"><li v-for="limitation in meta.limitations" :key="limitation">{{ limitation }}</li></ul>
      <button type="button" :disabled="state.loading" @click="controller.replay()">Verify saved snapshot replay</button>
      <MarketCharts :key="meta.run_id" :rows="chartRows" phase="historical" :indicators="chartIndicators" :fast="meta.config.fast" :slow="meta.config.slow" chart-id="historical" title="Historical snapshot price, volume and SMAs" />
      <EquityChart :key="`equity-${meta.run_id}`" :points="result.equity" />
      <div class="history-tabs" role="group" aria-label="Historical result tables"><button v-for="name in Object.keys(columns)" :key="name" type="button" :aria-pressed="section === name" @click="selectSection(name)">{{ name }}</button></div>
      <div class="table-wrap">
        <table><caption>Saved {{ section }} · exact backend values; SMA fractions are exact. Times are UTC. Numeric charts are approximations.</caption>
          <thead><tr><th v-for="[label] in columns[section]" :key="label" scope="col">{{ label }}</th></tr></thead>
          <tbody><tr v-for="(item, index) in visibleRows" :key="index"><td v-for="[label, value] in columns[section]" :key="label">{{ value(item) ?? 'Unknown' }}</td></tr></tbody>
        </table>
      </div>
      <p v-if="!currentRows.length">No {{ section }} in this run. No entries are invented.</p>
      <div class="actions"><button type="button" :disabled="page === 0" @click="page--">Previous table page</button><span>{{ currentRows.length }} rows · page {{ page + 1 }}</span><button type="button" :disabled="(page + 1) * 20 >= currentRows.length" @click="page++">Next table page</button></div>
    </section>
    <p v-else-if="!state.loading" class="note">Create a run or open a saved one to inspect its simulated account. Rebuilding the feed cache does not delete historical runs.</p>
  </section>
</template>

<style scoped>
.workstation { margin: 2rem 0; border-top: 2px solid #a7beb3; padding-top: 1.5rem; min-width: 0; }
.eyebrow { color: #506f67; font-size: .85rem; letter-spacing: .06em; text-transform: uppercase; }
fieldset { border: 1px solid #cbd9d2; border-radius: .65rem; padding: 1rem; min-width: 0; }
.form-grid, .account-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 210px), 1fr)); gap: .8rem; }
label, label input, label select { display: block; }
label { font-size: .85rem; font-weight: 600; }
input, select { box-sizing: border-box; max-width: 100%; width: 100%; padding: .6rem; margin-top: .3rem; background: white; color: #203d37; border: 1px solid #a7beb3; border-radius: .3rem; font: inherit; }
.actions, .saved-controls, .history-tabs { display: flex; flex-wrap: wrap; align-items: end; gap: .6rem; margin: 1rem 0; }
.saved-controls label { flex: 1 1 220px; }
button { border: 1px solid #48695f; padding: .6rem .8rem; border-radius: .4rem; background: white; color: #203d37; cursor: pointer; }
button:hover:not(:disabled), button[aria-pressed="true"] { background: #e9f0ec; color: #203d37; }
button:focus-visible, input:focus-visible, select:focus-visible { outline: 3px solid #527b72; outline-offset: 3px; }
button:disabled { opacity: .5; cursor: default; }
.account-grid div { padding: .8rem; border: 1px solid #cbd9d2; border-radius: .5rem; background: white; min-width: 0; }
.account-grid span, .account-grid strong { display: block; overflow-wrap: anywhere; }
.account-grid span { font-size: .8rem; margin-bottom: .4rem; }
.note { font-size: .85rem; color: #50645f; line-height: 1.6; }
.hash { font-size: .8rem; overflow-wrap: anywhere; }
.synthetic-label { padding: .8rem; background: #fff2bf; color: #493900; font-weight: 700; }
.historical-label { padding: .8rem; background: #e9f0ec; font-weight: 650; }
.table-wrap { overflow: auto; max-width: 100%; }
table { width: 100%; border-collapse: collapse; font-size: .85rem; }
th, td { padding: .6rem; border-bottom: 1px solid #d4ddd7; text-align: left; white-space: nowrap; }
caption { text-align: left; padding: .6rem 0; color: #50645f; }
</style>
