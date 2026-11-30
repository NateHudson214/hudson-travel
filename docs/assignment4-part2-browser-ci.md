# Assignment 4.2 Step 6 — durable browser tests and push/PR checks

Verified locally November 30, 2026 (America/New_York), against the uncommitted
Part 2 working tree. **GitHub Actions has not run for these changes.** No Part 2
commit, push, provider request, or observation-driven execution was performed.
This milestone does not establish investment performance or complete submission.

## Scope and isolation

[Playwright configuration](../frontend/playwright.config.js) runs four durable
[workstation scenarios](../frontend/e2e/market-workstation.spec.js) in one worker,
with fresh browser contexts, no automatic retries, and condition-based waits.
The first scenario checks the initial unrevised controlled feed; later scenarios
use independent run IDs and do not require an unrevised feed. Keep the suite
serial; it shares one temporary test service. Tests may also be run individually.

The [test launcher](../frontend/e2e/server.mjs) starts only its own backend and
Vite processes on **8878 / 5299**, refuses occupied ports and never reuses an
existing server. Both processes receive graceful shutdown signals; the Python
launcher removes its temporary directory after Uvicorn finishes. Browser context
teardown also checks zero subscriptions and no active poll owner. Normal startup
and the normal FastAPI entry point are unchanged.

The [explicit browser backend](../backend/scripts/market_browser_test.py) uses
the actual application routes, but replaces its lifespan with the existing
controlled market harness. All four SQLite stores (market, backtests, travel and
skills) reside in a new temporary directory. Travel is initialized from the
read-only course CSVs. The existing Yahoo parser/market owner receives only
`httpx.MockTransport` responses. Provider key lookups return None and skills live
mode is disabled. No account execution is connected to incoming observations.
The normal application never imports or enables these test controls.

[Browser fixtures](../frontend/e2e/fixtures.js) deny external HTTP/WebSocket
connections, block service workers, and assert no page errors or Vue warnings.
The backend test process additionally blocks non-loopback socket connects and
external DNS lookups, records denied attempts, and fails if any occur. This is an
application test guard, not an operating-system firewall. Package/browser setup
requires downloads from npm, Playwright and GitHub; application tests do not
request Yahoo, model, broker or Geoapify data.

The sticky banner says **CONTROLLED COURSEWORK DEMO — SYNTHETIC PRICES. NOT LIVE
YAHOO DATA.** Source cards retain the application’s Yahoo label because the real
adapter/protocol is exercised; the banner identifies the substituted provider.
Saved synthetic runs have their own explicit controlled-provenance label.

## Test coverage

| Scenario | Assertions |
| --- | --- |
| Feed, indicators and replay | 5/20 SMAs; exact crossover/warm-up table; rendered candle/volume and both SMA colors; provisional and inferred completion; source/symbol/ages and unknown source-update metadata; duplicates keep 29 heads; late insertion produces 30 heads; latest revision replaces close/volume; frozen account/hash unchanged; provider timeout retains charts with socket connected and growing receipt age; reload, reopened journal, reconnect, cache rebuild and owner cleanup. |
| Known accounting and history | $10,000 starts; buy 100/sell 110 with $1 each fee ends cash/equity 10008, realized 8, flat, one pending final order; exact fills/trade and 9899/9900 equity values; saved snapshot replay and reload. Separate loss example uses 100 bps slippage: buy execution 101 + fee 1, sell execution 89.1 − fee 1, cash/equity 9986.1 and realized −13.9. Slow-100 run has no trades, cash 10000 and N/A win rate; unchanged retry preserves the saved account. |
| Failure integrity | Conflicting run ID clears the previous account and equity chart. A deliberately mismatched page hash is rejected before any mixed snapshot is displayed; reopening the valid snapshot recovers. This page corruption is test-only. |
| Responsive and existing views | Actual canvas pixels present; chart dimensions follow container at 390 and 1280 px, no page overflow; exact tables available. Actual Travel API/CSV search handles lowercase/spaces, unmatched and blank input. Skills support/Leave/Simpler controls remain visible and cached choices survive navigation. Leaving Market removes chart containers and the subscription/owner; returning restores the same durable run. |

[Seven harness unit tests](../backend/tests/test_browser_harness.py) verify
external DNS/connect rejection without dispatch, loopback/Unix allowance using
stubs, actual routes with temporary stores, and removal of temporary directories
on normal return or startup error. Financial/no-lookahead and reference checks
remain in the existing backend suites; the browser does not recompute accounting.

## Dependency and browser review

Before installation, the development dependency and separate Chromium download
were explained in the chat. Added **`@playwright/test` 1.65.1**, exactly pinned,
with `playwright` and `playwright-core` 1.65.1. No existing lockfile package entry
changed except the root’s new dev-dependency declaration. Runtime dependencies
and `backend/requirements.txt` are unchanged.

Primary documentation checked November 30:

- [Playwright installation](https://playwright.dev/docs/intro) and
  [browser installation](https://playwright.dev/docs/browsers): runner packages
  and matching browser binaries are separate; `--only-shell chromium` selects
  the headless shell. The download also includes Playwright’s FFmpeg helper;
  video recording is disabled in this suite. No installed Chrome was replaced.
- [Web server configuration](https://playwright.dev/docs/test-webserver): fixed
  readiness URLs, `reuseExistingServer: false`, and bounded graceful shutdown.
- [Network control](https://playwright.dev/docs/network) and
  [WebSocket routing](https://playwright.dev/docs/api/class-browsercontext#browser-context-route-web-socket):
  explicitly forward loopback test traffic and reject external connections.
- [Playwright CI](https://playwright.dev/docs/ci): one worker and the matching
  Linux browser/system-library install. Ubuntu setup uses
  `playwright install --with-deps --only-shell chromium`.
- [GitHub workflow events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
  and [secure use](https://docs.github.com/en/actions/reference/security/secure-use):
  ordinary push/PR triggers, least privilege, full action commit pins.
- Official [setup-python](https://github.com/actions/setup-python/blob/ece7cb06caefa5fff74198d8649806c4678c61a1/README.md)
  and [setup-node](https://github.com/actions/setup-node/blob/249970729cb0ef3589644e2896645e5dc5ba9c38/README.md)
  instructions. Official version manifests list Python 3.14.7 for Ubuntu 24.04
  x64 and Node 24.20.0 for Linux x64; this confirms availability, not an actual CI run.

[Reference/version evidence](../evidence/assignment4-part2-step6/references.json)
records official action tag resolutions and selected installer metadata. Actions
are pinned to those full SHAs, not floating major tags.

## Repeatable setup and checks

Use Node **24.20.0**, Python **3.14.7**, and an existing backend virtual environment.
From the repository root, a fresh verification environment can install:

```sh
backend/.venv/bin/python -m pip install -r backend/requirements.txt -c backend/constraints-ci.txt
cd frontend
npm ci --ignore-scripts --no-audit --no-fund
PLAYWRIGHT_BROWSERS_PATH=../.browser-cache npx --no-install playwright install --only-shell chromium
PLAYWRIGHT_BROWSERS_PATH=../.browser-cache npm run test:browser
```

The Python constraints capture the entire tested environment’s exact versions;
normal runtime requirements remain unpinned. Constraints are not an integrity-
hashed lock, and do not establish a fresh Linux installation. Existing Python
packages were not reinstalled locally. The clean frontend candidate did use
`npm ci --ignore-scripts --no-audit --no-fund`; its locked Vite was **8.2.4**.
The original installation’s Vite **8.2.2** was preserved; only the three new test
packages were copied into its ignored node_modules. Original-install browser
checks passed before the final cleanup/loss enhancements; final suite results
below use the clean, locked installation. This was a working-tree copy, not a
committed clean checkout.

Current local verification downloaded Chromium headless shell **159.0.8154.6**,
Playwright build **1255**, plus FFmpeg helper **1013**, into
`/tmp/assignment42-step6/browsers`. To rerun with that existing temporary cache:

```sh
cd /Users/natehudson/Documents/ChatGPT/hudson-travel/frontend
PLAYWRIGHT_BROWSERS_PATH=/tmp/assignment42-step6/browsers npm run test:browser
```

Other checks from the repository root / frontend directory respectively:

```sh
PYTHONDONTWRITEBYTECODE=1 backend/.venv/bin/python -m pytest backend/tests -q -p no:cacheprovider
```

```sh
npm test
npm run lint:check
npm run build
```

`MARKET_TEST_PYTHON` can choose another Python executable; CI sets it to `python`.
`MARKET_TEST_BACKEND_PORT` / `MARKET_TEST_FRONTEND_PORT` can choose distinct free
ports. These are test-only overrides, require no secrets, and are not normal
application settings. The launcher is tested on macOS; CI targets Linux, not
Windows. macOS browser setup needs no Linux system-library installation.

Browser output is ignored: `frontend/test-results/` (JSON, screenshots and failure
traces) and `frontend/playwright-report/` (HTML). Downloaded `/.browser-cache/`
is ignored. Open the local HTML report with `npx --no-install playwright show-report`.
Failure artifacts in CI include only these synthetic test outputs, retained for
seven days; source databases and environment files are not uploaded.

## Local results and hosted verification gap

[Local checks](../evidence/assignment4-part2-step6/checks.json),
[browser assertions](../evidence/assignment4-part2-step6/browser-results.json),
[cleanup](../evidence/assignment4-part2-step6/cleanup.json), and
[preservation](../evidence/assignment4-part2-step6/preservation.json) distinguish
executed results from intended CI behavior. Backend: **801 passed** (including
seven new harness tests); frontend: **147 passed**; non-fixing Oxlint/ESLint and
production build passed. Chromium: **4 passed**, zero retries/flaky/skipped,
with no attempted external application connections. The two existing
FastAPI/Starlette deprecation warnings remain.

Development runs exposed test-harness state sharing, overly broad table
selectors, expected-message mismatch, incorrect placement of the synthetic
loss execution bar, and signal cleanup. These were corrected in test code and
the final suite passed; no product behavior was changed to make assertions pass.
Earlier test-owned temporary store folders were removed. An unrelated/pre-existing
Vite scratch directory was left unchanged. Final test ports were released and
no new test store/Vite directories remained.

[Workflow](../.github/workflows/checks.yml) runs on every `push` and
`pull_request` without branch/path filters. It uses Ubuntu 24.04, the versions
above, read-only contents permission, no secrets and no stored checkout
credentials. It installs constrained backend and locked frontend dependencies,
runs pytest/unit tests/non-fixing lint/build, installs Chromium plus Linux system
libraries, runs controlled E2E, and uploads bounded failure evidence. A static YAML
review passed; **no hosted Actions run, Linux dependency/browser installation,
push/PR delivery, artifact upload, published Part 2 SHA or successful run URL is
claimed**. Verify those only after a separately authorized commit/push. CI
infrastructure/OS behavior and broader browser/accessibility coverage remain gaps.

Next milestone: Step 7 integrated Part 2 requirements/evidence matrix and report
preparation. Preserve actual Yahoo Part 4.1 evidence as earlier source retrieval;
all Step 6 browser/account data are controlled. Publication and the Part 2 video
are separate submission gates, not established by these tests.
