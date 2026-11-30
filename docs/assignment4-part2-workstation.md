# Assignment 4.2 Step 5 Market workstation

Completed November 20, 2026. The separate Vue Market view now displays completed
candle SMAs/crossovers and an immutable historical account workstation with run
controls, orders, fills, completed trades and equity history. Current source,
ages, connection, provider availability and Unknown source-update time stay
visible. Observation-driven execution remains disabled. Existing Travel/Skills
caching, market journal/replay/cursor semantics and application databases are
preserved. See the [Part 2 plan](assignment4-part2-plan.md).

## Current indicators and chart presentation

`POST /api/market/indicators` is the only new calculation adapter. It accepts a
bounded snapshot of current accepted heads plus context cursor and SMA lengths,
uses the verified exact backend engine and returns completed endpoints, original
sequences/revisions, exact fractions, 34-digit decimal values and crossing
annotations. It is a projection, not an account command. It neither opens storage
nor polls a provider. Request streaming limits are shared with the existing
backtest endpoint without changing its response/error contract. Raw price limits
are checked before decimal expansion. Mixed scopes, hidden ranges, invalid
lengths, heads beyond the supplied cursor and more than 1,000 heads are rejected.

The default current SMAs are 5 and 20 observed completed closes, editable in the
view. Provisional candles remain visible in price/volume but never enter these
windows. Completion inference and unknown source-update metadata are retained.
Warm-up has no invented values or initial crossover. Equality and last-nonzero
sign conventions remain Step 2's. The complete supplied head collection is used;
exceeding the calculation limit shows an error rather than truncating a window.

`marketWorkstation.js` debounces head/configuration changes, aborts replaced
requests and checks response cursor, endpoint revisions and point uniqueness.
Age/status-only frames do not trigger another calculation. Changing heads clears
old overlays while recalculation is pending; late or mismatched results cannot
replace a newer projection. Recalculate is an explicit retry. None of this
advances or saves the market client's durable journal cursor.

Two line series share the price pane with the existing candlestick series;
reported replacement volume remains in the aligned lower pane. Purple is fast,
amber is slow, and arrow markers identify backend crossovers. Markers are
annotations, not fills: the known historical example has three crosses but only
two fills and one final pending order. The chart labels candle opening times;
a cross is established at that completed candle's close. Revisions/late insertions
replace line/marker data, and points with mismatched revisions are omitted.

