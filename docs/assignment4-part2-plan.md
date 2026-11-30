# Assignment 4.2 Step 1: indicators, simulated trading and backtesting plan

Prepared November 18, 2026. **Design only: none of the Part 4.2 functionality or
verification results below is implemented or established by this document.**
Acceptance checks are future requirements, not measured results.

## Baseline and scope

Part 4.1 checkpoint: `73bfa5139081a82d033d72d9780f2181e397732f`.
Reuse its market observation contract, reconciliation journal, isolated storage,
WebSocket delivery and Vue Market view. Preserve Travel/Skills behavior, course
CSVs, secrets, existing databases, Part 4.1 reports and evidence. Current inspection
found pytest, Node tests, Vue and Lightweight Charts already declared, but no
`.github/workflows/` and no declared automated browser-test runner.

This milestone adds this plan and a README link only. No schema, product code,
feed behavior, dependencies, branch, commit or publication changes. No provider
requests. The consumed Part 4.1 Yahoo attempt is not authorization for another.

Existing contracts remain authoritative:

- [Observation identity, reconciliation and journal replay](assignment4-market-storage.md)
- [Yahoo timestamp, volume and completion limits](assignment4-yahoo-ingestion.md)
- [Lifecycle and WebSocket protocol](assignment4-market-stream.md)
- [Client state/cursor and provenance](assignment4-market-view.md)
- [Charts, exact-value table and cleanup](assignment4-market-charts.md)
- [Part 4.1 evidence and limitations](assignment4-final-review.md)

## Proposed defaults and indicator contract

Use AAPL, the existing one-minute interval, and one source/symbol/interval per
run. Currency is USD for this explicitly configured example, not metadata
inferred from any arbitrary symbol. Use 5-observation fast and 20-observation slow
simple moving averages (SMA) of closing prices. Lengths must be positive integers
with fast < slow; store lengths in every run's immutable configuration.

For ordered eligible closes c, SMA(n, i) = sum(c[i-n+1:i+1]) / n. These are counts
of observed completed candles, not guaranteed contiguous clock minutes. Missing
candles stay missing; no zero/forward filling or invented exchange calendar.
Windows may span overnight/session gaps. Expose gaps and this convention in the
UI and run report; do not imply uninterrupted trading or exclude unavailable
candles invisibly. No SMA before its full window, and no crossover before both
SMAs exist at two successive eligible endpoints.

Define D = fast SMA - slow SMA. A bullish crossover changes the last nonzero D
from negative to positive; bearish is positive to negative. Exact equality emits
no crossover and preserves the last nonzero direction. The first established
nonzero direction is not a crossover. Thus above/equal/above cannot repeatedly
buy. A flat start followed by positive alone cannot buy either. Persist the
previous direction for incremental continuation. Display crossings at the
completed candle endpoint that establishes the new sign; distinguish the candle
label, calculated candle end and actual observation/decision availability.

Use stored decimal strings for inputs and exact window sums/sign comparisons
(e.g. rational arithmetic or equivalent cross multiplication); do not compare
rounded chart values. A rational SMA may have a repeating decimal: specify its
output precision and rounding when implementing Step 2, retain exact decision
sign internally, and use a documented tolerance only for display/reference
numeric comparisons. JavaScript numeric values are for drawing, not accounting
or authoritative crossover decisions. Backend calculations are authoritative.

### Unfinished, duplicate, revised and late candles

- Only `accepted` candle heads with `complete=true` enter trading SMA windows.
  Retain `completion_basis`; successor-inferred completion is eligible but is
  explicitly inferred, not provider finality. Never complete from wall-clock
  silence or replace missing provider source-update time with candle end.
- Show provisional candles in the existing chart with their existing labels;
  omit trading SMA points/signals for those endpoints. A historical/provisional
  gap does not magically contribute an eligible close.
- Duplicate/stale/incomplete-regression journal outcomes do not update indicator
  values. Same-ID retry and sequence redelivery cannot create extra signals,
  orders or fills. The journal cursor still scans all outcomes as in Part 4.1.
