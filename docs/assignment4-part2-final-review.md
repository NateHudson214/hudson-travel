# Assignment 4.2 Step 7 — integrated evidence and submission review

Reviewed November 30, 2026 (America/New_York). This review uses the supplied Part 2
instructions, current source/tests and retained evidence. It adds documentation
and evidence only; it does not change the implementation or enable trading.

The [Part 2 report](../assignment4/part2/report.md) is a **local draft**. The working
tree remains on `codex/assignment4-part1-market-data`, based on Part 1 commit
`73bfa5139081a82d033d72d9780f2181e397732f`. That commit does not contain Part 2.
No files were staged, committed, pushed, published or submitted in this step.
No dependency installation or provider request occurred.

## Evidence categories

| Category | What was actually established | What it does not establish |
| --- | --- | --- |
| Earlier actual Yahoo request | [Part 1 retained artifact](../evidence/assignment4-step7/live-attempt.json): one HTTP 200, 391 AAPL observations, November 12 at 9:36 PM New York time; temporary journal reopen matched. | New retrieval in Part 2, continuously changing market-hours prices, source-update/finality metadata, or live execution. |
| New offline evaluation of saved actual Yahoo data | [Frozen-run result](../evidence/assignment4-part2-step7/saved-yahoo-historical-backtest.json): original artifact hash, all modeled orders/fills/trades/decisions/equity, configuration and snapshot hash; temporary storage/replay and independent checks. | A new provider response, a live paper account, point-in-time revision availability, real-market browser verification, or profitability beyond this modeled session. |
| Controlled simulations | [Numerical/accounting suites](../backend/tests/test_market_simulation.py), [historical tests](../backend/tests/test_market_backtest.py), [retained browser source](../frontend/e2e/market-workstation.spec.js), [new browser results](../evidence/assignment4-part2-step7/browser-results.json), earlier Step 5 screenshots. | Actual Yahoo outages, actual orders/fills, real-market performance or continuous feed timeliness. |
| Configured hosted checks | [Workflow](../.github/workflows/checks.yml) and static YAML/event/pin review. | A successful GitHub Actions run. No Part 2 push/PR event, Linux install, hosted test result or failure-artifact delivery has been observed. |

The browser banner explicitly labels synthetic prices; source/status cards retain
the normal Yahoo adapter label within that controlled harness. Saved synthetic
accounts have controlled provenance. The offline actual-data run was not loaded
into this synthetic browser session. Its result is a separate saved artifact.

## Requirement to verification matrix

“Verified locally” means source inspection plus the cited local assertions; it
is not a hosted, published or submitted version claim.

