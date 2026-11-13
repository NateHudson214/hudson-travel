const SOURCE = 'yahoo finance'
const SYMBOL = 'AAPL'
const MAX_CANDLES = 10000
const outcomes = ['accepted', 'duplicate', 'stale', 'incomplete_regression']
const integer = (value) => Number.isSafeInteger(value) && value >= 0
const timestamp = (value) => typeof value === 'string' && Number.isFinite(Date.parse(value))
const clone = (value) => JSON.parse(JSON.stringify(value))

export function marketUrl(location) {
  const url = new URL('/api/market/ws', location.href)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  return url
}

function checkedRecord(frame) {
  const o = frame.observation
  if (!integer(frame.sequence) || frame.sequence === 0 || !integer(frame.revision) || frame.revision === 0 ||
      !outcomes.includes(frame.outcome) || !o || o.source !== SOURCE || o.symbol !== SYMBOL ||
      o.interval_seconds !== 60 || !timestamp(o.candle_start) || !timestamp(o.received_at) ||
      !(o.source_time === null || timestamp(o.source_time)) || typeof o.complete !== 'boolean' ||
      typeof o.observation_id !== 'string' || !o.observation_id ||
      !integer(o.volume) || !['provider_reported', 'successor_observed', 'unknown'].includes(o.completion_basis)) {
    throw new Error('Invalid market observation')
  }
  const identity = JSON.parse(frame.candle_id)
  if (!Array.isArray(identity) || identity.length !== 4 || identity[0] !== SOURCE || identity[1] !== SYMBOL ||
      identity[2] !== 60 || Date.parse(identity[3]) !== Date.parse(o.candle_start)) {
    throw new Error('Invalid candle identity')
  }
  for (const field of ['open', 'high', 'low', 'close']) {
    if (typeof o[field] !== 'string' || !/^[+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(o[field]) ||
        !Number.isFinite(Number(o[field]))) throw new Error('Invalid market price')
  }
  if (Number(o.low) > Math.min(Number(o.open), Number(o.close)) ||
      Number(o.high) < Math.max(Number(o.open), Number(o.close))) throw new Error('Invalid OHLC range')
  if (o.complete && o.completion_basis === 'unknown') throw new Error('Unknown completion')
  if (o.complete && o.completion_basis === 'successor_observed' &&
      (!timestamp(o.completion_evidence_time) || Date.parse(o.completion_evidence_time) < Date.parse(o.candle_start) + 60000)) {
    throw new Error('Invalid completion evidence')
  }
  return clone(frame)
}

export function createMarketClient({
  url, socketFactory = (address) => new WebSocket(address), storage = null,
  onChange = () => {}, now = () => performance.now(),
  setTimer = setTimeout, clearTimer = clearTimeout,
}) {
  const endpoint = new URL(url)
  endpoint.search = ''
  const scope = endpoint.href
  const storageKey = `hudson.market.v1:${scope}`
  let candles = new Map(), cursor = 0, socket = null, generation = 0
  let active = false, disposed = false, retryTimer = null, watchdog = null, attempts = 0
  let connected = false, boundary = 0, replayComplete = false
  let connection = 'disconnected', phase = 'cached', status = null, statusReceivedAt = null
  let error = null, cacheWarning = null

  function emit() {
    if (disposed) return
    onChange(clone({ active, connection, phase, cursor, status, statusReceivedAt, error, cacheWarning,
      candles: [...candles.values()].sort((a, b) => Date.parse(a.observation.candle_start) - Date.parse(b.observation.candle_start)),
    }))
  }

  function save() {
    if (!storage) { cacheWarning = 'Browser storage is unavailable; this session can still reconnect.'; return }
    try {
      // One atomic entry: a cursor is never saved separately from its candle state.
      storage.setItem(storageKey, JSON.stringify({ version: 1, scope, symbol: SYMBOL, cursor,
        candles: [...candles.values()] }))
      cacheWarning = null
    } catch {
      cacheWarning = 'Market data could not be saved in this browser. Current data is still available.'
    }
  }

  try {
    const raw = storage?.getItem(storageKey)
    if (raw) {
      const saved = JSON.parse(raw)
      if (saved.version !== 1 || saved.scope !== scope || saved.symbol !== SYMBOL || !integer(saved.cursor) ||
          !Array.isArray(saved.candles) || saved.candles.length > MAX_CANDLES) throw new Error('Invalid saved state')
      const restored = new Map()
      for (const candidate of saved.candles) {
        const row = checkedRecord(candidate)
        if (row.outcome !== 'accepted' || row.sequence > saved.cursor || restored.has(row.candle_id)) {
          throw new Error('Invalid saved cursor/state pair')
        }
        restored.set(row.candle_id, row)
      }
      candles = restored
      cursor = saved.cursor
    }
  } catch {
    cacheWarning = 'Saved market data could not be read. Replaying from the beginning.'
    candles = new Map()
    cursor = 0
  }

  function cancelTimers() {
    if (retryTimer !== null) clearTimer(retryTimer)
    if (watchdog !== null) clearTimer(watchdog)
    retryTimer = watchdog = null
  }

  function detach() {
    generation += 1
    if (socket) {
      socket.onopen = socket.onmessage = socket.onclose = socket.onerror = null
      try { socket.close(1000, 'Market view closed') } catch { /* already closed */ }
      socket = null
    }
    connected = false
  }

  function scheduleReconnect() {
    if (!active || disposed || retryTimer !== null) return
    connection = 'reconnecting'
    const delay = Math.min(1000 * 2 ** Math.min(attempts++, 4), 15000)
    retryTimer = setTimer(() => { retryTimer = null; connect() }, delay)
  }

  function armWatchdog() {
    if (watchdog !== null) clearTimer(watchdog)
    watchdog = setTimer(() => {
      watchdog = null
      detach()
      error = 'The market connection stopped responding. Reconnecting.'
      phase = 'cached'
      scheduleReconnect()
      emit()
    }, 15000)
  }

  function fatal(message) {
    active = false
    cancelTimers()
    detach()
    connection = 'error'
    phase = 'cached'
    error = message
    emit()
  }

  function handle(frame) {
    if (frame.type === 'error') {
      if (frame.reason === 'cursor_ahead' || frame.reason === 'invalid_cursor') {
        fatal('Saved market history no longer matches the server. Use Rebuild saved market data.')
      } else {
        cancelTimers()
        detach()
        error = 'The server could not open market history. Reconnecting.'
        phase = 'cached'
        scheduleReconnect()
      }
      return
    }
    if (frame.type === 'connected') {
      if (connected || frame.protocol_version !== 1 || frame.symbol !== SYMBOL ||
          frame.after_sequence !== cursor || !integer(frame.replay_through) || frame.replay_through < cursor) {
        throw new Error('Invalid handshake')
      }
      connected = true
      boundary = frame.replay_through
      replayComplete = false
      connection = 'connected'
      phase = 'replaying'
      status = statusReceivedAt = null
      error = null
      return
    }
    if (!connected) throw new Error('Missing handshake')
    if (frame.type === 'status') {
      if (frame.symbol !== SYMBOL || frame.source !== SOURCE || frame.connection_status !== 'connected' ||
          !['unknown', 'available', 'degraded', 'unavailable'].includes(frame.provider_status) ||
          !frame.freshness || frame.freshness.timeliness !== 'unknown' || !timestamp(frame.freshness.as_of)) {
        throw new Error('Invalid status')
      }
      for (const key of ['candle_age_seconds', 'receipt_age_seconds', 'provider_update_age_seconds']) {
        if (frame.freshness[key] !== null && !Number.isFinite(frame.freshness[key])) throw new Error('Invalid age')
      }
      for (const key of ['latest_candle_start', 'last_received_at', 'source_time']) {
        if (frame.freshness[key] !== null && !timestamp(frame.freshness[key])) throw new Error('Invalid status time')
      }
      if (frame.freshness.source_time === null && frame.freshness.provider_update_age_seconds !== null) {
        throw new Error('Invented source update age')
      }
      status = clone(frame)
      statusReceivedAt = now()
      return
    }
    if (frame.type === 'observation') {
      const row = checkedRecord(frame)
      if (row.sequence <= cursor) return // redelivery never rewinds state or revisions
      if (row.mode !== (replayComplete ? 'live' : 'replay') || (!replayComplete && row.sequence > boundary)) {
        throw new Error('Invalid replay boundary')
      }
      if (row.outcome === 'accepted') {
        const previous = candles.get(row.candle_id)
        if (row.revision !== (previous?.revision ?? 0) + 1) throw new Error('Missing candle revision')
        if (!previous && candles.size >= MAX_CANDLES) throw new Error('Local history limit reached')
        candles.set(row.candle_id, row)
      }
      cursor = row.sequence
      return
    }
    if (frame.type === 'replay_complete' || frame.type === 'checkpoint') {
      if (!integer(frame.cursor) || frame.cursor < cursor ||
          (frame.type === 'replay_complete' && (replayComplete || frame.cursor !== boundary)) ||
          (frame.type === 'checkpoint' && !replayComplete)) throw new Error('Invalid checkpoint')
      cursor = frame.cursor
      if (frame.type === 'replay_complete') { replayComplete = true; phase = 'live'; attempts = 0 }
      save()
      return
    }
    throw new Error('Unsupported market frame')
  }

  function connect() {
    if (!active || disposed) return
    detach()
    connection = attempts ? 'reconnecting' : 'connecting'
    phase = 'cached'
    const token = generation
    const address = new URL(endpoint)
    address.searchParams.set('after_sequence', String(cursor))
    try {
      socket = socketFactory(address.href)
      const current = socket
      const valid = () => !disposed && active && token === generation && current === socket
      current.onmessage = (event) => {
        if (!valid()) return
        try { handle(JSON.parse(event.data)) } catch {
          fatal('Market history could not be verified. Use Rebuild saved market data to replay it.')
          return
        }
        if (active) armWatchdog()
        emit()
      }
      current.onerror = () => {
        if (!valid()) return
        error = 'The market connection failed. Reconnecting.'
        cancelTimers()
        detach()
        phase = 'cached'
        scheduleReconnect()
        emit()
      }
      current.onclose = (event) => {
        if (!valid()) return
        cancelTimers()
        detach()
        phase = 'cached'
        if (event.code === 1008) { fatal('The server rejected this subscription. Rebuild saved market data or retry.'); return }
        scheduleReconnect()
        emit()
      }
      armWatchdog()
    } catch {
      detach()
      error = 'The market connection could not be opened. Reconnecting.'
      scheduleReconnect()
    }
    emit()
  }

  function start() {
    if (disposed || active) return
    active = true
    error = null
    attempts = 0
    connect()
  }
  function stop() {
    if (disposed) return
    active = false
    cancelTimers()
    detach()
    connection = 'disconnected'
    phase = 'cached'
    save()
    emit()
  }
  function rebuild() {
    if (disposed) return
    stop()
    candles = new Map()
    cursor = 0
    status = statusReceivedAt = null
    save()
    start()
  }
  function dispose() {
    if (disposed) return
    stop()
    disposed = true
  }
  emit()
  return { start, stop, rebuild, dispose }
}

export function marketAge(status, receivedAt, clock, field) {
  const base = status?.freshness?.[field]
  if (base === null || base === undefined || receivedAt === null) return 'Unknown'
  const age = base + Math.max(0, clock - receivedAt) / 1000
  if (age < 0) return 'Clock skew — timestamp is ahead'
  const seconds = Math.floor(age)
  if (seconds < 60) return `${seconds} s`
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ${seconds % 60} s`
  return `${Math.floor(seconds / 3600)} h ${Math.floor(seconds % 3600 / 60)} min`
}
