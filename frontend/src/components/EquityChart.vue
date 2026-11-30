<script setup>
import { onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { createChart, LineSeries } from 'lightweight-charts'
import { createEquityChart } from '../api/equityChart.js'
const props = defineProps({ points: { type: Array, required: true } })
const container = ref(null), error = ref(null)
let controller
onMounted(() => {
  try {
    controller = createEquityChart({ container: container.value, createChart, lineType: LineSeries,
      onError: message => { error.value = message } })
    controller.setPoints(props.points)
  } catch { error.value = 'Equity chart unavailable. Use the exact equity table.' }
})
watch(() => props.points, () => controller?.setPoints(props.points))
onBeforeUnmount(() => controller?.dispose())
</script>
<template>
  <section class="equity-panel" aria-labelledby="historical-equity-heading">
    <h3 id="historical-equity-heading">Modeled account equity</h3>
    <p>Starting cash and completed candle closes · UTC · close-sampled drawdown excludes intrabar moves.</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <div ref="container" class="equity-canvas" role="img" aria-label="Historical modeled equity in USD; exact values are available in the equity table." />
    <p>Numeric rendering only; exact amounts remain in the table. TradingView Lightweight Charts™ ·
      <a href="https://www.tradingview.com/" target="_blank" rel="noopener noreferrer">TradingView</a></p>
  </section>
</template>
<style scoped>
.equity-panel { border: 1px solid #cbd9d2; border-radius: .6rem; padding: 1rem; background: white; margin: 1rem 0; }
.equity-canvas { width: 100%; height: 260px; }
p { font-size: .85rem; color: #50645f; }
</style>