| Supplied Part 2 requirement | Implementation and evidence | Status / limit |
| --- | --- | --- |
| Display two different-length SMAs | `indicators.py`, `MarketView.vue`, `marketChart.js`; [indicator tests](../backend/tests/test_market_indicators.py), [browser tests](../frontend/e2e/market-workstation.spec.js). Defaults 5/20; lines and exact table. | Verified locally, controlled browser. Optional EMA/MACD/RSI not implemented or required. |
| Display their crossover | Last nonzero exact SMA difference determines bullish/bearish transitions; equality retains direction; first direction is context. Chart arrows and table are recalculated annotations. | Hand crossings, plateaus, near-equality and browser crossover/colored-line assertions pass. Render uses numeric approximation; decisions use exact values. |
| Apply SMA crossover in simulated account | `simulation.py` explicit controlled commands and `backtest.py` historical strategy reuse verified SMA/accounting logic. Bullish buys while flat, bearish sells while long. | Verified controlled/historical execution. No observation-driven owner or live paper account; if continuous feed-driven trading is expected, that remains unimplemented. |
| Track orders and fills | Immutable identities, status/reasons, modeled time, price, fees and original evidence; paged API and UI tables. | Known ledger, next-open, pending/rejected, idempotency, conflicts, restart and browser assertions pass. No broker or actual fill claim. |
| Track cash and positions | One-share long/flat account, starting cash 10000, basis includes entry fee; no negative cash, borrowing, shorts or pyramiding. | Independent ledgers, insufficient-cash rejection and browser values pass. |
| Track realized/unrealized P/L | Exact proceeds minus basis on exit; marked value minus open basis while held; equity cash plus marked value. Unknown mark remains unknown in controlled primitives. | Gain/loss/breakeven, fees/slippage, exact arithmetic and 391 actual-data equity-point identities pass. No assumed exit fee in unrealized P/L. |
| Understandable account and history | Account cards, orders/fills/trades/decisions/candles/equity tables, price and equity charts, no-trade N/A states. | Four durable browser scenarios plus [Step 5 controlled screenshots](assignment4-part2-workstation.md#controlled-browser-verification) and client/chart tests. Broader usability/accessibility remains unverified. |
| Document execution/account assumptions | [Simulation contract](assignment4-part2-simulation.md), [historical policy](assignment4-part2-backtesting.md), [plan](assignment4-part2-plan.md). | Config/costs frozen. Explicit next-selected-completed-open, gaps, no forced liquidation, rounding and model exclusions documented. |
| Evaluate strategy on historical data | Submitted snapshots/read-only journal exports; frozen dataset/config/run; new offline run on saved actual November 12 Yahoo bars. | 390 completed bars, one provisional excluded; 24 fills/12 round trips; exact results below. Synthetic histories independently test edge cases. |
| Use only information at each decision time | Engine fills pending order at current open before consuming that close; decisions see completed prefix only. `test_extreme_future_closes_cannot_change_earlier_decisions_or_open_fill` and every-prefix tests. | No-lookahead verified **within the frozen-bar model**. Actual receipt/finality availability at modeled closes is not established; corrected retrospective data are not point-in-time evidence. |
| Show trades and account performance | UI tables/close equity, return/drawdown, completed exits/win rate; full actual-data trades/equity artifact. | Controlled browser and offline actual-data results verified separately. Offline actual-data result was not displayed in browser. |
| Explain results and uncertainty | [Report](../assignment4/part2/report.md), assumptions/limits below and historical UI text. | One session is insufficient for generalization; no annualized/Sharpe/optimization claim. Zero default costs are optimistic; close sampling misses intrabar drawdown. |
| Trusted-reference SMA/crossover verification | Independent `statistics.mean` over Decimal/Fraction windows; independent window/sign scan and explicit hand 2/3 example in [Step 2 guide](assignment4-part2-indicators.md). | 46 focused cases are included in passing backend suite. Reference verifies mathematics and stated crossover convention, not a vendor strategy or market validity. Saved actual series adds 780 mean/warm-up comparisons. |
| Compare batch/incremental | Every controlled prefix, seeded data/revisions/late insertion, all restart boundaries; historical incremental/prefix and independent Fraction ledger tests. | Passing suites; final saved actual-data SMA projection also matches batch/incremental exactly. |
| Explain unfinished and revised candles | Only accepted completed heads enter SMA/backtest windows. Provisional excluded; completion provenance retained; late/revised heads rebuild annotations; saved runs immutable. | Tests and UI labels pass. No fabricated source-update time, candle interpolation, summed replacement volume or rewritten historic fills. |
| Known-example accounting | Independent 100→110, fee 1 each: cash 10008, realized 8; slippage/loss and zero-cost examples; rollback/concurrent/restart tests. | 62 focused simulation cases plus historical/browser examples; current full suite passes. |
| Keep browser tests | Versioned Playwright source/config/fixtures and test-only guarded launcher; fresh contexts, one worker, zero retries, temporary stores. | Four current local Chromium scenarios pass; provider outage/replay/chart integrity/cleanup and Travel/Skills navigation pass. Firefox/WebKit and full accessibility audit not established. |
| Automated checks on pushes with GitHub Actions | Push and pull_request, no branch/path filters; pytest, Node tests, non-fixing lint, build, browser setup/test; full-SHA actions, read-only token, no secrets. | Configured and statically checked. **Hosted verification pending separately authorized push.** |
| Report completed work/design/results/limitations and supporting links | [Draft report](../assignment4/part2/report.md), this matrix and Step 2–6 evidence. | Prepared locally. New support links are relative until a Part 2 commit is published; convert to commit-pinned GitHub links before Canvas. |
| Repository URL and submitted commit | Origin is `https://github.com/NateHudson214/hudson-travel.git`; Part 1 HEAD verified locally. | Repository URL included; **submitted Part 2 SHA and instructor access verification pending**. Do not reuse Part 1 SHA as Part 2. |
| Accessible 30–60-second video | Part 2 rubric requires one link showing Part 2 features. | **Pending: no Part 2 video/link provided or reviewed.** Part 1 video/exception is not reused as Part 2 evidence. |
| Upload only report.md; keep source in GitHub | Report/checklist state the exact format. | No upload made. Do not upload source/ZIP; finalize all blockers before selecting the report. |

## Offline actual-data result and its meaning

The source artifact SHA-256 is
`1a85a4da35065ae5081efd8783bc49bb105dbed6c0ca92ba0dc0c3bf7386b5b1`.
Its 391 accepted records retain original sequence/revision, identity, receipt
and completion metadata. The 390 inferred-complete bars are eligible; the final
21:00 UTC candle remains provisional. All per-candle source-update times remain
null. The source labels span 14:30–21:00 UTC on November 12; the snapshot end
21:01 includes that excluded final one-minute candle. Original receipts are
after the session, not evidence of availability at the simulated closes.

Run `saved-yahoo-20261112-5-20`: historical policy
`next-observed-completed-open-v1`, algorithm `historical-sma-v1`, 5/20,
10000 USD cash, one share, fee 0, slippage 0. USD is an explicit model setting.
Snapshot hash:
`848e395d0684d069a3e8d25bddbe144373f6af120000df9d1ec58c009c9682a3`.

| Result | Exact value / interpretation |
| --- | --- |
| Cash / ending equity | 9997.88385009765625 USD |
| Realized / total P/L | −2.11614990234375 USD (about −$2.12) |
| Position / unrealized P/L | Flat / 0 USD |
| Return | −0.0211614990234375% |
| Maximum close-sampled drawdown | 0.02271155349592413484633389020148549% |
| Fills / completed round trips | 24 / 12 |
| Win rate among completed exits | 16.66666666666666666666666666666667% |
| Pending / rejected orders | 0 / 0 |

An independent Fraction ledger checked every fill/account change and all 391
initial/close equity points. Independent standard-library exact means checked
780 SMA/warm-up entries. Stored run reopen, identical retry and full snapshot
replay matched; the temporary database was removed. This establishes computation
on the saved actual data under this configuration. It does not establish a
profitable strategy, real executable fills, live price changes, or live paper
trading. There is no second Yahoo request.

## Current integrated local checks

[Step 7 check record](../evidence/assignment4-part2-step7/checks.json):
**801 backend tests**, **147 frontend tests**, **4 Chromium scenarios**, non-fixing
Oxlint/ESLint and production build passed. Source test files were not modified.
The two pre-existing FastAPI/Starlette deprecation warnings remain. Vite’s
external-output-directory notice is expected because the build went to /tmp.
A first build needed permission to write Vite's ignored configuration cache;
the authorized rerun passed. No dependency or application correction was made.

This step uses the original installation: Python 3.14.7, Node 24.20.0,
Playwright 1.65.1 and Vite 8.2.2. Step 6 separately verified a clean npm-ci tree
with locked Vite 8.2.4. The final enhanced browser suite now also passed in the
original installation. No fresh package/browser installation was performed here.
The existing Chromium headless shell cache was reused.

Logs: [backend](../evidence/assignment4-part2-step7/backend-tests.txt),
[frontend](../evidence/assignment4-part2-step7/frontend-tests.txt),
[lint](../evidence/assignment4-part2-step7/lint.txt),
[build](../evidence/assignment4-part2-step7/production-build.txt),
[browser](../evidence/assignment4-part2-step7/browser-tests.txt).
[Browser result summary](../evidence/assignment4-part2-step7/browser-results.json)
records zero retries/flaky/skipped tests, no unexpected external requests and no
page errors/Vue warnings. Its synthetic loss ledger ends at 9986.1 after 100-bps
slippage and $1 fees; this is distinct from the actual-data historical result.

[Preservation/cleanup](../evidence/assignment4-part2-step7/preservation.json)
checks existing files/databases/CSVs/environment files against the pre-step
hashes, and test ports/temp stores after shutdown. No normal application database
was used for the offline run. Prior reports, source, dependencies and evidence
remain unchanged apart from the README's new Step 7 entry.

## Remaining submission gates

1. Review exactly which uncommitted Part 2 files belong in a checkpoint, including
   the Step 4 fixture used by the durable browser harness. Preserve ignored local
   files/databases and prior `submission/` copies. No staging/commit is authorized
   by this review.
2. With separate authorization, create the intended Part 2 commit and publish it.
   Verify that exact version on GitHub, capture successful hosted Actions run
   URL/status and inspect its checks. Resolve any Linux/CI failure before claiming
   push automation verified; current static/local results cannot substitute.
3. Record one 30–60-second Part 2 demonstration with truthful synthetic labels;
   include its accessible link and verify instructor playback/access. No Part 2
   video is currently established. The supplied Part 2 rubric includes it.
4. Finalize `assignment4/part2/report.md`: submitted SHA, accessible commit-pinned
   supporting links, hosted check evidence and video link. Verify instructor
   repository access. Until then it is a draft, not a ready-to-upload report.
5. Student uploads only the finalized `report.md` to Canvas. Do not upload code
   or a ZIP. No submission action occurred in this step.

Practical limitations include frozen corrected history versus true point-in-time
availability; no live simulation owner/batch contract; a 1,000-head historical
run limit; unmodeled corporate actions, liquidity, intrabar execution, interest,
taxes and spread; optimistic default costs; single-worker market operation;
trusted local SQLite rather than tamper-proof storage; and numeric chart
precision. These are disclosed limits, not proven capabilities.

## Reproduce the offline check without provider calls

From the repository root with existing dependencies, create `/tmp/assignment42-step7`
and run the following through `backend/.venv/bin/python -`. It reads only the
retained Yahoo artifact and uses new temporary SQLite storage. It does not invoke
the live checker. Output goes under `/tmp`, so it cannot replace the archived
Step 7 result. Exact results and hash should agree; review/capture time can differ.

```python
from pathlib import Path
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from hashlib import sha256
from statistics import mean
from fractions import Fraction
import json
from backend.scripts.market_browser_test import block_external_connections
from backend.app.market.backtest import BacktestRequest
from backend.app.market.backtest_storage import BacktestStore
from backend.app.market.contracts import MarketObservation
from backend.app.market.storage import ObservationRecord
from backend.app.market.indicators import SMAConfig, SMAEngine, calculate_smas
out=Path('/tmp/assignment42-step7');source=Path('evidence/assignment4-step7/live-attempt.json');raw=source.read_bytes();data=json.loads(raw)
records=[ObservationRecord(r['sequence'],MarketObservation.model_validate(r['observation']),r['outcome'],r['revision']) for r in data['observations']]
assert len(records)==391 and all(r.outcome=='accepted' for r in records)
request=BacktestRequest.model_validate({'run_id':'saved-yahoo-20261112-5-20','config':{'dataset_identity':'saved-yahoo-20261112','source':'yahoo finance','symbol':'AAPL','interval_seconds':60,'fast':5,'slow':20,'starting_cash':'10000','fee':'0','slippage_bps':'0'},'data':{'kind':'snapshot','provenance':'submitted_historical','through_sequence':data['high_watermark'],'candles':[{'sequence':r.sequence,'revision':r.revision,'observation':r.observation.model_dump(mode='json')} for r in records]}})
denied=block_external_connections()
with TemporaryDirectory(prefix='assignment42-step7-offline-') as folder:
    path=Path(folder)/'historical.sqlite3';store=BacktestStore(path)
    run=store.create(request,datetime.now(timezone.utc));reopened=BacktestStore(path)
    assert reopened.get(run.run_id)==run and reopened.replay(run.run_id)==run
    assert reopened.create(request,datetime.now(timezone.utc))==run
    temporary_folder=Path(folder)
assert not temporary_folder.exists() and denied==[]
batch=calculate_smas(records,SMAConfig());engine=SMAEngine();engine.extend(records);assert engine.points==batch
closes=[];comparisons=0
for point in batch:
    closes.append(Fraction(point.record.observation.close))
    for length,value in [(5,point.fast),(20,point.slow)]:
        expected=mean(closes[-length:]) if len(closes)>=length else None
        assert value==expected;comparisons+=1
# Independent fill ledger and equity identity: no production accounting helpers.
value=run.result.model_dump(mode='json');cash=Fraction(10000);quantity=0;basis=Fraction(0);realized=Fraction(0)
complete=[r for r in records if r.observation.complete]
for point in value['equity']:
    for fill in [f for f in value['fills'] if f['bar_index']==point['bar_index']]:
        price,fee=Fraction(fill['execution_price']),Fraction(fill['fee'])
        if fill['side']=='buy':
            assert quantity==0;cash-=price+fee;basis=price+fee;quantity=1
        else:
            assert quantity==1;cash+=price-fee;realized+=price-fee-basis;quantity=0;basis=Fraction(0)
    marked=Fraction(0) if point['bar_index']==0 else quantity*Fraction(complete[point['bar_index']-1].observation.close)
    assert Fraction(point['balance']['cash'])==cash and point['balance']['quantity']==quantity
    assert Fraction(point['balance']['cost_basis'])==basis
    assert Fraction(point['valuation']['equity'])==cash+marked
    assert Fraction(point['valuation']['unrealized'])==marked-basis
    assert Fraction(point['valuation']['realized'])==realized
assert cash==Fraction(value['stats']['ending_cash']) and realized==Fraction(value['stats']['realized_pnl'])
result={'kind':'OFFLINE historical bar evaluation of SAVED actual Yahoo snapshot; NOT a new provider request or live execution',
 'reviewed_at':datetime.now(timezone.utc).isoformat(),'source_file':str(source),'source_sha256':sha256(raw).hexdigest(),
 'original_fetch_started_at':data['started_at'],'provider_requests_this_check':0,'external_connection_attempts':len(denied),
 'config':run.config.model_dump(mode='json'),'run_id':run.run_id,'snapshot_hash':run.snapshot_hash,
 'snapshot_metadata':run.snapshot.model_dump(mode='json',exclude={'candles'}),'candle_count':len(records),
 'completed_count':sum(r.observation.complete for r in records),'unfinished_count':sum(not r.observation.complete for r in records),
 'source_update_times_all_unknown':all(r.observation.source_time is None for r in records),
 'inferred_completed_count':sum(r.observation.completion_basis=='successor_observed' for r in records),
 'independent_fill_ledger_and_equity_points_checked':len(value['equity']),'reference_sma_comparisons':comparisons,'batch_incremental_equal':True,'sqlite_reopen_replay_equal':True,
 'identical_retry_equal':True,'temporary_storage_removed':not temporary_folder.exists(),
 'historical_policy_caveat':'Candle-close availability is a model assumption. Original receipts occurred after the session; this is not point-in-time observation replay.',
 'result':run.result.model_dump(mode='json')}
(out/'saved-yahoo-historical-backtest.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'stats':result['result']['stats'],'completed':result['completed_count'],'excluded':result['unfinished_count'],'reference_comparisons':comparisons,'snapshot_hash':run.snapshot_hash,'evidence_bytes':(out/'saved-yahoo-historical-backtest.json').stat().st_size},indent=2))
```
