# Assignment 4.2 Step 4 historical backtesting and API

Completed November 19, 2026. The backend evaluates the SMA crossover strategy on
frozen historical candle snapshots and saves trades, account results and equity
history. A bounded local API creates, retrieves, pages and replays completed runs.
This is a retrospective bar model, separate from the
[controlled receipt-time simulator](assignment4-part2-simulation.md). It enables
no observation-driven execution, provider fetch, UI or background trading task.

## Historical availability and execution contract

Configuration explicitly identifies `mode=historical_bar`, algorithm
`historical-sma-v1` and policy `next-observed-completed-open-v1`. It inherits the
same explicit source/symbol/interval, USD, 5/20 SMA defaults, $10,000 starting cash,
zero per-fill fees and zero slippage. Tests can configure different lengths/costs.
The controlled simulator still rejects this mode; its receipt-time guards are
unchanged. No timestamp in a stored market observation is rewritten.

A dataset is an immutable collection of unique accepted candle heads, sorted by
candle time for this export only. Each retains its original observation identity,
source/receipt timestamps, persisted sequence, revision and completion basis.
Only completed heads participate in decisions, prices used for fills and equity
steps. Unfinished candles remain in the saved snapshot and exclusion counts; they
are never silently completed. Inferred completion stays labeled inferred and
missing provider update time stays null.

The frozen eligible series is processed one candle at a time:

1. At its **modeled opening time**, execute a prior pending order using only the
   current opening price, configured fee/slippage and the current balance.
2. At its **modeled closing time**, add that closing price to the indicator state
   and mark account equity at that close.
3. Evaluate the crossover using that completed prefix. A new order can execute
   only at the next selected completed candle's open, never its own close/open.

Equality, warm-up and crossover conventions reuse the verified indicator engine.
The numerical projection uses private computational positions/revision 1 for the
already frozen heads; these are not new journal observations. Outputs retain
original evidence sequences/revisions, including late-arriving corrected heads.
No original market journal sequence is reordered or changed.

Historical availability at candle end is an explicit **model assumption**. These
may be corrected candle values retrieved much later. Their actual receipts,
source updates or inferred completion evidence may postdate the simulated time.
A successful run does not establish that the application/provider supplied that
revision at the modeled decision time. Sorting corrected historical heads cannot
establish point-in-time validity. It is not observation-journal replay.

The next eligible completed candle may occur after missing/provisional intervals
or across a session gap. Such gaps are reported; no prices are interpolated and
no exchange calendar is inferred. The execution policy name explicitly includes
completed candles. No fills use excluded unfinished bars. Selected range bounds
use exact aware datetimes, with full candle containment; warm-up uses only that
selected range, with no hidden preceding data.

There is one whole-share position, no pyramiding, shorts or borrowing. A bullish
crossing enters while flat and a bearish crossing exits while long. Opposite
account states ignore the signal with a recorded reason. Nonpositive opening
prices reject an order, rather than creating a free share; insufficient cash
also rejects without charging a fee or inventing a fill. The final candle cannot
fill its own signal. Open positions and pending final orders remain visible;
there is no forced liquidation. A completed stored backtest never executes that
pending order later or subscribes to the feed.

## Frozen input and isolated persistence

`backtest.py` contains configuration/snapshot/result models, `BacktestEngine.step`
and `run_backtest`. The stepping interface has access to one completed candle at
a time; opening execution precedes close/indicator calculations. Pure results
contain immutable orders, fills, completed round trips, decisions and equity
points. Exact account operations reuse Step 3's accounting primitives. Run
creation, snapshot import and persistence live in `backtest_storage.py`.

Two input forms are supported:

- **Submitted snapshot:** explicit accepted-head evidence plus `controlled` or
  `submitted_historical` provenance. This is a caller label, not independent
  verification of an upstream source. A supplied journal boundary is checked
  against all head sequences; otherwise no actual journal watermark is invented.
- **Local market journal:** read the configured existing market database using a
  SQLite URI with `mode=ro`, query-only mode and one read transaction. Capture its
  high-water mark once unless an explicit earlier boundary is requested. Select
  each candle's latest accepted record through that boundary; duplicate, stale
  and incomplete-regression outcomes cannot replace a head. The importer never
  constructs MarketStore or creates a missing source database. It performs no
  Yahoo fallback. SQL range pruning is padded, then exact Python datetime checks
  enforce containment without relying on floating date arithmetic at the edges.

