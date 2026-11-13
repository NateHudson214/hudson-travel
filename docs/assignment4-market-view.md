# Assignment 4.1 Step 5: Vue Market view and WebSocket client

This guide records its implementation milestone. See the [Step 7 integrated
requirements/evidence review](assignment4-final-review.md) for the current outcome
and limits; earlier statements about future steps are historical.

## Entry point and lifecycle

Open `http://localhost:5173/#market`, or select Market in application navigation.
The separate `MarketView.vue` shows source, AAPL, connection state, provider
availability, candle age, receipt age, source-update time/age, completion and
revision. The latest 20 accepted candle heads are displayed as a table. No charts,
dependency installation, backend route change or synthetic fallback is added.

Travel and Skills keep their existing cached component instances. Market is
outside `KeepAlive`, so leaving it unmounts the component, closes its WebSocket,
cancels reconnect/watchdog timers, saves its state and clears the display-age
interval. This avoids relying on unmount cleanup for a merely deactivated view;
see [Vue cached-component lifecycle](https://vuejs.org/guide/built-ins/keep-alive.html).
Opening Market connects and may start the backend's real Yahoo polling owner.
Travel/Skills use alone does not subscribe. Disconnect/Reconnect controls affect
only this view's subscription. Other connected tabs may keep the shared backend
owner running, as specified in Step 4.

`frontend/src/api/market.js` provides a framework-independent controller using
the native [WebSocket API](https://developer.mozilla.org/en-US/docs/Web/API/WebSocket).
The socket URL comes from the page origin, with `ws` for HTTP or `wss` for HTTPS.
Vite proxies `/api/market/ws` with `ws: true`, before the existing HTTP `/api` rule,
following [Vite's proxy configuration](https://vite.dev/config/server-options.html#server-proxy).
The existing HTTP proxy behavior is unchanged. Production hosting must forward
the same WebSocket path; development proxy configuration is not a deployed server.

## Replay, revisions and saved state

The controller validates protocol version, symbol, handshake cursor, replay
boundary, observations and checkpoints before advancing state. Initial replay
remains distinct from caught-up/live transport mode. Accepted records replace the
candle head by stable identity and sequential revision; duplicates, stale entries
and incomplete regressions advance the observation cursor without changing prices.
Previously applied sequences cannot rewind state. Late historical candles are
sorted by opening time for display. Price strings are preserved, and volume
snapshots replace prior volume rather than being added.

One versioned `localStorage` value holds endpoint scope, symbol, cursor and the
complete reconstructed candle-head collection together. Checkpoints save that
whole value atomically. Disconnect or view cleanup also saves the currently
applied pair, including a consistent partial replay. Reload validates the saved
structure and each head's sequence against its cursor before resuming. Invalid
or unreadable storage starts from zero; a failed write leaves the previous saved
pair intact while live in-memory state continues. Storage failure is visible.
Provider status is not persisted as a current availability claim.

The browser cache is a recoverable convenience, not an authenticated source or a
substitute for SQLite. Structural validation does not prove completeness against
manual edits that still form valid JSON. Multiple tabs can replace the same entry
with an older but internally consistent state/cursor pair; that tab replays the
remaining journal on its next connection. There is no browser-side pruning:
at 10,000 distinct candles the client stops rather than silently dropping history
behind an advanced cursor. Numeric sequences/volume must fit JavaScript's safe
integer range, and decimal strings must be finite when validated numerically.
Exact strings are retained for display, but no arbitrary-precision chart math is
claimed. Retention, multi-symbol support and larger-history optimization remain
future work.

If the backend rejects an ahead cursor, automatic retries stop and the page asks
for Rebuild saved market data. Rebuild resets only this market cache and starts
replay at zero. It does not delete SQLite, travel, skills or other browser keys.
Database replacement with an overlapping sequence range cannot be detected by
protocol version 1; reset the browser market cache after replacing/restoring its
market database. A fresh browser always reconstructs from zero.

## Reconnects and honest status

Only one socket and reconnect timer are owned by each mounted Market view.
Transport errors, temporary server errors and closes reconnect at 1, 2, 4, 8, then
at most 15 seconds between attempts. Successful replay resets the backoff. A
15-second frame watchdog reconnects a stalled handshake/stream. Explicit stop or
unmount cancels all pending work; generation checks ignore late callbacks from
superseded sockets. Invalid protocol/revision data stops automatic retry, retains
the last verified data, and offers an explicit rebuild. The client sends no
application commands to the receive-only backend endpoint.

Connection becomes connected only after the backend handshake. Provider status
comes only from a status frame; transport failure never fabricates provider
unavailability. After disconnect, any retained provider report is labeled last
reported, and cached data stays visibly distinct from a caught-up stream. Backend
storage/runtime faults have their own message.

Display ages start from the backend's separate candle/receipt/update-age values,
then advance with a browser monotonic clock between reports. No update age is
invented when provider source time is null. Unknown source-update time and age
remain Unknown. A recent receipt does not establish recent market activity;
availability does not establish real-time timeliness. Negative ages are labeled
clock skew. Candle timestamps in the table use browser-local date formatting.
Completion labels distinguish provisional, inferred and provider-reported states.

## Verification (November 12, 2026)

The 20 new Node tests use controlled sockets, timers and storage. They cover:
replay/live revisions; duplicate/audit handling; late candles; saved-state/cursor
pairing and reload; quota/read errors; reconnect/backoff/watchdog behavior;
late callback rejection; explicit stop/disposal; cursor rejection/rebuild;
separate provider/connection states; unknown/negative ages; and malformed frames.
They are included by the existing `npm test` file pattern; package declarations
and lockfile are unchanged.

Run from `frontend/`:

```sh
node --test src/api/market.test.js
npm test
./node_modules/.bin/oxlint .
./node_modules/.bin/eslint . --no-cache
npm run build
```

Browser verification used an isolated frontend copy, temporary SQLite database
and a controlled backend that made no external provider requests. Its visible
banner states that prices are synthetic and the Yahoo timeout is simulated.
Observed: corrected close 103/volume 25/revision 2 appeared once; source-update
time and age were Unknown; socket connected while provider was Unavailable;
Disconnect/Reconnect worked; navigation back to Travel released the market
subscription and owner (test endpoint reported zero subscribers/owner stopped);
return, reload and rebuild restored one candle at revision 2. A small button-hover
contrast correction was visually checked. Test services and browser tab were
closed afterward. Travel API responses were not exercised by this limited mock
server; existing regression tests remain the evidence for those API behaviors.

![Controlled UI test, not live Yahoo data](../evidence/assignment4-step5/controlled-market-ui.jpg)

This is not evidence of successful live Yahoo access, trading accuracy or broad
accessibility/browser compatibility. Native browser status rendering and the
development WebSocket proxy were exercised. Charts remain the next step.

## Manual review

1. Run the focused test command above; expect 20 passing tests.
2. Start backend/frontend using the existing README commands and open `/#market`.
   A real subscription may create the isolated market SQLite file and poll Yahoo.
3. Inspect status and ages. An unavailable feed and empty table are legitimate;
   no mock prices are inserted by the application. Disconnect/Reconnect and
   navigation should retain saved observations and stop this view's subscription.

Next: candlestick and volume charts consuming the same verified candle-head map,
including late updates, completion/revisions and visible feed provenance.