- An accepted correction or late insertion recomputes affected indicator windows
  and crossing annotations. Implement a simple full recomputation first if
  necessary; rolling append updates are an optimization, not permission to ignore
  historical changes. Batch and incremental results must agree on current state.
- Keep recalculated display annotations separate from immutable trading decisions.
  Never delete or rewrite an executed order/fill because hindsight changes an SMA.
  A run stores the exact input revision/sequence used at each decision.
- For observation-driven simulation, historical corrections/late insertions alone
  create no retroactive trades. Evaluate at most once per newly completed latest
  candle frontier; corrections to an already evaluated frontier do not re-decide.
  Recompute indicator context for the next new frontier. Bootstrap/reconnect
  history warms state and does not place historical orders.

## Simulated execution and accounting contract

This is coursework simulation only: no broker, real orders, borrowing or shorts.
Explicit user action creates a run; mounting Market or reconstructing its cache
must not start a trading account. Defaults: starting cash $10,000; one whole share
per bullish entry; at most one held share; bearish exits sell that held share.
Bullish signals while long and bearish while flat are recorded as ignored with a
reason. No pyramiding, fractional quantity, interest, dividends, taxes or margin.

### Orders and fills

Persist separate signal, decision, order and fill identities with run ID,
configuration version, input candle IDs/revisions, journal boundary, side,
quantity, reason, decision time, execution assumption and status. An idempotency
key `(run, strategy version, decision frontier, side)` prevents duplicates.
Allow at most one pending order. Use pending/filled/rejected/cancelled states;
retain ignored signals separately. Reject buys with insufficient cash and sells
without holdings. An unfilled final order stays pending; explicit stop cancels
it with an audit reason. Do not manufacture a terminal fill or forced sale.

Historical bar-mode execution uses the **next observed candle's open after the
signal candle**, never its own close/open. Process that open before consuming
the next candle's high/low/close. Missing intervals mean the next observed bar,
possibly a later session; disclose that simplification. Do not infer an intrabar
price path, volume capacity, partial fill or actual exchange liquidity.

Default commission is $0 per fill and slippage 0 basis points. Always display
these optimistic assumptions. Support explicitly configured nonnegative per-fill
fees and slippage in later accounting tests: buy price = reference open *
(1 + bps/10000); sell price = reference open * (1 - bps/10000), with slippage
bounded below 10000 bps. Freeze assumptions for the entire run. No silent defaults
that change between simulation and backtest.

For observation-driven execution, historical next-open prices may already predate
the real decision. A pending order may fill only using a subsequently scanned
accepted observation for a candle whose start is at or after the actual decision
availability time **and** strictly after the signal candle's start. Its sequence
must exceed the decision boundary. Freeze that first eligible open as the fill
reference; later open corrections never rewrite it. Persist receipt sequence/time
and candle label separately. If no eligible future bar arrives, stay pending.
This is still a bar-based assumption, not an executable quote at receipt time.
Historical bootstrap data cannot retrospectively satisfy this rule.

### Accounting, rounding and a known example

Use decimal/rational-safe arithmetic from stored prices; never binary floats for
cash/cost/profit. Preserve full supplied decimal price precision, store monetary
amounts as exact decimal strings, and do not round intermediate cash, fees or
basis to cents. Display USD to two places using ROUND_HALF_UP; expose exact
stored amounts in details. Step 3 must choose sufficient arithmetic precision
or exact representation so large/precise inputs cannot silently round balances.
Validate finite values, positive execution prices and supported quantities.

For quantity q, buy price P, sell price S, buy fee Fb and sell fee Fs:

- Buy: cash -= q*P + Fb; open cost basis = q*P + Fb.
- Sell: cash += q*S - Fs; realized P/L += q*S - Fs - released cost basis.
- Unrealized P/L = q*latest observed mark - remaining cost basis.
- Equity = cash + q*mark; total P/L = equity - starting cash = realized + unrealized.