A snapshot stores provenance, capture time, selected range, source/symbol/interval,
label, optional captured journal boundary and exact candle evidence. Its SHA-256
covers all those content fields except capture time: identical content captured
again gets the same hash. Original observation receipt times remain inside the
hash. Changing history, revisions, range or provenance changes it. Configuration
and algorithm/execution versions are separately frozen with the run.

A new isolated database is proposed at `backend/instance/market_backtests.sqlite3`.
It is **not created at import, startup, or an empty list request**; creation occurs
only on an explicit backtest request. Tests use temporary paths. Guards refuse
travel, skills, original market and controlled simulation databases and their
aliases; incompatible application IDs/schema versions/foreign tables are refused.
The API also protects its configured travel/skills/market paths.

`backtest_runs` stores the immutable request, configuration, snapshot/hash and
result together in one atomic row. Calculation finishes before the short write
transaction. Failed/interrupted calculation saves no partial run; SQL failure
rolls back the insert. Retrying the same run ID and serialized request returns
its original frozen result, including when a default-boundary source has since
changed. Different inputs under that run ID return a conflict. Concurrent same-ID
requests commit one winner and return it. New data/settings require a new run ID.
There is no mutation/delete or observation-driven command endpoint.

Restart restores completed runs directly. Replay recomputes from the saved
snapshot/configuration and compares the entire result, without consulting the
current source database. A changed snapshot hash or result fails verification.
Interrupted computation is recomputed from the beginning on retry; there is no
persistent mid-run checkpoint, asynchronous job scheduler or partial-run resume.
An in-memory engine can be reconstructed from its completed prefix, which is
verified at every restart boundary. Local SQLite remains trusted storage, not a
tamper-proof audit system.

## Accounting and performance results

Money retains exact decimal strings and rational arithmetic from Step 3, including
fees in cost basis. Slippage increases buy prices and decreases sell prices.
No dividends, corporate actions, interest, taxes, liquidity/volume capacity,
spread model, partial fills or intrabar price path is simulated.

Equity history includes starting cash and each completed candle close after any
opening fill. Profit is realized only on a completed exit; held positions use the
last modeled close for unrealized P/L. No hypothetical exit fee is deducted.
Reported results include cash, quantity/basis, realized/unrealized/total P/L,
ending equity, filled/pending/rejected orders and completed round trips.

Return = (ending equity / starting cash - 1). Drawdown is the maximum decline
from a running equity peak over the **initial and close-sampled** equity history;
it is not worst intrabar drawdown. Exact fractional return/drawdown strings are
provided alongside percentage strings rounded to 34 significant digits, half-even.
Win rate counts profitable completed exits; breakeven is not a win. No completed
exit gives null/N/A, rather than zero or an invented success rate. Annualization,
Sharpe, optimization and parameter-selection claims are outside this milestone.

### Controlled known example

Six synthetic bars, 1/2 SMAs and $1 fees produce:

| Event | Reference/execution | Cash | Quantity | Cost basis | Realized P/L | Equity |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Initial | — | 10000 | 0 | 0 | 0 | 10000 |
| Bullish signal on bar 3 | Pending only | 10000 | 0 | 0 | 0 | 10000 |
| Buy at bar 4 open; mark its close | Open 100, close 110 | 9899 | 1 | 101 | 0 | 10009 |
| Bearish signal on bar 5 close | Close 1, sell pending | 9899 | 1 | 101 | 0 | 9900 |
| Sell at bar 6 open | Open 110 | 10008 | 0 | 0 | 8 | 10008 |

The last bar also creates an unfilled bullish order, preserved as pending. Return
is 0.08%; sampled maximum drawdown is exactly 109/10009. With 100 bps slippage and
the same fees, cash ends at 10005.9 and realized P/L is 5.9. These are controlled
accounting examples, not actual Yahoo data or evidence of a profitable strategy.
See [full calculated example](../evidence/assignment4-part2-step4/controlled-backtest.json)
and its [exact API request](../evidence/assignment4-part2-step4/controlled-request.json).

## Bounded API

The router is registered in the existing FastAPI entry point. Existing routes,
market lifecycle/transport, Travel and Skills are otherwise unchanged. API calls
use local/supplied historical data; they do not subscribe or dispatch providers.

