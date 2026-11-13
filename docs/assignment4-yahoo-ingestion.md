# Assignment 4.1 Step 3: Yahoo Finance chart ingestion

This guide records its implementation milestone. See the [Step 7 integrated
requirements/evidence review](assignment4-final-review.md) for the current outcome
and limits; earlier statements about future steps are historical.

## Source review (November 11, 2026)

Primary Yahoo help identifies exchange-dependent quote delays and distinguishes
real-time from delayed quotes. The available text does not promise a universal
refresh cadence for downloaded minute candles:

- [Yahoo exchange/data-provider guidance](https://help.yahoo.com/kb/SLN2310.html)
- [Yahoo real-time data guidance](https://help.yahoo.com/kb/SLN29023.html)

Yahoo help full-page requests returned HTTP 429 during this review; the primary
pages' indexed text was available. No supported, public Yahoo chart API schema
or per-candle finality guarantee was established. The chart transport is an
unofficial integration and may return authentication/access/rate-limit failures.

The upstream yfinance project's own implementation provides primary evidence of
how that client consumes Yahoo chart responses, rather than a Yahoo service
guarantee. Its [history implementation](https://github.com/ranaroussi/yfinance/blob/main/yfinance/scrapers/history.py)
requests `/v8/finance/chart/{symbol}` with range/interval parameters. Its
[quote parser](https://github.com/ranaroussi/yfinance/blob/main/yfinance/utils.py)
associates Unix-second timestamps with OHLC and volume arrays. Those implementations
do not provide a per-row revision identifier, snapshot update timestamp or finality
flag for this adapter. A direct chart URL was inaccessible through the research
tool. This step makes no claim of a successful live Yahoo fetch.

## Exact field meanings and limits

| Field | Adapter behavior |
| --- | --- |
| `timestamp[i]` | UTC candle label/opening time, saved as `candle_start`; not a snapshot revision timestamp. |
| `source_time` | Explicit `null`: per-candle as-of/update time is unavailable. Neither receipt time, HTTP Date, candle end, nor `regularMarketTime` substitutes for it. |
| `received_at` | Application UTC clock sampled after the full HTTP body is received. Preserved separately from source metadata. |
| OHLC | Unadjusted quote-array values, validated and persisted as decimal strings. No adjusted-close substitution, repair or corporate-action adjustment is applied. |
| Volume | The row's reported candle-volume snapshot, replacing its prior value on correction. Never add it across overlapping polls; never substitute quote-level day volume, zero-fill missing volume or derive trade counts. Zero is valid when actually supplied. No exchange coverage or precise volume-unit guarantee is inferred from the undocumented transport. |
| Completion | Application inference: a later valid candle timestamp at/after this candle's end marks `complete=true`, with `completion_basis=successor_observed` and the actual later timestamp preserved as evidence. This is interval closure, not provider-confirmed finality; corrections remain allowed. |
| Latest candle | `complete=false`, `completion_basis=unknown`, even after wall-clock close or overnight. No exchange-calendar/last-session-bar finality rule is implemented. |
| Update frequency | `interval=1m` selects candle width, not an update guarantee. This module is one-shot: no polling loop or push connection. A future caller must choose its cadence; do not label it Yahoo's cadence. |
| Feed status | `available` means a usable response was retrieved, not that the data is real-time or recent. `timeliness=unknown` is explicit. Candle age and receipt age must remain distinct in the later UI. |

Scope is one symbol, one-day range, one-minute bars, regular-session request
(`includePrePost=false`), EQUITY or ETF metadata. Other instrument types are
reported unavailable/unsupported rather than assuming comparable volume semantics.
No API credentials or dependencies are added. Existing `httpx` performs the HTTP
request with a 10-second operation timeout, a 2 MB decoded-body cap, a 2000-row cap
and disabled redirects. It is not a hard end-to-end deadline for a slowly trickled
response. There is no cookie/crumb acquisition, browser impersonation, automatic
retry, alternate endpoint or synthetic-data fallback. Access denial is a real
unavailable result, not silently replaced data.

## Integration and reconciliation

`backend/app/market/yahoo.py` exposes async
`ingest_yahoo_once(symbol, store, client=None, now_provider=..., receipt_id_provider=...)`.
The caller supplies a `MarketStore`; there is no route, import/startup effect or
scheduler. A fresh receipt UUID plus symbol/candle timestamp produces stable local
observation IDs within that receipt; these are not Yahoo-assigned IDs. To retry
already parsed observations, retain their IDs and receipt timestamps. A fresh
fetch is a fresh receipt; unchanged snapshots are journaled as duplicates.

Parsing validates symbol, instrument type, interval, unique timestamps and exact
array alignment before storage. Malformed envelopes are unavailable. Null or
invalid individual rows are skipped and reported as degraded if usable rows
remain; all unusable rows mean unavailable. Only valid rows supply completion
evidence. Provider row order is retained; completion evidence is calculated by
timestamp independently of row order. Future-dated rows are skipped rather than
used as evidence (local clock skew can therefore degrade a response).

The minimally extended Step 2 contract allows an explicitly missing source update
time and records completion provenance. Existing JSON records read with defaults,
and retry comparison normalizes legacy JSON before checking identity. No schema
migration or travel/skills change is required.

When both snapshots have known source update times, existing stale-time rules
apply. When either is unknown, conflicts use persisted ingestion sequence; no
provider chronology is invented. This cannot identify a cached old snapshot with
changed values as stale. Keep one serial polling owner in the later lifecycle
integration to avoid overlapping requests; even then upstream cache ambiguity
remains. Candle identity still distinguishes late historical bars, and completed
candles cannot silently revert to incomplete. A correction received alone without
successor evidence may be retained as `incomplete_regression` until a response
supplies completion evidence. Replay preserves every recorded outcome.

`MarketStore.ingest_many` validates a complete batch, then commits reconciliation,
journal rows and candle heads in a single transaction. Any conflict/storage failure
rolls back the batch. Storage failures propagate as storage errors rather than
being mislabeled as provider outages.

## Unavailable-feed demonstration and verification

`backend/tests/test_market_yahoo.py` uses only synthetic, labeled Yahoo-shaped
responses through `httpx.MockTransport`. It exercises timeout, connection failure,
401/403, 429, HTTP failure/redirect, invalid/oversized JSON, provider errors, empty
results, malformed arrays and missing data. Each failure reports a sanitized
reason, performs no retry, and preserves previously stored market observations.
The test suite also verifies correction/duplicate handling, volume replacement,
unknown timestamps, inferred completion, old JSON compatibility, atomic rollback,
restart/replay, precision, out-of-order rows, and caller-owned HTTP client lifetime.
No actual Yahoo outage or successful live response is claimed by these tests.

Run from the repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 backend/.venv/bin/python -m pytest -p no:cacheprovider backend/tests/test_market.py backend/tests/test_market_yahoo.py
```

Next step: a single-owner feed lifecycle and backend-to-browser WebSocket delivery,
with separate provider status, connection status and replay behavior. Charts and
an actual live-fetch demonstration remain later steps.