A latest accepted close, even provisional, may mark an open position; label its
revision, completion, source and age. No mark means valuation Unknown, not zero.
Outage retains the last mark as stale/last observed, not a fresh executable price.
For default one-share positions, closing releases all basis. Fees reduce profit;
mark-to-market does not anticipate a hypothetical exit fee. Historical equity
points and decision marks remain immutable; a current display mark may update.

Known test target (not a measured result): start 10000; buy one at 100 with fee 1
=> cash 9899, quantity 1, basis 101. Mark 110 => unrealized 9, equity 10009. Sell
at 110 with fee 1 => cash/equity 10008, quantity 0, realized 8, unrealized 0.
Also test default zero-fee round trip, losing trade, slippage, insufficient cash,
no holdings, duplicate submission, precision boundaries, restart and rollback.

## Two distinct evaluation modes and decision clocks

### Historical bar backtest

Freeze an immutable dataset snapshot, selected time range, provenance label,
content hash, settings and algorithm version. Select current accepted candle
heads through a fixed journal high-water mark for reproducible import, retaining
revision/completion metadata. The journal remains in ingestion order; a separate
export orders unique historical candle heads by candle time. Exclude unfinished
candles from the historical decision dataset, report exclusions/gaps, and do not
sort the original journal or overwrite its data.

Step through historical bars chronologically. At bar open, fill an already
pending earlier order; only after the bar closes update SMA, mark equity and
create a possible signal/order for a future bar. All decision inputs must be in
the current prefix. Do not let the engine access a later close, final full-run
SMA array, revised future value or end-of-run best parameter during a decision.
Warm-up uses only the selected range; do not trade or score a hidden earlier
period. No liquidation at the end: show any open position and pending order.

These candle values may be corrected historical data retrieved later. Assign
only **modeled** close availability at candle end. Do not present it as proof the
application/provider supplied that revision then. Report that this is a
retrospective strategy test under an explicit bar-availability assumption, not
point-in-time market-data validation. Successor-inferred completion and Yahoo's
missing update time preserve that limitation. Late corrections cannot be made
point-in-time merely by sorting candle labels.

### Observation replay / paper simulation

Replay the persisted observation journal in sequence through a fixed boundary,
applying accepted records only, preserving all outcomes in the audit trail.
At each decision, use only that scanned prefix, recorded receipt availability,
completion evidence and the distinct future-bar execution rule above. Sequences
are authoritative when receipts are equal or clocks skew; don't re-sort by
receipt time. Persist any resulting temporal ambiguity. A run records its
starting/bootstrap cursor; history up to that cursor is warm-up only. Reconnects
and restarts resume that same run rather than trading its bootstrap again.

For a poll containing many completed historical candles, only its newest
eligible frontier may be considered once after the atomic poll is consumed;
never treat each row as independently available live minute-by-minute. The
current journal lacks an explicit poll/batch ID in its public contract. Before
observation-driven execution is implemented, define and persist an additive,
reliable ingestion-batch boundary or restrict this mode to fixtures that supply
one. Do not infer batches merely from matching receipt times. Keep Part 4.1's
wire/storage guarantees intact; document and test any future additive change.
Historical bar backtesting does not need that extension.

Neither mode establishes actual fill quality, future profitability, optimal
parameters, real-time feed freshness or unbiased corporate-action treatment.
Use the same pure strategy/accounting primitives but explicit different clocks
and execution policies; do not silently mix results between modes.

### Results and reproducibility

Show source, mode, timeframe, range, candle/excluded counts, gap policy, settings,
starting/ending cash, quantity/basis, realized/unrealized P/L, ending equity,
return `(ending equity / starting cash - 1) * 100`, filled order count, completed
round trips, pending/rejected counts and equity history. Maximum drawdown is
max((running peak equity - equity)/running peak equity), including initial equity.
A no-trade run has zero realized profit and no fabricated win rate. Win rate is
profitable completed exits / completed exits (breakeven is not a win); when no
completed exits exist show N/A. Describe mark timing and whether costs are zero.
Defer annualized returns/Sharpe and optimization until calendars/sample-size
assumptions are justified. Report corporate actions, survivorship/data gaps,
small samples and idealized costs as limitations, not trading recommendations.

