# Assignment 4.1 Step 4: backend lifecycle and WebSocket delivery

This guide records its implementation milestone. See the [Step 7 integrated
requirements/evidence review](assignment4-final-review.md) for the current outcome
and limits; earlier statements about future steps are historical.

## Runtime behavior

The existing FastAPI lifespan now creates and starts one `MarketFeedService`,
then closes it in `finally` during shutdown. Startup is lazy: ordinary travel or
skills use opens no market database, HTTP client or polling task. The first valid
market subscription opens the isolated market store and starts one shared polling
owner. Further subscribers share that owner; the last disconnect cancels and awaits
it and closes its HTTP client. Request cancellation shields subscription cleanup.
Shutdown also cancels an in-flight poll or interval wait and wakes active streams.

The default service requests AAPL, regular-session one-minute bars, using the
existing Yahoo adapter. There is one immediate poll followed by a 60-second wait
after each completed attempt. This is application-selected cadence, not an upstream
refresh guarantee. A 20-second asynchronous deadline bounds each poll; provider
HTTP operations retain their own 10-second timeouts. Synchronous local SQLite work
still uses its existing SQLite lock timeout and cannot be interrupted mid-call by
the asyncio deadline. There are no overlapping polls, per-client pollers, retries
inside a poll, synthetic fallbacks or model calls. Later polling attempts continue
after provider failures while a subscriber remains connected.

Use the README's single-worker Uvicorn command. The owner is per application
process, not a distributed lock across multiple workers or independent servers.
Do not run other ingestion owners against this store concurrently. The symbol is
configured by the backend service (AAPL by default), not by client messages.
No environment or dependency installation changes are needed. FastAPI's existing
AnyIO dependency supports cancellation shielding.

Modules:

- `backend/app/market/service.py`: owner, subscriptions, deadlines and status.
- `backend/app/market/routes.py`: WebSocket and replay protocol.
- `backend/app/market/storage.py`: adds read-only stream clock summaries; no schema migration.
- `backend/app/main.py`: lifespan integration and market router registration.

