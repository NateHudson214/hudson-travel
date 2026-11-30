// HTTP presentation controllers only; never creates orders from live observations.
const sections = ['candles', 'orders', 'fills', 'trades', 'decisions', 'equity', 'gaps']
const idPattern = /^[A-Za-z0-9_.:-]{1,128}$/
const hashPattern = /^[a-f0-9]{64}$/
const moneyPattern = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i
const ratioPattern = /^-?\d+(?:\/\d+)?$/
const date = value => typeof value === 'string' && Number.isFinite(Date.parse(value))
const number = value => typeof value === 'string' && moneyPattern.test(value)
const integer = value => Number.isSafeInteger(value) && value >= 0
const copy = value => JSON.parse(JSON.stringify(value))
export const runId = value => typeof value === 'string' && idPattern.test(value)
export const plotRatio = value => {
  if (value === null || value === undefined) return null
  const parts = String(value).split('/')
  const result = Number(parts[0]) / (parts.length === 2 ? Number(parts[1]) : 1)
  if (!Number.isFinite(result) || result < 0) throw new Error('Unplottable indicator value')
  return result
}
export const evidenceRows = values => values.map(item => ({ ...item, outcome: 'accepted',
  candle_id: JSON.stringify([item.observation.source, item.observation.symbol,
    item.observation.interval_seconds, item.observation.candle_start]) }))
export const historicalIndicators = decisions => decisions.map(d => ({ ...d,
  candle_start: d.frontier.observation.candle_start, sequence: d.frontier.sequence,
  revision: d.frontier.revision, fast_decimal: null, slow_decimal: null }))

function evidence(item) {
  const o = item?.observation
  return integer(item?.sequence) && item.sequence > 0 && integer(item.revision) && item.revision > 0 &&
    o && date(o.candle_start) && date(o.received_at) && typeof o.complete === 'boolean' &&
    ['open', 'high', 'low', 'close'].every(key => number(o[key]))
}
function checkedSummary(value, id) {
  if (!value || value.run_id !== id || !hashPattern.test(value.snapshot_hash) || value.status !== 'completed' ||
    value.config?.mode !== 'historical_bar' || value.config.execution_policy !== 'next-observed-completed-open-v1' ||
    !value.dataset || !date(value.dataset.start) || !date(value.dataset.end) || !date(value.dataset.captured_at) ||
    !integer(value.candle_count) || value.candle_count > 1000 || !integer(value.eligible_count) ||
    !value.stats || !['ending_cash', 'ending_equity', 'realized_pnl', 'unrealized_pnl', 'total_pnl'].every(k => number(value.stats[k]))) {
    throw new Error('Invalid historical run response')
  }
  return value
}
function validItem(section, item) {
  if (section === 'candles') return evidence(item)
  if (section === 'gaps') return date(item.previous_end) && date(item.next_start)
  if (section === 'equity') return integer(item.bar_index) && date(item.modeled_at) &&
    item.balance && number(item.balance.cash) && number(item.valuation?.equity)
  if (section === 'decisions') return evidence(item.frontier) && date(item.modeled_at) &&
    [null, 'bullish', 'bearish'].includes(item.crossover) &&
    ['fast_exact', 'slow_exact'].every(k => item[k] === null || (typeof item[k] === 'string' && ratioPattern.test(item[k])))
  if (section === 'trades') return number(item.realized_pnl) && typeof item.entry_fill_id === 'string' && typeof item.exit_fill_id === 'string'
  if (!['buy', 'sell'].includes(item.side) || item.quantity !== 1) return false
  if (section === 'orders') return runId(item.order_id) && evidence(item.frontier) &&
    date(item.decision_at) && ['pending', 'filled', 'rejected'].includes(item.status)
  return runId(item.fill_id) && runId(item.order_id) && date(item.modeled_at) && evidence(item.evidence) &&
    number(item.execution_price) && number(item.fee) && number(item.realized_change)
}
async function json(fetcher, path, { signal, body } = {}) {
  if (signal?.aborted) throw new Error('Request cancelled.')
  const response = await fetcher(path, { method: body === undefined ? 'GET' : 'POST', signal,
    ...(body === undefined ? {} : { headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) }) })
  if (signal?.aborted) throw new Error('Request cancelled.')
  if (!response.ok) {
    const messages = { 404: 'Saved run not found.', 409: 'This run ID already has different inputs. Use a new ID or retry the original request.',
      413: 'The snapshot exceeds the request size limit.', 422: 'Check SMA lengths, numerical values, range and the 1,000-candle limit.',
      503: 'Historical storage or local source snapshot is unavailable. No provider fallback was requested.' }
    throw new Error(messages[response.status] ?? 'The local calculation request failed.')
  }
  const value = await response.json()
  if (signal?.aborted) throw new Error('Request cancelled.')
  return value
}