## Architecture and persistence boundaries

Proposed backend modules remain under `backend/app/market/`: indicators,
strategy, accounting, backtest, and isolated simulation storage/routes. Keep
pure calculations independent of FastAPI, provider calls and filesystem writes.
Keep `backend/app/main.py` as entry point; future HTTP routes use `/api/market/`.
Use focused reusable Vue components under `frontend/src/components/` and a
small API client. Preserve the read-only Part 4.1 WebSocket contract.

Use a new simulation SQLite database, proposed
`backend/instance/market_simulation.sqlite3`, with its own application/schema ID
and guards against travel, skills and original market paths including aliases.
Do not migrate/open existing databases in Step 1. Later imports read the market
journal without rewriting it. Persist immutable run metadata/dataset or exact
export reference, decision records, orders/fills and marks; atomically update
account state and its processed cursor, with uniqueness constraints. Two requests
cannot spend the same cash or process a frontier twice. Interrupted transactions
must replay safely. Store historical backtest runs separately by ID from paper
runs, and scope caches by run/config/data identity. Clearing a view is not deleting
an account. Explicit new run/reset creates a new auditable run, not overwritten
history. One backend owner drives paper decisions, never one owner per browser.

## Verification plan: trusted reference and independent calculations

Step 2 must check current primary Python standard-library documentation for
`statistics.mean`, Decimal and Fraction before choosing exact supported usage;
record the Python version, references and method in an indicator verification
guide. Do not claim that review or comparison has happened in Step 1.

Use standard-library `statistics.mean` on Decimal windows as an independent
trusted SMA reference, plus small hand-calculated cases and a separate Fraction
oracle for exact equality/crossover decisions. This adds no runtime dependency.
The reference must not call the implementation's rolling-window or crossover
helpers. Compare entire outputs, warm-up masks and crossover candle identities;
use exact signs, and document precision/tolerance for repeating decimal outputs.
A reference SMA alone does not verify crossover conventions: independently derive
crossings using the documented last-nonzero-sign rule and hand examples.

Test constant, increasing/decreasing, known crossings, equality plateaus,
near-equal decimals, fewer than 20/21 eligible bars, missing intervals,
provisional-to-complete, duplicates, revisions and late insertion. For every
prefix, compare append/incremental results with a fresh batch calculation;
repeat after corrections and arbitrary restart boundaries. Confirm ignored
journal outcomes cannot alter state or make duplicate signals.

Backtest tests use handcrafted OHLC fixtures and independently known account
ledgers. A prefix must yield exactly the same past decisions whether or not
extra future bars are appended; a fill may appear only after its eligible future
open is supplied. Test an extreme future price that cannot affect an earlier
signal, delayed completion receipt, revision arriving after a decision, poll
batching, clock skew, no trades, last-bar signal, gap/session boundary, mark
revisions, costs, drawdown and temporary-database persistence/rollback. Run a
controlled complete dataset through both batch and incremental strategy paths
under the same mode/clocks and compare trade ledgers and equity, not just totals.
Different modes need not match because their information clocks differ.

## Browser automation and GitHub Actions

Retain existing Node/pytest checks and commit repeatable browser test sources,
controlled fixtures and assertions, not just screenshots/manual tool notes.
Proposed browser runner: Playwright, introduced only in the browser-test milestone
with current primary documentation review, explanation of development dependency,
lockfile changes and required browser download before installation. No install
or dependency change is authorized by this documentation milestone.

