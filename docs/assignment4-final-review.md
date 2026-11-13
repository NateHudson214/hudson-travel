# Assignment 4.1 Step 7 verification and requirements review

Reviewed November 12, 2026 (America/New_York). The existing implementation passes
the automated and controlled-browser checks below, and the one authorized Yahoo
fetch succeeded. This review maps the Assignment 4.1 requirements supplied in
the chat. The instructor subsequently supplied the submission rubric: upload only
report.md, include repository URL/submitted commit, and link one accessible
30–60-second video. See [the updated video/checklist](assignment4-demo-submission.md).
The original technical handout and any additional feature-specific grading
expectations have not been independently verified.

The reviewed files are the current **uncommitted working tree** on
`codex/assignment3-part3-refinements`. Base HEAD is
`7b928ff5986c6f6a7c1d54c5f6c172d320863e5f`; that Assignment 3 commit does not contain
these Assignment 4 changes. No commit, publication or submission occurred.

## One actual Yahoo fetch

[Live evidence](../evidence/assignment4-step7/live-attempt.json) records exactly
one HTTP request with retries and redirects disabled. At **9:36 PM New York time
on November 12**, the request returned HTTP 200 and the adapter persisted **391
observations** in temporary SQLite storage. The check completed in 0.427 seconds
within its 20-second overall deadline. Reopening that database reproduced the
same journal, including identity, timestamps, revisions and completion metadata.
The temporary database was removed afterward; existing application databases
were not opened by this check.

The evidence uses UTC (`2026-11-13T02:36:00.989062+00:00` start), which is still
November 12 in the user's time zone. Source candle labels span November 12
14:30–21:00 UTC. The response includes a final 21:00 UTC point with zero volume;
the adapter retains it as provisional rather than claiming a provider-confirmed
final candle. `source_time` remains null because the response does not establish
per-candle update time. Earlier candles have explicitly inferred completion.

This was after the regular session. It establishes successful current-source
retrieval and storage/reopen behavior, **not** observation of two changing
market-hours snapshots, guaranteed low latency, continuous uptime, or accurate
trade execution. No further live fetch was attempted. The saved evidence is real
Yahoo data; the browser demonstration below is separately labeled synthetic.
The real response was not displayed in the browser during this step: live
ingestion and controlled browser streaming were verified separately.

The checker is `backend/scripts/market_live_check.py`. Its evidence file is opened
exclusively before dispatch; rerunning against the same file is refused. Standard
tests use controlled transports and do not dispatch live traffic. Do not create a
new evidence path to repeat a live attempt without explicit new authorization.

## Repeatable unavailable-feed demonstration