| Method and path | Behavior |
| --- | --- |
| `POST /api/market/backtests` | Create or retry an immutable run from config and a submitted snapshot/local journal selection. |
| `GET /api/market/backtests` | Small run summaries; `after_sequence` and `limit` (1–100). |
| `GET /api/market/backtests/{run_id}` | Configuration, snapshot metadata/hash, exclusions/gaps, final account and performance summary. |
| `GET /api/market/backtests/{run_id}/items/{section}` | Frozen page of candles, orders, fills, trades, decisions, equity or gaps; `offset` and `limit`. |
| `POST /api/market/backtests/{run_id}/replay` | Recalculate and verify the saved run; no source/provider lookup or new trades. |

A minimal local-journal request is:

```json
{
  "run_id": "local-history-example",
  "config": {"dataset_identity": "local-history-example"},
  "data": {"kind": "market_journal"}
}
```

Omitting `through_sequence` captures the existing source watermark once. Optional
aware `start`/`end` select a fully contained range. This example does not promise
that a local market database exists or contains the default AAPL scope. A missing
source returns unavailable; opening the Market view or fetching Yahoo is not a
backtest fallback. For an explicit synthetic example, use the saved request linked
above. Submitting a new request would create only a new backtest database/run;
no normal project store was created while testing this milestone.

Limits: creation body <=1 MiB, counted while streaming even without Content-Length;
<=1000 input heads and <=1000 SMA length; per-candle canonical payload <=8192 bytes;
monetary digit/exponent limits are checked before raw decimal canonical expansion.
Frozen snapshot <=8 MiB and result <=16 MiB; item pages contain 1–100 entries,
with offset 0–1001. The list query extracts small SQL summary fields rather than
loading all full run payloads. SQL source export has a finite progress-handler
budget and short lock timeout; a large/expensive journal can be refused. These
are cardinality/size/query budgets, not a guaranteed wall-clock service SLA.

Responses distinguish 413 body limit, 415 content type, 422 validation/unsupported
range or numerical size, 404 unknown run, 409 conflicting immutable request and
503 storage/source failure. Details do not expose source paths, SQL or raw input.
Successful creation/retry returns 201 with `status=completed`, mode, provenance,
limits/assumptions and account summary. Exact currency amounts are JSON strings.
The create handler manually enforces streaming limits; the linked request models
and examples document its JSON body. No browser UI has been added.

## Verification and preservation

Measured November 19, 2026:

- **55 focused historical/API tests passed**.
- **785 backend tests passed**, including all previous 730 cases.
- **120 frontend tests passed**, non-fixing Oxlint/ESLint and production build passed.
- Two pre-existing FastAPI/Starlette test-client deprecation warnings remain.

Tests compare known and seeded independent Fraction ledgers with the engine,
check future-price/prefix invariance, next-open timing, initial/warm-up/no-trade
states, exact costs/drawdown, original revision/unknown metadata preservation,
unfinished/gap behavior, pending final orders, snapshot ambiguity/range limits,
byte/price-exponent limits, read-only export at fixed boundaries despite later
corrections, retries/concurrency/rollback, foreign/protected databases, separate
process replay and API restart. Large source selections are refused/narrowed in
controlled fixtures. No claim is made about a browser session, fresh installation,
GitHub Actions run or real-data backtest performance.

Evidence: [check summary](../evidence/assignment4-part2-step4/checks.json),
[focused output](../evidence/assignment4-part2-step4/focused-tests.txt),
[backend output](../evidence/assignment4-part2-step4/backend-tests.txt),
[frontend output](../evidence/assignment4-part2-step4/frontend-tests.txt),
[read-only export proof](../evidence/assignment4-part2-step4/readonly-export.json),
[preservation](../evidence/assignment4-part2-step4/preservation.json).
Tests/builds reused installed dependencies and wrote temporary databases/build
output outside the repository. No dependencies, provider requests, commits or
pushes were added; existing project databases, CSVs, environment files, previous
modules/reports and evidence are preserved. The existing main.py changes only
register the new lazy historical API and its path/clock configuration.

Focused command from the repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 backend/.venv/bin/python -m pytest -p no:cacheprovider backend/tests/test_market_backtest.py
```

Next: Step 5 Vue indicators/account/backtest presentation with clearly labeled
controlled browser evidence. Keep source/ages/availability visible and preserve
chart cleanup, Travel/Skills behavior and the Part 4.1 observation contract.
The ingestion-batch prerequisite still blocks observation-driven execution.