export function createIndicatorClient({ fetcher = fetch, onChange = () => {},
  setTimer = setTimeout, clearTimer = clearTimeout }) {
  let timer = null, abort = null, generation = 0, disposed = false, signature = null, lastArgs = null
  const emit = state => { if (!disposed) onChange(state) }
  const client = {
    update(rows, cursor, fast = 5, slow = 20) {
      if (disposed) return
      lastArgs = [rows, cursor, fast, slow]
      const key = JSON.stringify([fast, slow, rows]) // status/age-only frames don't recalculate
      if (signature === key) return
      signature = key
      generation++
      const token = generation
      if (timer !== null) clearTimer(timer)
      abort?.abort()
      emit({ loading: rows.length > 0, data: null, error: null })
      if (!rows.length) return
      if (rows.length > 1000 || !Number.isInteger(fast) || !Number.isInteger(slow) || fast < 1 || fast >= slow || slow > 1000) {
        emit({ loading: false, data: null, error: 'Indicators require 1 ≤ fast < slow ≤ 1,000 and at most 1,000 saved candles.' }); return
      }
      const candles = rows.map(({ sequence, revision, observation }) => ({ sequence, revision, observation }))
      timer = setTimer(async () => {
        timer = null; abort = new AbortController()
        try {
          const data = await json(fetcher, '/api/market/indicators', { signal: abort.signal,
            body: { cursor, fast, slow, snapshot: { kind: 'snapshot', provenance: 'submitted_historical', candles } } })
          if (disposed || token !== generation) return
          const originals = new Map(rows.filter(r => r.observation.complete).map(r => [Date.parse(r.observation.candle_start), r]))
          if (data.cursor !== cursor || data.fast !== fast || data.slow !== slow || data.projection_only !== true ||
            !hashPattern.test(data.input_hash) || !Array.isArray(data.points) || data.points.length !== originals.size ||
            new Set(data.points.map(p => Date.parse(p.candle_start))).size !== originals.size ||
            data.points.some(p => {
              const original = originals.get(Date.parse(p.candle_start))
              return !original || p.sequence !== original.sequence || p.revision !== original.revision ||
                ![null, 'bullish', 'bearish'].includes(p.crossover) ||
                ['fast_exact', 'slow_exact'].some(k => p[k] !== null && !ratioPattern.test(p[k]))
            })) throw new Error('Indicator response does not match the supplied candle revisions.')
          emit({ loading: false, data, error: null })
        } catch (error) { if (!disposed && token === generation) emit({ loading: false, data: null, error: error.message }) }
      }, 150)
    },
    retry() { signature = null; if (lastArgs) client.update(...lastArgs) },
    dispose() { disposed = true; generation++; abort?.abort(); if (timer !== null) clearTimer(timer) },
  }
  return client
}