The existing installed Lightweight Charts 5.3 API was checked against its primary
[series API](https://tradingview.github.io/lightweight-charts/docs/api/interfaces/ISeriesApi),
[createSeriesMarkers](https://tradingview.github.io/lightweight-charts/docs/api/functions/createSeriesMarkers)
and [marker plugin API](https://tradingview.github.io/lightweight-charts/docs/api/interfaces/ISeriesMarkersPluginApi),
plus installed type declarations. No library installation or upgrade was needed.
Marker primitives detach before chart removal; chart observers, crosshair
callbacks and scheduled frames are disposed on unmount. Existing replay fitting
and selected-window behavior remain, and overlay-only refresh does not reset zoom.
TradingView attribution is retained.

The current indicator table exposes exact fractions, rounded decimal output,
crossover, revision and completion. Existing exact-price/candle tables remain.
Numeric drawing can lose precision or fail for extreme values; calculations and
stored strings are never replaced with chart numbers.

## Historical controls and account results

The historical workstation is loaded separately on demand. It uses the existing
bounded backtest API; no new execution, backtest or accounting engine is introduced.
Controls select saved local journal history or a snapshot of browser heads, SMA
lengths, starting cash, fee, slippage and optional ISO range bounds with explicit
timezones. A submitted synthetic snapshot has an explicit Controlled synthetic
data provenance choice. A source label alone does not authenticate an upstream
provider; the controlled harness carries a persistent synthetic-data banner.

The run ID stays unchanged for retries. A distinct ID is required for changed
immutable inputs. Retry last request sends the exact copied payload, not edited
form values. Creation/open/replay clears the old account while loading a complete
result. A failed or superseded operation cannot leave an older account looking
like the requested result. Missing local history shows an error with no provider
fallback. No create request is dispatched automatically on mounting the view.

The client loads metadata and bounded pages for candles, orders, fills, trades,
decisions, equity and gaps. It verifies run/hash/section, page totals/progress,
record shapes, count consistency and unique order/fill identities before displaying
the bundle. Partial or mixed-run results are rejected. Saved selection stores
only a versioned run ID in its own browser key; balances/configuration always
reload from SQLite-backed API responses. No account balance or source cursor is
reconstructed from that selection. List refresh is separate from the selected
immutable result. The first 100 run IDs are listed; any known valid ID can also
be entered manually. A network abort does not undo an already completed server
creation; its unchanged run ID is the recovery key.

A loaded run identifies provenance, source/symbol, selected range, capture time,
journal boundary, snapshot SHA-256 and frozen settings. It shows exact-string
cash, quantity/basis, realized/unrealized/total P/L, equity, return, close-sampled
drawdown, completed exits, win rate and pending/rejected order counts. New live
observations do not change this account or place orders. The separate Step 3
controlled simulation store is not wired to a feed or automatic trading owner.

The historical price/volume/SMA chart uses saved candles and saved decision
annotations, independent of the current feed chart. Its equity chart includes
starting cash and completed closes. Exact tables have 20-row UI pages and retain
original receipt times separately from modeled fill times. No-trade results show
N/A win rate and no invented entries. Settings, costs, next-selected-completed-open
execution, gaps, inferred finality, pending final orders and lack of forced
liquidation remain explicit. See [the historical timing and limitations](assignment4-part2-backtesting.md).

## Controlled browser verification

All browser checks used temporary storage and `httpx.MockTransport` through the
real parser, store, feed service, WebSocket client, calculation endpoints and Vue
components. **No external Yahoo/model/provider service was contacted.** Oscillating
synthetic observations exercise the default 5/20 lines and a visible bullish
cross. A separately seeded six-candle 1/2-SMA known ledger is labeled controlled.

Observed in the browser:

- 29 initial candles: 28 completed and one provisional. Both SMAs and warm-up
  labels were visible; source-update time/age stayed Unknown.
- Applying controlled late data/revisions produced 30 candles, 29 completed and
  one provisional. Latest close 104.2, volume 3000 and revision 2 were retained;
  the saved account remained unchanged.
- The known ledger showed cash/equity 10008, realized P/L 8, zero held shares and
  one pending order. Its fills were 100/110 with fees 1/1; the table distinguished
  modeled fills from later original receipt times. Saved replay matched.
- Provider outage showed Unavailable while the socket stayed connected. Receipt
  age grew, charts remained and the frozen account stayed at 10008.
- A new synthetic browser snapshot run created through the UI during that outage
  showed cash 9893, one share, basis 107, unrealized P/L -1.8 and equity 9998.2.
  This losing example is not represented as strategy profitability evidence.
- Reusing its ID with changed fee produced a conflict and removed the old result/
  historical charts. A separate slow-100 warm-up/no-trade run showed cash 10000,
  zero exits and win rate N/A.
- Reload and controlled service restart restored the selected saved run and its
  exact account. The feed journal reopening comparison passed.
- At desktop width 1280 the document width was 1280 and chart width 1046. At
  width 390, document width was 390 and charts resized to 316 without page
  overflow. The temporary viewport override was reset.
- Leaving Market removed all three chart containers, with zero subscribers and
  no polling owner. Returning created two price/volume charts and one equity
  chart, without accumulation. Sampled browser warning/error lists were empty.
  Travel/Skills source behavior is covered by the regression suites; this
  restricted harness is not a full browser acceptance test of those features.

See [browser observations](../evidence/assignment4-part2-step5/browser-verification.json),
[controlled account screenshot](../evidence/assignment4-part2-step5/controlled-account-desktop.jpg),
[SMA/marker screenshot](../evidence/assignment4-part2-step5/controlled-sma-desktop.jpg),
[equity screenshot](../evidence/assignment4-part2-step5/controlled-charts-desktop.jpg)
and [mobile screenshot](../evidence/assignment4-part2-step5/controlled-mobile.jpg).
These are synthetic screenshots, not real Yahoo/browser-market evidence.

## Repeatable isolated demonstration and cleanup

From the repository root, with existing installed dependencies:

```sh
PYTHONDONTWRITEBYTECODE=1 backend/.venv/bin/python -m backend.scripts.run_market_workstation_demo
```

Open `http://127.0.0.1:5189/#market`. The banner states synthetic prices/not live
Yahoo. The launcher starts only its own backend/frontend on 8768/5189 and uses
new temporary databases. `controlled-ledger` is available under Saved runs: open
it for the known account. Current browser snapshot + Controlled synthetic data
can create additional explicit test runs. The normal app configuration never
imports this harness. The previous controlled demo keeps its original default
fixture; only an optional chart-factory injection was added.

A later demonstration starts a fresh source database. If the browser retains an
older demo cursor, select **Rebuild saved market data** before subscribing again;
the existing Part 4.1 protocol cannot infer database replacement from overlapping
sequence numbers. This resets only that isolated origin's market cache. Historical
selection IDs may also refer to a previous temporary run; choose the seeded run
or create a new ID rather than assuming a temporary account survives harness exit.

Press Ctrl+C in the launcher terminal to stop only its services. Browser testing
found that SIGTERM-based shutdown could leave the temporary backend folder. The
new launcher isolates child sessions and sends each one graceful SIGINT, then
waits for exit. The verified leftover synthetic folder was removed. A bounded
follow-up start/stop check exited 0, dispatched zero provider polls/subscriptions
and left no owned demo temporary directory. Test tabs were closed and all test
ports were released. See [launcher cleanup proof](../evidence/assignment4-part2-step5/demo-cleanup.json).

## Automated checks and remaining work

Final measured checks on November 20, 2026:

- **9 focused backend adapter/harness tests passed**.
- **27 new frontend client/chart tests passed**. An initially shared mutable mock
  response was isolated so deliberate corruption tests cannot contaminate others.
- **794 backend tests and 147 frontend tests passed**, including existing behavior.
- Non-fixing Oxlint/ESLint and production build passed. Historical UI is split into
  a deferred component; the final eager chunk is 498.62 kB. Build output is outside
  the repository, so Vite reports its normal external-output-directory notice.
- Two existing FastAPI/Starlette test-client deprecation warnings remain. The
  launcher-only cleanup correction subsequently passed its focused smoke check.

Evidence: [check summary](../evidence/assignment4-part2-step5/checks.json),
[backend output](../evidence/assignment4-part2-step5/backend-tests.txt),
[frontend output](../evidence/assignment4-part2-step5/frontend-tests.txt),
[focused backend](../evidence/assignment4-part2-step5/focused-backend.txt),
[focused frontend](../evidence/assignment4-part2-step5/focused-frontend.txt),
[preservation](../evidence/assignment4-part2-step5/preservation.json).

Existing dependencies were reused; no install/upgrade, commit or push occurred.
Existing databases, CSVs, environment files, earlier reports and numerical/storage
contracts were preserved. Browser evidence is a controlled session, not a new
committed end-to-end runner or proof of continuous market freshness. Broad
cross-browser/accessibility coverage, a clean dependency install and actual
GitHub Actions results remain unverified. The durable browser suite and push
workflow are Step 6. Observation-driven execution still requires the documented
ingestion-batch prerequisite before any future enablement.
