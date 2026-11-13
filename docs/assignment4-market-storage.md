# Assignment 4.1 Step 2: observation contract and SQLite storage

This guide records its implementation milestone. See the [Step 7 integrated
requirements/evidence review](assignment4-final-review.md) for the current outcome
and limits; earlier statements about future steps are historical.

Implemented backend-only, with no feed calls, routes, charts, WebSockets, new
dependencies, startup hooks, or changes to travel/skills storage.

## Contract

`backend/app/market/contracts.py` defines an immutable Pydantic `MarketObservation`.
Identity is the tuple `(source, symbol, interval_seconds, candle_start)`, encoded
as a JSON array to avoid delimiter collisions. Source is stripped/lowercased;
symbol is stripped/uppercased. An adapter must use a consistent source identifier.
Only fixed-duration intervals of 1–86400 seconds are supported at this step;
calendar months, exchange calendars and session alignment are not implemented.
The interval is half-open: `[candle_start, candle_end)`.

Each receipt supplies a stable `observation_id`, timezone-aware `candle_start`,
`received_at` and an explicitly nullable `source_time`, nonnegative finite decimal OHLC prices,
nonnegative integer volume and an explicit boolean `complete`. Prices must fit
within low/high. Timestamps normalize to UTC, and decimals retain precision in
JSON strings. `source_time` means the provider's as-of/update time for this
snapshot, NOT the candle's opening label. When known, it cannot precede the opening time. Step 3 represents unavailable per-candle update time as null.
`received_at` is captured by ingestion and is not used as an ordering authority.
Clock skew is allowed and both times are preserved. A future adapter must document
which provider fields support these meanings rather than inventing source times.

Completion is supplied explicitly; storage does not infer completion from silence
or wall-clock time. Provider-reported completion requires a known `source_time >= candle_end`.
Step 3 additionally supports explicit successor-based completion evidence; see
[Yahoo mapping and limitations](assignment4-yahoo-ingestion.md).

## Atomic reconciliation

`MarketStore` uses short `BEGIN IMMEDIATE` transactions and one connection per
operation. `market_observations` is an append-only application journal;
`market_candles` points to the latest accepted observation for each identity.
Every new observation ID receives a durable monotonic journal sequence.

1. Same observation ID and canonical full payload: return the original record;
   no extra journal row. A retry must retain its original receipt timestamp.
   Reusing an ID for any changed content raises `ObservationConflict`, rolls back,
   and cannot alter the original record. Capture a genuinely new receipt under a
   new ID if its receipt time differs.
2. Older source time than the current candle, when both times are known: journal as `stale`; retain current
   state and revision. A late observation for a different candle is independent
   and may be accepted as that candle's first revision.
3. Same provider snapshot (including source time), new receipt ID: journal as
   `duplicate`, preserving the new receipt timestamp without incrementing revision.
4. Complete-to-incomplete changes: journal as `incomplete_regression`, retaining
   the completed head. Completed candles may still receive completed corrections.
5. Otherwise accept and increment that candle's revision (starting at 1).
   Equal source timestamps with different values use persisted ingestion sequence
   as the explicit tie-breaker. A later source timestamp with unchanged values is
   a new revision because it advances the provider's as-of metadata.

Rejected/duplicate entries record the revision current at ingestion, not a new
candle revision. `revision` is locally assigned, not a provider revision number.
No provider revision metadata is assumed available. A delayed correction with an
older source time is retained as stale rather than overwriting a newer snapshot.
An identical old snapshot after a correction is likewise stale when its source
time is older; equal-time conflicts follow the documented arrival tie-breaker.
This is deterministic, but cannot resolve an upstream equal-time ambiguity.
When either source update time is unknown, use persisted ingestion order rather
than claiming provider chronology; cached old snapshots cannot be identified
reliably from the available metadata. Step 3 adds atomic `ingest_many` for an
entire poll. Legacy JSON records remain readable and retries normalize defaults.

## Replay and restart

`replay(after_sequence=0, through_sequence=None, limit=500)` returns all outcomes
in persisted ingestion order, with a maximum page size of 1000. Obtain
`high_watermark()` once and pass it as `through_sequence` on every page for a
stable replay while new data arrives. Continue after the last returned sequence.
Do not sort by source time or receipt timestamp; late data and clock skew would
change the original sequence. Start with empty state and apply only `accepted`
records, replacing the candle by identity. Other outcomes remain visible in the
audit stream but do not modify the reconstructed state. Stop at any saved sequence
to reconstruct that historical prefix. Timestamps, completion and revision are
returned unchanged; replay performs no network requests or fresh reconciliation.

## Isolation and verification

The optional default path is `backend/instance/market.sqlite3`. Nothing opens it
at import or FastAPI startup. Tests explicitly use temporary paths. Existing
travel/skills paths and their symlink/hardlink aliases are refused. SQLite
application ID and schema version identify market files; foreign databases and
unknown schema versions are refused without schema changes. There is no retention
or pruning yet. Database files are trusted local storage, not tamper-proof logs.

From the repository root, run:

```sh
PYTHONDONTWRITEBYTECODE=1 backend/.venv/bin/python -m pytest -p no:cacheprovider backend/tests/test_market.py
```

Tests cover contract validation, decimal/time normalization, idempotent retries,
ID conflicts, duplicates, revisions, late updates, completion, independent candle
identity, restart, bounded replay with concurrent append, concurrent writers,
foreign-database preservation and unsupported schemas.

Step 3 implements the [Yahoo adapter and explicit metadata limitations](assignment4-yahoo-ingestion.md).
WebSocket delivery and charts remain future work.