export function createBacktestClient({ fetcher = fetch, onChange = () => {}, storage = null }) {
  let state = { loading: false, listing: false, result: null, error: null, runs: [], replay: null }
  let disposed = false, generation = 0, listGeneration = 0, abort = null, listAbort = null, lastRequest = null
  const storageKey = 'hudson.market.workstation.selection.v1'
  function emit(changes) { state = { ...state, ...changes }; if (!disposed) onChange(copy(state)) }
  async function pageAll(id, section, hash, signal) {
    let offset = 0, total = null
    const items = []
    for (let pageNumber = 0; pageNumber < 11; pageNumber++) {
      const page = await json(fetcher, `/api/market/backtests/${encodeURIComponent(id)}/items/${section}?offset=${offset}&limit=100`, { signal })
      if (page.run_id !== id || page.snapshot_hash !== hash || page.section !== section || !integer(page.total) ||
        page.total > (section === 'equity' ? 1001 : 1000) || (total !== null && total !== page.total) ||
        !Array.isArray(page.items) || page.items.length !== Math.min(100, page.total - offset) ||
        page.items.some(item => !validItem(section, item))) throw new Error('Invalid or inconsistent saved run page.')
      total = page.total; items.push(...page.items); offset += page.items.length
      if (page.next_offset === null) {
        if (offset !== total) throw new Error('Incomplete saved run.')
        return items
      }
      if (page.next_offset !== offset || offset >= total) throw new Error('Invalid saved run cursor.')
    }
    throw new Error('Saved run exceeds the page limit.')
  }
  async function bundle(id, signal) {
    const meta = checkedSummary(await json(fetcher, `/api/market/backtests/${encodeURIComponent(id)}`, { signal }), id)
    const values = await Promise.all(sections.map(section => pageAll(id, section, meta.snapshot_hash, signal)))
    const result = { meta, ...Object.fromEntries(sections.map((section, i) => [section, values[i]])) }
    if (result.candles.length !== meta.candle_count || result.decisions.length !== meta.eligible_count ||
      result.equity.length !== meta.eligible_count + 1 || result.fills.length !== meta.stats.filled_orders ||
      result.trades.length !== meta.stats.closed_trades || new Set(result.orders.map(o => o.order_id)).size !== result.orders.length ||
      new Set(result.fills.map(f => f.fill_id)).size !== result.fills.length ||
      result.fills.some(f => !result.orders.some(o => o.order_id === f.order_id && o.status === 'filled'))) {
      throw new Error('Saved account and trade history do not agree.')
    }
    return result
  }
  async function action(task) {
    if (disposed) return
    abort?.abort(); abort = new AbortController()
    const token = ++generation, signal = abort.signal
    emit({ loading: true, result: null, error: null, replay: null })
    try {
      const result = await task(signal)
      if (disposed || token !== generation) return
      emit({ loading: false, result })
      try { storage?.setItem(storageKey, JSON.stringify({ version: 1, run_id: result.meta.run_id })) } catch { /* recoverable selection only */ }
    } catch (error) { if (!disposed && token === generation) emit({ loading: false, result: null, error: error.message }) }
  }
  const client = {
    reject(message) { return action(() => { throw new Error(message) }) },
    async list() {
      if (disposed) return
      listAbort?.abort(); listAbort = new AbortController(); const token = ++listGeneration
      emit({ listing: true })
      try {
        const page = await json(fetcher, '/api/market/backtests?limit=100', { signal: listAbort.signal })
        if (!Array.isArray(page.items) || page.items.length > 100 || page.items.some(r => !runId(r.run_id))) throw new Error('Invalid saved run list.')
        if (!disposed && token === listGeneration) emit({ runs: page.items, listing: false })
      } catch (error) { if (!disposed && token === listGeneration) emit({ listing: false, error: error.message }) }
    },
    load(id) { return action(signal => { if (!runId(id)) throw new Error('Enter a valid saved run ID.'); return bundle(id, signal) }) },
    create(body) {
      const requested = copy(body); lastRequest = requested
      return action(async signal => { const meta = await json(fetcher, '/api/market/backtests', { signal, body: requested });
        checkedSummary(meta, requested.run_id); return bundle(meta.run_id, signal) })
    },
    retry() { if (lastRequest) return client.create(lastRequest) },
    replay() {
      const saved = state.result
      if (!saved) return
      return action(async signal => {
        const check = await json(fetcher, `/api/market/backtests/${encodeURIComponent(saved.meta.run_id)}/replay`, { signal, body: {} })
        if (check.replay_equal !== true || check.snapshot_hash !== saved.meta.snapshot_hash) throw new Error('Historical replay did not match.')
        const result = await bundle(saved.meta.run_id, signal)
        if (!disposed && !signal.aborted) emit({ replay: 'Saved snapshot replay matched.' })
        return result
      })
    },
    async restore() {
      try { const value = JSON.parse(storage?.getItem(storageKey) ?? 'null');
        if (value?.version === 1 && runId(value.run_id)) await client.load(value.run_id)
      } catch { /* malformed selection never supplies account balances */ }
      await client.list()
    },
    dispose() { disposed = true; generation++; listGeneration++; abort?.abort(); listAbort?.abort() },
  }
  return client
}