This follows the current [FastAPI lifespan pattern](https://fastapi.tiangolo.com/advanced/events/)
and [Starlette WebSocket APIs](https://starlette.dev/websockets/). The WebSocket
tests use the documented [FastAPI TestClient pattern](https://fastapi.tiangolo.com/advanced/testing-websockets/).

## Endpoint and protocol version 1

Connect directly to:

```text
ws://localhost:8000/api/market/ws?after_sequence=0
```

The endpoint is a receive-only observation subscription; client application
commands are closed with code 1008. A future frontend needs its own WebSocket
client; existing Vue HTTP calls are unchanged, and Vite's proxy is not configured
for WebSockets in this backend-only step.

Frames are JSON text messages:

| Type | Meaning |
| --- | --- |
| `connected` | `protocol_version=1`, symbol, requested `after_sequence`, connection status, and the fixed `replay_through` high-water mark. |
| `status` | Provider availability, storage/runtime state and separate freshness clocks; also sent on change and approximately every five seconds while idle. |
| `observation` | Original persisted `sequence`, `candle_id`, `revision`, reconciliation `outcome`, full `observation`, and `mode=replay` or `live`. Decimal prices remain strings and absent source time remains null. |
| `replay_complete` | `cursor` through the initial fixed replay boundary. |
| `checkpoint` | `cursor` through a newly delivered live journal segment. |
| `error` | Sanitized reason, such as invalid/ahead cursor or unavailable storage. |

Initial replay sends all matching journal outcomes after the requested cursor
through the captured boundary. This includes duplicates and rejected/stale entries
for audit. Consumers update candle state only for `outcome=accepted`, preserve
local revision semantics, and deduplicate redelivery by durable sequence/observation
ID. Apply records to a map by candle identity; historical candles may arrive late.

Live delivery subsequently scans the same SQLite journal strictly after the last
scanned sequence. A poll committing while replay is sending therefore appears in
the next segment, never between subscription registration and an ephemeral queue.
Generation-predicate notifications avoid missed wakeups; heartbeat scans also detect
already committed appends without a notification. No observation queue grows with
a slow client. Pages hold at most 250 journal records, and sends/close attempts have
a ten-second deadline. A slow client is closed with 1013 and reconnects from its
last successfully applied cursor.

The journal cursor is global to the dedicated market database. Frames filter to
the configured Yahoo symbol and 60-second interval, but checkpoint cursors include
scanned rows for other symbols/sources. After applying preceding frames, save the
checkpoint or replay-complete cursor with the reconstructed state. A client may
also retain the last applied observation sequence. Resuming a nonzero cursor
requires the matching prior state; a new empty UI must start at zero to reconstruct
it. Cursors survive service restart because sequences are persisted in SQLite;
the server does not save per-browser acknowledgements. Do not reuse a cursor after
replacing/resetting its database; discard corresponding state and restart at zero.

Delivery is resumable, not a claim of exactly-once processing across a broken
connection. A crash after client receipt but before saving state/cursor can cause
redelivery. There is no pruning in the current store. Historical replay can take
time as the journal grows; retention/compaction and indexed summary optimization
remain future work. SQLite reads and reconciliation are synchronous local work;
large datasets or sustained writes require profiling before broader deployment.

## Connection, provider and freshness are independent

`connection_status=connected` describes a socket that can currently receive
frames. A future browser must use its own close/error events to mark itself
disconnected; the server cannot deliver a reliable disconnected frame over an
already broken socket.

`provider_status` is initially `unknown`, then `available`, `degraded` or
`unavailable` from the adapter. `provider_reason` and `provider_checked_at` preserve
the last reported check. An outage does not close a healthy socket or erase saved
candles. Storage errors have their own `storage_status`/`runtime_error`, and an
unexpected poll/client failure is not mislabeled as a Yahoo outage. Provider
status is process-local and resets to unknown in a newly created service; persisted
observations remain available for replay and age calculation.

`freshness` contains `as_of`, `latest_candle_start`, `last_received_at`, `source_time`,
`candle_age_seconds`, `receipt_age_seconds`, `provider_update_age_seconds`,
`clock_skew` and `timeliness=unknown`. The latest candle is selected from accepted
heads by candle timestamp; the most recent receipt includes duplicates and other
audit outcomes for this stream. These are different clocks. No provider update
age is invented when `source_time` is null. Negative ages are retained and flagged
as clock skew. No exchange calendar is used to relabel old data fresh after close.

Application shutdown closes active streams with 1001. Bad cursors/unsupported
commands use 1008; temporary service/slow-client conditions use 1013; storage-read
failure uses 1011. Invalid or ahead cursors never start provider polling. Only
complete stored batches enter the journal, and raw provider/internal exceptions
are not sent to clients.

## Verification and manual action

The controlled tests cover shared ownership, last-client cleanup, cancellation,
slow send, poll timeout, shutdown while subscribed, initial and resumed replay,
append during deliberately blocked replay, heartbeat discovery, restart with a
new service, provider outage/recovery, separate clocks, cursor rejection, storage
failure, wire identity and actual default-adapter wiring through mock HTTP.
All stores are temporary. No actual live Yahoo availability or browser-rendered
interface is claimed by these ASGI tests.

From the repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 backend/.venv/bin/python -m pytest -p no:cacheprovider backend/tests/test_market_stream.py
```

Expected: 28 passed. The full market suite includes the earlier storage and
adapter tests. Existing travel/skills tests must continue to pass.

The usual backend startup command now exposes the socket. Connecting to that
endpoint starts real Yahoo polling and may create only `backend/instance/market.sqlite3`;
disconnecting its last subscriber stops the polling. This controlled test command
does not open the project database or contact Yahoo.

Next: frontend market view and WebSocket state/cursor handling, then candlestick
and volume charts with visible provenance, age, completion and feed status.