Browser acceptance scenarios: SMA lines and readable crossover markers; warm-up
and provisional labels; unchanged source/age/provider/connection cards; one-share
account and understandable order/fill history; known gain/loss/cost example;
no duplicate order on duplicate message/reload; pending next-bar fill; correction
changes indicator display without rewriting fills; deterministic backtest trades,
equity and no-trade state; gap/unknown/stale warnings; failed request clears stale
results; narrow screen, chart resize and accessible table; leave/re-enter cleanup;
Travel and Skills regressions. Reload/restart must show the same durable account.

Use isolated ports, temporary databases and clearly labeled synthetic responses.
No normal Yahoo poller, broker, LLM, Geoapify or other live provider in tests.
Fail unintended external requests; serve required browser assets locally. Stop
only spawned test services and preserve failure traces/screenshots with labels.

Create a workflow under `.github/workflows/` on every `push` and `pull_request`
without a branch filter that skips the assignment branch. Select supported
Python/Node versions after verifying current primary action/tool documentation;
current frontend engines require Node ^22.18.0 or >=24.12.0. Record tested versions,
use a read-only repository token, review/pin action revisions and permissions,
and avoid secrets. Install declared dependencies in CI (`npm ci` plus backend
requirements), then run backend suite, Node tests, non-fixing Oxlint/ESLint,
production build and controlled browser tests. The current npm lint script fixes
files, so CI must use explicit non-fixing commands or a new check-only script.

Document Python dependency version reproducibility before claiming a clean
reproducible install: current backend requirements are unpinned. Do not silently
upgrade/pin them in this planning step. Browser installation and environment
setup belong in README when introduced. Upload bounded failure artifacts; passing
local checks are not a successful Actions run. Capture the actual published SHA,
Actions run URL/status and browser evidence only after a separately authorized
push; never fabricate a green workflow or submitted commit.

## Implementation sequence and acceptance gates

| Step | Scope | Required gate before moving on |
| --- | --- | --- |
| 1 (this document) | Plan and precise assumptions | Review document coverage/links and protected-file preservation; no implementation claims. |
| 2 | Pure SMA/crossover backend engine | Trusted reference, hand examples, prefix batch/incremental equivalence, revisions/provisional tests; no provider/dependency/UI/account changes. |
| 3 | Pure strategy/accounting plus isolated simulation persistence | Known ledgers, costs, idempotency, atomic transactions and restart tests using temporary databases. Resolve observation batch contract before enabling paper execution. |
| 4 | Historical backtest engine and bounded API | Prefix/no-lookahead tests, immutable dataset/config, next-open fills, complete ledger/equity comparison and explicit mode/provenance. |
| 5 | Vue indicator/account/backtest workstation | Preserve status/chart lifecycle and 4.1 contract; component/client tests and clearly labeled controlled browser verification. |
| 6 | Durable browser suite and push Actions | Explain then add test dependencies, controlled E2E, clean CI setup, all suites/lint/build pass; verify actual Actions after authorized push. |
| 7 | Integrated evidence and Part 2 submission report | Requirement/evidence matrix, replay/restart, real-vs-controlled labels, limitations, published checkpoint/access and 30–60-second video/link per Part 2 rubric. |

Each implementation milestone must run its focused tests and relevant backend
and frontend regression checks; state unrun checks and why. Documentation-only
Step 1 needs link/scope/whitespace checks, not another full application run.
No commit or push is implied by a passing milestone.

## Report and handoff

Create `assignment4/part2/report.md` when Part 2 evidence is available; preserve
`assignment4/part1/report.md` and existing `submission/` copies. Final report:
completed work, design/assumptions, trusted-reference/batch-incremental results,
accounting examples, backtest result meaning/limits, browser and Actions evidence,
repository URL and actual submitted commit, and accessible 30–60-second video.
Part 1's video exception is not automatically a Part 2 exception. Only report.md
goes to Canvas; source stays in the linked accessible GitHub repository.

Next implementation task: Step 2 pure indicator engine with focused tests and
primary standard-library reference verification. No live requests, dependency
installation, simulated trading, charts, commit or push in that next scope.
