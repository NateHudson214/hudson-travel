# Assignment 4.2 Step 3 simulated accounting and persistence

Completed November 19, 2026. The backend now has pure, explicitly invoked
simulation transitions and an isolated SQLite event journal. Controlled tests
verify accounting, costs, retry/concurrency behavior, rollback and restart.
There is no UI, HTTP route, backtest runner, broker connection or automatic
observation-driven execution in this milestone. Existing Part 4.1 behavior and
storage remain unchanged. See the [Part 2 plan](assignment4-part2-plan.md).

## Modules and explicit run configuration

- `backend/app/market/accounting.py`: exact arithmetic, one-share balance changes,
  slippage, fees, valuation and USD display formatting.
- `backend/app/market/simulation.py`: immutable run settings, decision/order/fill
  identities, controlled events and pure state transitions. It reuses the
  [verified indicator engine](assignment4-part2-indicators.md).
- `backend/app/market/simulation_storage.py`: isolated persistence, idempotency,
  serialized transactions, bounded event pages and deterministic event replay.
- `backend/tests/test_market_simulation.py`: synthetic numerical/strategy examples
  and temporary-database checks. No network provider is used.

A run requires a caller-supplied run ID, dataset identity, configuration and
aware creation time. Defaults are $10,000 cash, USD, AAPL, one-minute bars,
5/20 SMAs, zero per-fill fee and zero slippage. The source label defaults to the
existing adapter's `yahoo finance`; tests explicitly use `controlled`. USD is an
explicit configuration restriction, not inferred metadata for arbitrary symbols.

Settings are frozen for a run, including strategy version and execution policy.
The only accepted mode is **controlled** and the policy is
`explicit-future-open-v1`. Other modes are rejected. Creating/mounting the normal
application does not create a run, start simulation or open its storage. All
timestamps, records and commands must be supplied explicitly; the pure modules
sample no clock and perform no I/O.

`new_simulation` creates pure state. `transition(state, command)` produces a new
immutable `Transition` containing state, status, reason and an optional effect key.
It neither changes the old state nor owns retry tracking; persistent callers use
`SimulationStore.apply` for retry-safe behavior.

## Controlled decision, order and fill rules

`DecisionEvent` supplies an explicit, strictly ordered, bounded journal prefix
(maximum 10,000 records), availability time and event ID. Source/symbol/interval
must match the run. Previously consumed prefix records cannot be changed or
truncated. A later prefix must also include the exact accepted evidence already
used for fills and marks. Decisions cannot predate their input receipts or
completed candle/end/source/completion-evidence clocks. Ambiguous future-dated
clock metadata is rejected in this controlled policy rather than granting a
future close to a decision.

The existing indicator engine reconstructs accepted heads and calculates the
crossing; the caller does not submit an arbitrary buy/sell signal. Provisional
candles do not participate. Warm-up, equality and first-direction behavior follow
Step 2. Bootstrap advances context without placing orders. At most the newest
completed frontier is considered per explicit command. Re-evaluating that same
frontier, including after a correction, does not create another order. Duplicate
and stale audit outcomes preserve context without creating repeated trades.

A bullish crossover while flat creates one pending one-share buy. A bearish
crossover while long creates one pending one-share sell. Bullish while long,
bearish while flat, no crossover and an already pending order are retained as
ignored decision events with reasons. There is no pyramiding, shorting, leverage,
fractional quantity or immediate signal-candle fill. No other account writer is
registered with the application.

Each order retains its signal event ID, deterministic order ID, decision time,
processed journal boundary, complete frontier evidence and the accepted completed
input revisions used by the calculation. Its stable decision key includes run,
strategy version, candle identity and side. The event journal preserves the full
input prefix, including revisions and ignored outcomes. Order status can become
filled, rejected or cancelled; prior event results remain immutable.

`FillEvent` must name the matching pending order and supply accepted `Evidence`.
`Evidence.from_record` refuses duplicate/stale/rejected outcomes. The evidence
sequence must exceed the order's decision boundary. Its candle must start strictly
after the signal candle and at or after actual decision availability. The fill
command cannot predate receipt or the candle label. Thus the opening price of a
bar already underway when the decision arrived cannot be used retrospectively.
The reference open, chosen execution price, fee, quantity, evidence revision and
receipt metadata are frozen in a separately identified fill.