From the repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 backend/.venv/bin/python -m backend.scripts.run_market_demo
```

Open **http://127.0.0.1:5188/#market**. The sticky banner reads
**CONTROLLED COURSEWORK DEMO — SYNTHETIC PRICES. NOT LIVE YAHOO DATA.**
The demo uses its own temporary SQLite file and `httpx.MockTransport`, through
the actual Yahoo parser, store, feed owner, WebSocket route and normal Vue view.
Neither Yahoo nor any model provider is contacted. Demo controls/routes exist
only in the explicit demo app, never in normal application startup.

1. Initially observe 29 synthetic candles, a connected socket and Available
   provider status. Source-update time/age remain Unknown.
2. Select **Apply late candle and revisions**. On the next two-second controlled
   poll, observe 30 candles. The historical volume correction is 2500; the latest
   provisional candle becomes close 104.2, volume 3000, revision 2. Repeated
   responses become duplicate journal observations, not added chart volume.
3. Select **Simulate feed unavailable**. Within the next controlled poll, provider
   status becomes Unavailable with Request timed out; connection stays connected.
   Existing chart points remain, and receipt/candle ages continue to grow.
4. Select **Restart service and replay**, then reload the browser. The old owner
   stops, the new service reopens the same temporary database, and the paired
   browser state/cursor resumes. Corrected candle heads remain visible during
   the outage. The demo status endpoint reports `replay_equal_after_reopen=true`.
5. Select **Restore controlled feed**. Provider status returns to Available;
   previous volume corrections remain replacements, not accumulated sums.
6. Select **Disconnect market feed**. The demo status endpoint
   `/api/market-demo/status` reports zero subscribers and no running owner.
7. Close the browser tab and press **Ctrl+C** in the terminal. Only the two demo
   processes stop; their temporary database/cache directories are removed.

If ports are occupied, choose other free ports with `--backend-port` and
`--frontend-port`; do not stop unrelated processes. If an older demo cache belongs
to a replaced temporary database, use **Rebuild saved market data** once. The demo
implements market routes only; Travel/Skills API behavior is verified by their
existing tests, not by this restricted mock server.

[Browser evidence](../evidence/assignment4-step7/browser-verification.json) records
outage, restart, recovery and cleanup. At restart the journal contained 378
entries/30 candle heads and reopening matched. At cleanup it contained 408
entries: 33 accepted revisions and 375 duplicates, with 30 current heads. No
browser errors were captured. These counts belong to this controlled run and
will vary with how long another user leaves the demo connected.

![Controlled outage with retained charts](../evidence/assignment4-step7/controlled-outage.jpg)

## Requirement to evidence matrix

| Supplied Assignment 4.1 requirement | Implementation and evidence | Result and limits |
| --- | --- | --- |
| Yahoo Finance live market data | `backend/app/market/yahoo.py`; [single actual request](../evidence/assignment4-step7/live-attempt.json); adapter tests | HTTP 200/391 observations observed once. Market-hours change sequence and continuous availability remain unverified. |
| Backend-to-frontend WebSockets | `service.py`, `routes.py`, `frontend/src/api/market.js`, Vite WS proxy; `test_market_stream.py`; browser demo | Shared serial owner, connection/disconnect, replay/live handoff and recovery pass. One process/worker only. |
| Updating candlestick chart | `MarketCharts.vue`, `marketChart.js`, `marketChart.test.js`; Steps 6/7 screenshots and browser records | Controlled replay, latest/historical revision, late insertion, pan/zoom and resize verified. Chart arithmetic uses browser numeric precision. |
| Synchronized volume chart | Histogram pane on same time axis; chart tests and controlled volume corrections | Timestamp alignment and volume replacement verified; no summing overlapping snapshots. |
| Visible source, age and feed status | Market status cards, unknown source-update metadata, cached/replay labels; `market.test.js`; browser records | Socket and provider states remain separate. Candle age and receipt age have different meanings. Recent receipt is not proof of fresh market activity. |
| SQLite persistence and replay | Isolated market store, journal/head tables; `test_market.py`, stream restart tests and Step 7 verification tests | Reopen, new service, browser reload, resumed cursors and separate Python-process replay pass. No application database used for verification. |
| Observation identity and timestamps | Stable candle tuple, local receipt IDs, UTC candle/receipt times; contract/storage tests; real evidence | Preserved. Per-candle provider update time remains explicitly null when unavailable; no quote-level timestamp substitution. |
| Revisions and completion | Local revision counters, completion basis/evidence, monotonic completion; storage/chart tests | Preserved and displayed. Completion can be inferred and completed candles may still be corrected. No upstream revision/finality guarantee claimed. |
| Duplicate observations | Idempotent same-ID retries; duplicate audit outcomes; storage/adapter/client tests; controlled journal 375 duplicates | No duplicate chart heads or accumulated volume. Exactly-once client processing across crashes is not claimed. |
| Revised and out-of-order observations | Source-time stale checks when known; ingestion-order fallback when unknown; atomic batches; late-candle tests | Controlled handling passes. Without provider as-of/revision metadata, cached older changed snapshots cannot be reliably identified as stale. |
| Unavailable-feed demonstration | Explicit controlled runner, timeout transport, browser outage/recovery/restart; verification tests | Repeatable and clearly labeled; retains history and separates availability/connection. It is not represented as an actual Yahoo outage. |
| Tests and documentation | [checks](../evidence/assignment4-step7/checks.json), test logs, Steps 2–6 design guides, this review, README, AGENTS and AI-USE | 622 backend/120 frontend tests, both non-fixing linters and production build pass. Submission format is now supplied; the technical handout, final commit, video and instructor access still require review. |

## Tests and preservation

[Full backend suite](../evidence/assignment4-step7/backend-tests.txt): **622 passed**.
[Full frontend suite](../evidence/assignment4-step7/frontend-tests.txt): **120 passed**.
[Oxlint](../evidence/assignment4-step7/oxlint.txt),
[ESLint](../evidence/assignment4-step7/eslint.txt),
[production build](../evidence/assignment4-step7/production-build.txt) and
[diff check](../evidence/assignment4-step7/diff-check.txt) exited zero. The two
existing FastAPI/Starlette deprecation warnings remain; no dependency upgrade
was performed in Step 7. Existing frontend installation version differences
documented in earlier steps were not changed.

Five new backend verification tests check the one-attempt guard, controlled
success, overall deadline, repeatable adapter-to-WebSocket outage/revision/restart
flow, and replay in a separate Python process. Existing storage/client/chart tests
cover full metadata preservation and replay semantics. The standard test suites
make no live Yahoo calls.

[Preservation evidence](../evidence/assignment4-step7/preservation.json) compares
all pre-existing environment/CSV/database/dependency and application-source files
selected before this step. No changes were detected; no project market database
was created. Step 7 adds verification tools/tests and documentation, plus ignores
local `work/` scratch files. The normal product feed, chart and persistence code
is unchanged. Demo servers/tabs were cleaned up. No commit, push, publication,
recording or assignment submission is claimed.

## Remaining review and practical limits

Recording update: the supplied local MOV measures 58.97 seconds, within the
required range. The user confirms instructor video access; hosted URL and final
playback/content review remain unverified. See
[video metadata](../evidence/assignment4-step7/video-metadata.json). The current
source report remains a draft; an upload copy must identify the eventual actual
Assignment 4 commit rather than the earlier Assignment 3 base.

- The supplied submission rubric is now incorporated: only report.md on Canvas,
  repository URL plus submitted commit, and one accessible 30–60-second video.
  The full technical handout, final video review, commit and repository access checks remain pending.
- If the instructor requires visible real-market changes over time, obtain a
  separately authorized bounded market-hours check. One after-hours snapshot and
  synthetic update tests do not establish that observation.
- Missing provider update/finality metadata and arrival-order ambiguity are
  disclosed limits, not fabricated fields or universally solved reconciliation.
- Single-worker operation, browser-cache reset after database replacement,
  unpruned journals, the 10,000-head browser limit, and numeric chart precision
  remain as documented in Steps 4–6.
- Broad accessibility/cross-browser testing, a fresh dependency installation,
  exact committed-checkout verification, independent hosted-video playback, repository
  access and final submission are not established here. Only undertake additional items required
  by the instructor and authorized by the student.

Recommended next action: the student runs the controlled demo and compares this
matrix with the official rubric, then prepares their own recording/submission
materials. Do not make another live request or publish the working tree merely
because this verification step passed.
