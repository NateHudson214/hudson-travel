# Assignment 4, Part 2 — Indicators, Simulated Trading and Backtesting

Nate Hudson · reviewed November 30, 2026

**Draft — publication, hosted CI and video evidence remain pending.**

## Repository and submitted version

Repository: [NateHudson214/hudson-travel](https://github.com/NateHudson214/hudson-travel).

**Submitted Part 2 commit: pending.** This report describes the uncommitted
working tree, not a published Part 2 version. Current base commit
`73bfa5139081a82d033d72d9780f2181e397732f` identifies Part 1 and must not be
presented as the submitted Part 2 commit. Repository/instructor access has not
been rechecked in this review. Before submission, replace relative supporting
links below with accessible GitHub links pinned to the actual Part 2 commit.

## Completed work and design

The separate Vue Market workstation displays two simple moving averages
(defaults **5 and 20 completed closes**) and crossover annotations alongside the
existing candlestick/volume charts. Exact indicator tables show warm-up,
revisions and completion provenance. Source, connection, provider availability,
candle/receipt ages and unknown source-update time remain available.

The strategy buys one whole share when fast crosses above slow while flat, and
sells when fast crosses below slow while long. It starts with **$10,000 USD**,
permits no shorts or borrowing, and defaults to zero fees/slippage; optional
per-fill fees and basis-point slippage are frozen with each run. The first
nonzero SMA direction establishes context; equality retains the previous
nonzero direction without emitting another crossover.

Historical runs preserve immutable dataset/configuration snapshots, original
identities/timestamps/revisions, and a content hash in isolated SQLite storage.
The UI shows orders, fills, completed trades, cash, position/basis, realized and
unrealized P/L, equity, return and close-sampled drawdown. Exact monetary strings
remain authoritative; chart rendering uses browser numeric precision. Fees enter
buy basis and reduce sale proceeds. Final positions are not forcibly liquidated;
orders without a later eligible bar remain pending.

At a modeled candle close, only the completed prefix informs the signal. A
pending order executes at the **next selected completed candle’s opening**, before
that bar’s close is processed. Unfinished candles stay in the snapshot but are
excluded from SMA decisions, fills and equity steps. Gaps are reported rather
than filled. Accepted revisions/late candles rebuild current indicators; duplicate
delivery does not add points or orders, and saved historical results never change.

Historical backtesting assumes the frozen candle values were available at their
modeled closes. This differs from **observation replay**, which follows persisted
receipt/journal sequence and preserves what arrived when. Actual receipt/update
metadata are retained, not replaced with modeled execution times. Continuous
observation-driven paper trading remains disabled; the separate controlled
simulation primitives and their receipt-time accounting journal are tested but
are not a live feed execution owner.

See the [full requirement/evidence matrix](../../docs/assignment4-part2-final-review.md),
[indicators](../../docs/assignment4-part2-indicators.md),
[accounting and persistence](../../docs/assignment4-part2-simulation.md),
[backtest timing/API](../../docs/assignment4-part2-backtesting.md), and
[workstation presentation](../../docs/assignment4-part2-workstation.md).

## Verification and evidence provenance

**Controlled verification:** independent `statistics.mean` references over
Decimal/Fraction windows and hand-calculated crosses verify the indicator
engine. Tests compare batch/incremental prefixes and restart, including equality,
unfinished candles, duplicates, revisions and late insertion. Known ledgers
verify exact accounting, fees/slippage, idempotency and rollback. A buy at 100
and sell at 110 with $1 per fill ends at **10008**, realized P/L **8**. The browser
loss example buys at execution 101 and sells at 89.1 with $1 fees, ending at
**9986.1**, realized P/L **−13.9**. These are synthetic examples, not Yahoo trades.

Fresh local integrated checks passed **801 backend tests, 147 frontend tests,
four durable Chromium browser scenarios, non-fixing lint and production build**.
Browser tests use labeled synthetic prices, temporary stores and network guards;
they check chart/SMA rendering, outage status, ledgers, reload/replay, conflicting
requests, resize, cleanup and Travel/Skills navigation. Two existing test-client
deprecation warnings remain. [Step 7 checks](../../evidence/assignment4-part2-step7/checks.json),
[browser results](../../evidence/assignment4-part2-step7/browser-results.json),
[reference example](../../evidence/assignment4-part2-step2/reference-example.json).

**Actual Yahoo retrieval, earlier Part 1:** the saved November 12 attempt returned
HTTP 200 and 391 observations once, after hours. No new provider request was made.
Per-candle source-update times are unknown and completion is inferred. This
establishes that retrieval, not continuous freshness or live trading.
[Original committed evidence](https://github.com/NateHudson214/hudson-travel/blob/73bfa5139081a82d033d72d9780f2181e397732f/evidence/assignment4-step7/live-attempt.json).

**Offline historical evaluation of that saved actual Yahoo snapshot:** the 5/20,
one-share, zero-cost model used 390 completed one-minute AAPL bars and excluded
one unfinished bar. It produced **24 fills / 12 completed trades**, ending flat
with exact cash/equity **9997.88385009765625 USD**, realized P/L
**−2.11614990234375 USD** (about −$2.12), return **−0.0211614990234375%**, and
close-sampled maximum drawdown about **0.02271%**. No orders remained pending.
All 780 SMA/warm-up comparisons agreed with an independent exact mean reference;
batch/incremental results and temporary SQLite reopen/replay matched. These
results were computed offline, not displayed as real-market browser evidence.
[Full frozen-run results, trades/equity and source hash](../../evidence/assignment4-part2-step7/saved-yahoo-historical-backtest.json).

**GitHub Actions:** the [workflow](../../.github/workflows/checks.yml) is configured
for pushes and pull requests and statically checked, but **no hosted run is
verified**. Local success does not establish Linux installation, event delivery
or artifact upload. A later authorized push must supply the actual passing run
URL and tested commit. [CI setup and limits](../../docs/assignment4-part2-browser-ci.md).

## Limitations and remaining submission work

One session and controlled examples validate calculations/model behavior, not
profitability, robustness or executable prices. Corrected historical values may
not have been available at the modeled decision times; genuine point-in-time
revision availability is not established. There is no exchange calendar,
liquidity/partial-fill model, dividends, corporate-action adjustment, taxes or
interest; default zero costs are optimistic. Drawdown excludes intrabar moves.
Broader browser/accessibility coverage and a fresh Linux environment remain
unverified. Live feed-driven simulation is outside the implemented execution
path and would require the documented durable ingestion-batch prerequisite.

Before uploading: review/checkpoint and publish the intended Part 2 version with
separate authorization; verify hosted Actions and instructor repository access;
insert the submitted commit and commit-pinned supporting links; and supply the
Part 2 video below. Existing databases and earlier reports were preserved; no
commit, push, publication or submission occurred during this review.

## Short video

**Pending:** include one accessible **30–60-second Part 2 video link** demonstrating
SMAs/crossovers, the simulated account/trade history and historical backtest
performance. No Part 2 video URL has been supplied or verified.

Upload **only this finalized `report.md`** to Canvas. Source code stays in the
linked GitHub repository; do not upload source files or ZIP archives.