This primitive validates an explicitly supplied eligible future opening; it does
**not** select the first eligible observation from a feed. A future owner must do
that deterministically. It can receive an opening snapshot after its labeled open;
the modeled price is not a quote guaranteed executable at receipt time. Historical
backtests need a separate, explicitly modeled availability policy in Step 4;
the controlled receipt-clock guard must not silently be removed to permit them.

Insufficient cash rejects the pending buy at fill time, without a fill or fee.
Direct accounting helpers reject selling without holdings and buying while long.
Fees that would create negative cash are rejected too. A pending final order
remains pending. `StopEvent` cancels a pending order and stops the run without
selling a held share or fabricating profit. Subsequent new commands are rejected;
a previously persisted identical retry can still return its original result.

## Exact accounting and valuation assumptions

Inputs are finite decimal strings, Decimal values or integers; floating-point
prices and booleans are rejected. Arithmetic uses exact rational operations and
integer conversion back to terminating decimal strings. No intermediate cash,
fee, basis or profit is rounded to cents, and the caller's Decimal context cannot
change results. Inputs and computed monetary results are bounded to 1,000
coefficient digits and absolute decimal exponent 1,000; unsupported magnitudes
raise an error and cannot partly update storage. This is bounded exact coursework
accounting, not unrestricted numerical capacity.

Default commission is zero and slippage is zero. Optional frozen per-fill fees
are nonnegative; slippage must be nonnegative and less than 10,000 basis points.
Buy execution price = reference open * (1 + bps / 10000); sell execution price =
reference open * (1 - bps / 10000). Both use exact arithmetic. No spread model,
partial fills, volume capacity, liquidity, interest, dividends, taxes or corporate
actions are simulated. Zero default costs are optimistic assumptions.

For the one-share position:

- Buy reduces cash by price + fee and assigns that full amount as cost basis.
- Sell increases cash by price - fee, realizes proceeds minus cost basis and
  releases the entire position/basis.
- Unrealized P/L = observed marked value - remaining cost basis.
- Equity = cash + observed marked value; total P/L = realized + unrealized.
- `usd` produces two-place ROUND_HALF_UP text for display only; exact amounts
  remain available in state and JSON storage.

`MarkEvent` retains source, candle identity, sequence, revision, receipt time and
completion metadata. A provisional accepted close is allowed and stays labeled
provisional. Older marks/redelivery do not roll back the current mark; a later
accepted revision can change current valuation without changing a fill. A held
position without any mark has Unknown equity/unrealized/total P/L; flat equity is
cash. There is no assumed exit fee in unrealized P/L. The last mark remains
last-observed data as it ages; no freshness, provider availability or executable
price guarantee is invented. No automatic age clock or status UI is added here.

### Independently known ledger

The following is controlled synthetic accounting, not Yahoo or trading evidence:

| Action | Cash | Shares | Open basis | Realized P/L | Unrealized P/L | Equity |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Start | 10000 | 0 | 0 | 0 | 0 | 10000 |
| Buy at 100 with fee 1 | 9899 | 1 | 101 | 0 | Unknown until marked | Unknown until marked |
| Mark at 110 | 9899 | 1 | 101 | 0 | 9 | 10009 |
| Sell at 110 with fee 1 | 10008 | 0 | 0 | 8 | 0 | 10008 |

The same synthetic strategy/order/fill ledger passes through SQLite, reopens and
replays to the same state. An independent 100-basis-point case buys at 101 and
sells at 108.9 with fee 1 on each fill, finishing with cash 10005.9 and realized
P/L 5.9. Zero-cost gain/loss/breakeven cases, 80-decimal inputs and hostile Decimal
precision/trap settings are also checked.

## Isolated SQLite journal and atomicity

`SimulationStore(path)` requires an explicit path. The proposed future normal
path is `backend/instance/market_simulation.sqlite3`; no project simulation
file was created in Step 3. Imports and application startup instantiate no store.
Tests exclusively use temporary databases.

The constructor checks dedicated application ID/schema version and refuses
foreign/unsupported databases. Default guards cover travel, skills and existing
market paths, including resolved symlinks and existing hardlink aliases. A caller
can add protected paths for other local inputs. No existing database is migrated.

`simulation_runs` holds immutable initial configuration/state and the current
account projection. `simulation_events` holds a durable sequence, run/event IDs,
canonical command JSON, original transition result and optional effect key.
Orders, fills, marks and their evidence are structured exact-string JSON within
these states/results; there are no separate order/fill SQL tables in this version.

Each new event uses one short `BEGIN IMMEDIATE` transaction: read the current
account, calculate the transition, insert the event and replace account state,
including its processed decision-prefix cursor. SQLite serializes competing
writers; two connections cannot spend the same cash or create two pending orders.
Unique `(run_id,event_id)` and `(run_id,effect_key)` constraints add duplicate
protection. SQL failure at journal insert or account update rolls back the entire
transaction. Domain-validation failure leaves state and event history unchanged.

An identical serialized event ID/payload returns the **original** transition,
even after later events. Different payload under that ID raises a conflict.
Use `state(run_id)` for the latest account after a retry. Equivalent monetary
spellings are not silently treated as the same serialized request. Creation retry
with the same run/configuration/time returns current state; changed initial
settings under that run ID conflict. A new/reset account requires a new run ID;
there is no destructive reset/history-clear function.

`state.cursor` identifies the decision input prefix; it does not pretend that a
fill or mark has independently consumed intervening market decisions. The
simulation event sequence is a separate persisted replay cursor. `events` offers
bounded pages (1–1000) with after/through bounds. `replay` reads a consistent
SQLite snapshot, starts from initial state, reapplies explicit commands and
compares every original transition and final projection. It makes no provider
request or new execution choice. This is local audit/reproducibility support,
not a tamper-proof database or an observation-feed consumer.

## Ingestion batch prerequisite before observation-driven execution

The Part 4.1 journal has no durable poll/batch identifier in its public contract.
Matching receipt times is not a reliable batch boundary. Receiving many old
completed candles in a single poll cannot be represented as separate live
minute-by-minute decisions at their historical closing/opening prices.

Before a real observation-driven owner is enabled, separately design and test:

1. A durable batch identity and committed sequence boundary associated atomically
   with all observations from one successful ingestion batch; replay must preserve
   it, including batches containing only duplicates or historical corrections.
2. Bootstrap/reconnect boundaries versus newly available data, with at most one
   newest eligible completed-frontier decision per consumed batch. Historical
   revisions/late inserts alone cannot re-execute an old decision.
3. An exactly defined first eligible future-opening selection rule, decision and
   receipt clocks, and recorded treatment of clock skew/unknown provider updates.
4. Atomic owner progress/account updates, crash/retry recovery and one serial
   simulation owner independent of how many browser views subscribe.
5. Controlled mixed-batch/revision/outage/restart tests and compatible additive
   persistence/protocol changes without rewriting Part 4.1 history.

Step 3 adds none of those feed changes. Its controlled decision prefixes and
explicit fills are fixtures/caller inputs, not evidence that real poll batching
or live paper execution has been solved. Part 4.1's consumed live request remains
exhausted; no further provider call is authorized by this milestone.

## Verification results and commands

Final controlled checks on November 19, 2026:

- **62 focused simulation cases passed**.
- **730 backend cases passed**, including the previous 668 cases.
- **120 frontend cases passed**, non-fixing Oxlint/ESLint and production build passed.
- Two pre-existing FastAPI/Starlette test-client deprecation warnings remain.

Tests cover known ledgers, fees/slippage, exact precision, no borrowing/shorting,
scope/config validation, bootstrap, pending/ignored decisions, provisional marks,
revisions without rewritten fills, future-opening/availability guards, conflicting
requests, same/different-event concurrency, SQL failure/rollback during decisions
and fills, protected/foreign databases, independent runs, pending-order restart,
separate-process replay and detection of a changed saved projection. An import
test forbids SQLite opening/socket connections to verify the modules stay inert.

See [check summary](../evidence/assignment4-part2-step3/checks.json),
[focused test output](../evidence/assignment4-part2-step3/focused-tests.txt),
[full backend output](../evidence/assignment4-part2-step3/backend-tests.txt),
[frontend output](../evidence/assignment4-part2-step3/frontend-tests.txt),
[known ledger evidence](../evidence/assignment4-part2-step3/controlled-ledger.json)
and [preservation checks](../evidence/assignment4-part2-step3/preservation.json).
Existing installed dependencies were reused. Pytest temporary databases and build
output were directed outside the repository. No browser session, fresh install,
GitHub Actions run, backtest performance or live-feed result is claimed.

Focused command from the repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 backend/.venv/bin/python -m pytest -p no:cacheprovider backend/tests/test_market_simulation.py
```

Next: Step 4 historical backtest engine and bounded API with an explicit historical
bar-availability/execution policy, immutable dataset provenance, prefix/no-lookahead
tests and independently checked trades/equity. Preserve this controlled policy's
receipt-time rules rather than silently conflating the two modes.
