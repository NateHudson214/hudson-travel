# Assignment 4.2 repository checkpoint review

**Proposed checkpoint only. Nothing has been staged, committed or pushed.**

The exact include list is **119 files: 10 modified tracked files and 109 new
files**. This comprises the 109 existing Part 2 candidate files, this review,
and nine checkpoint verification artifacts. Fifteen untracked older submission
copies are explicitly excluded. The ignored approval manifest is a local staging
aid and is not one of the 119 files.

Current branch: `codex/assignment4-part1-market-data`.
Base HEAD: `73bfa5139081a82d033d72d9780f2181e397732f` (published Part 1 baseline).
No branch was created or switched during this review. Proposed later Part 2
branch: **`codex/assignment4-part2-workstation`**; it does not currently exist.

## Verification of this exact candidate

A temporary source snapshot was constructed from base HEAD plus **only the
explicit 109 pre-review candidate paths**. It includes the existing baseline
files needed by Travel/Skills and Part 1, without copying `submission/`, actual
`.env` settings, application databases, virtual environments or build output.
Its frontend node_modules link reused the previously verified clean npm-ci tree;
its backend checks reused the existing Python environment. No install/upgrade
or browser download was performed. This is a tested working-tree snapshot,
not an already-created commit or a fresh dependency installation.

Checks passed on November 30, 2026 (America/New_York):

| Check | Observed result |
| --- | --- |
| Full backend suite | **801 passed**, two existing test-client deprecation warnings |
| Frontend unit tests | **147 passed** |
| Non-fixing Oxlint and ESLint | Passed via `npm run lint:check` |
| Production build | Passed with locked Vite 8.2.4 |
| Controlled Chromium browser suite | **4 passed**, zero retries/flaky/skipped, no unexpected external application requests or captured page errors/Vue warnings |
| Candidate identity | All 109 original paths match the tested snapshot byte-for-byte before/after checks |
| JSON, local Markdown links and whitespace | Parsed/resolved; no candidate trailing whitespace |
| Targeted credential scan | No token/private-key/credential-URL pattern matches; not a universal secret-detection guarantee |
| Test cleanup | Test stores removed, ports 8878/5299 released; existing unrelated processes left alone |

Toolchain: Python 3.14.7, Node 24.20.0, Playwright 1.65.1, matching existing
Chromium headless shell cache. Dependencies reused; original installed Vite
8.2.2 and all original dependency files remain untouched by this review.

[Check summary](../evidence/assignment4-part2-checkpoint/checks.json),
[snapshot hashes and identity](../evidence/assignment4-part2-checkpoint/snapshot-check.json),
[scope/dependency/credential audit](../evidence/assignment4-part2-checkpoint/scope-audit.json),
and [browser assertions](../evidence/assignment4-part2-checkpoint/browser-results.json).
The review and nine new evidence files were added after the runtime checks;
they are documentation/verification records, not an additional implementation
change. All pre-existing repository files, excluded copies and protected
CSV/environment/database files were preserved.

## Scope and dependency decisions

The candidate contains pure SMA/crossover and exact simulation/accounting logic,
isolated simulation/backtest persistence, bounded historical/indicator APIs,
Vue workstation presentation and charts, controlled demo/browser tools, unit/E2E
tests, the push/PR workflow, milestone guides, requirements matrix, report draft
and curated evidence. The small main.py change registers the bounded market APIs
and lazy backtest path/clock. The old demo adds an optional fixture factory while
retaining its default behavior.

Travel/Skills source, course CSVs, existing Part 1 journal/ingestion/service/socket
protocol and browser cache/client modules remain baseline files with no changes
in this checkpoint. They are inherited from HEAD, not omitted from the complete
repository. No migrations or observation-driven execution are enabled.

The lockfile adds only `@playwright/test`, `playwright`, and `playwright-core`,
all **1.65.1**, development-only. Existing locked package entries are unchanged
except the root declaration adding that development dependency. Runtime
requirements/dependency versions are not upgraded. `backend/constraints-ci.txt`
records the tested Python environment for CI without changing normal backend
requirements. No real browser binary, node_modules or environment is included.

**Required fixture:** `evidence/assignment4-part2-step4/controlled-request.json`
is loaded by the explicit controlled workstation/browser harness. It belongs
in the checkpoint; excluding it would break the repeatable browser suite.

Evidence remains separated: earlier Part 1 actual Yahoo retrieval is inherited
from HEAD; Part 2 Step 7 contains the offline evaluation of that saved snapshot;
controlled browser/accounting fixtures/screenshots are labeled synthetic. No
provider request occurred in this review. Hosted GitHub Actions has not run.

## Exact files to include

The following sections are the complete 119-path delta from the Part 1 baseline.
Do not use directory globs to substitute for this list. Paths also appear in the
ignored approval manifest with exact byte counts and SHA-256 hashes.

<!-- BEGIN CHECKPOINT FILES -->

### Project, workflow and report (4)

- `.github/workflows/checks.yml`
- `.gitignore`
- `README.md`
- `assignment4/part2/report.md`

### Backend implementation, tools and tests (20)

- `backend/app/main.py`
- `backend/app/market/accounting.py`
- `backend/app/market/backtest.py`
- `backend/app/market/backtest_routes.py`
- `backend/app/market/backtest_storage.py`
- `backend/app/market/bounded_request.py`
- `backend/app/market/indicator_routes.py`
- `backend/app/market/indicators.py`
- `backend/app/market/simulation.py`
- `backend/app/market/simulation_storage.py`
- `backend/constraints-ci.txt`
- `backend/scripts/market_browser_test.py`
- `backend/scripts/market_demo.py`
- `backend/scripts/market_workstation_demo.py`
- `backend/scripts/run_market_workstation_demo.py`
- `backend/tests/test_browser_harness.py`
- `backend/tests/test_market_backtest.py`
- `backend/tests/test_market_indicators.py`
- `backend/tests/test_market_simulation.py`
- `backend/tests/test_market_workstation.py`

### Frontend implementation, tests and dependencies (16)

- `frontend/e2e/fixtures.js`
- `frontend/e2e/market-workstation.spec.js`
- `frontend/e2e/server.mjs`
- `frontend/eslint.config.js`
- `frontend/package-lock.json`
- `frontend/package.json`
- `frontend/playwright.config.js`
- `frontend/src/api/equityChart.js`
- `frontend/src/api/marketChart.js`
- `frontend/src/api/marketWorkstation.js`
- `frontend/src/api/marketWorkstation.test.js`
- `frontend/src/api/workstationCharts.test.js`
- `frontend/src/components/BacktestWorkstation.vue`
- `frontend/src/components/EquityChart.vue`
- `frontend/src/components/MarketCharts.vue`
- `frontend/src/components/MarketView.vue`

### Documentation and requirements matrix (8)

- `docs/assignment4-part2-backtesting.md`
- `docs/assignment4-part2-browser-ci.md`
- `docs/assignment4-part2-checkpoint-review.md`
- `docs/assignment4-part2-final-review.md`
- `docs/assignment4-part2-indicators.md`
- `docs/assignment4-part2-plan.md`
- `docs/assignment4-part2-simulation.md`
- `docs/assignment4-part2-workstation.md`

### Evidence — checkpoint (9)

- `evidence/assignment4-part2-checkpoint/backend-tests.txt`
- `evidence/assignment4-part2-checkpoint/browser-results.json`
- `evidence/assignment4-part2-checkpoint/browser-tests.txt`
- `evidence/assignment4-part2-checkpoint/checks.json`
- `evidence/assignment4-part2-checkpoint/frontend-tests.txt`
- `evidence/assignment4-part2-checkpoint/lint.txt`
- `evidence/assignment4-part2-checkpoint/production-build.txt`
- `evidence/assignment4-part2-checkpoint/scope-audit.json`
- `evidence/assignment4-part2-checkpoint/snapshot-check.json`

### Evidence — step2 (7)

- `evidence/assignment4-part2-step2/backend-tests.txt`
- `evidence/assignment4-part2-step2/checks.json`
- `evidence/assignment4-part2-step2/eslint.txt`
- `evidence/assignment4-part2-step2/frontend-tests.txt`
- `evidence/assignment4-part2-step2/oxlint.txt`
- `evidence/assignment4-part2-step2/production-build.txt`
- `evidence/assignment4-part2-step2/reference-example.json`

### Evidence — step3 (9)

- `evidence/assignment4-part2-step3/backend-tests.txt`
- `evidence/assignment4-part2-step3/checks.json`
- `evidence/assignment4-part2-step3/controlled-ledger.json`
- `evidence/assignment4-part2-step3/eslint.txt`
- `evidence/assignment4-part2-step3/focused-tests.txt`
- `evidence/assignment4-part2-step3/frontend-tests.txt`
- `evidence/assignment4-part2-step3/oxlint.txt`
- `evidence/assignment4-part2-step3/preservation.json`
- `evidence/assignment4-part2-step3/production-build.txt`

### Evidence — step4 (11)

- `evidence/assignment4-part2-step4/backend-tests.txt`
- `evidence/assignment4-part2-step4/checks.json`
- `evidence/assignment4-part2-step4/controlled-backtest.json`
- `evidence/assignment4-part2-step4/controlled-request.json`
- `evidence/assignment4-part2-step4/eslint.txt`
- `evidence/assignment4-part2-step4/focused-tests.txt`
- `evidence/assignment4-part2-step4/frontend-tests.txt`
- `evidence/assignment4-part2-step4/oxlint.txt`
- `evidence/assignment4-part2-step4/preservation.json`
- `evidence/assignment4-part2-step4/production-build.txt`
- `evidence/assignment4-part2-step4/readonly-export.json`

### Evidence — step5 (16)

- `evidence/assignment4-part2-step5/backend-tests.txt`
- `evidence/assignment4-part2-step5/browser-verification.json`
- `evidence/assignment4-part2-step5/checks.json`
- `evidence/assignment4-part2-step5/controlled-account-desktop.jpg`
- `evidence/assignment4-part2-step5/controlled-charts-desktop.jpg`
- `evidence/assignment4-part2-step5/controlled-mobile.jpg`
- `evidence/assignment4-part2-step5/controlled-sma-desktop.jpg`
- `evidence/assignment4-part2-step5/demo-cleanup-log.txt`
- `evidence/assignment4-part2-step5/demo-cleanup.json`
- `evidence/assignment4-part2-step5/eslint.txt`
- `evidence/assignment4-part2-step5/focused-backend.txt`
- `evidence/assignment4-part2-step5/focused-frontend.txt`
- `evidence/assignment4-part2-step5/frontend-tests.txt`
- `evidence/assignment4-part2-step5/oxlint.txt`
- `evidence/assignment4-part2-step5/preservation.json`
- `evidence/assignment4-part2-step5/production-build.txt`

### Evidence — step6 (10)

- `evidence/assignment4-part2-step6/backend-tests.txt`
- `evidence/assignment4-part2-step6/browser-results.json`
- `evidence/assignment4-part2-step6/browser-tests.txt`
- `evidence/assignment4-part2-step6/checks.json`
- `evidence/assignment4-part2-step6/cleanup.json`
- `evidence/assignment4-part2-step6/frontend-tests.txt`
- `evidence/assignment4-part2-step6/lint.txt`
- `evidence/assignment4-part2-step6/preservation.json`
- `evidence/assignment4-part2-step6/production-build.txt`
- `evidence/assignment4-part2-step6/references.json`

### Evidence — step7 (9)

- `evidence/assignment4-part2-step7/backend-tests.txt`
- `evidence/assignment4-part2-step7/browser-results.json`
- `evidence/assignment4-part2-step7/browser-tests.txt`
- `evidence/assignment4-part2-step7/checks.json`
- `evidence/assignment4-part2-step7/frontend-tests.txt`
- `evidence/assignment4-part2-step7/lint.txt`
- `evidence/assignment4-part2-step7/preservation.json`
- `evidence/assignment4-part2-step7/production-build.txt`
- `evidence/assignment4-part2-step7/saved-yahoo-historical-backtest.json`

<!-- END CHECKPOINT FILES -->

## Exact untracked submission files to exclude

- `submission/assignment3-part2/demo-script.md`
- `submission/assignment3-part2/links.json`
- `submission/assignment3-part2/publication-verification.json`
- `submission/assignment3-part2/report.md`
- `submission/assignment3-part3/clean-backend-tests.txt`
- `submission/assignment3-part3/clean-browser.json`
- `submission/assignment3-part3/clean-frontend-checks.txt`
- `submission/assignment3-part3/clean-install-frontend.txt`
- `submission/assignment3-part3/clean-install-python.txt`
- `submission/assignment3-part3/clean-mock.jpg`
- `submission/assignment3-part3/clean-runtime.json`
- `submission/assignment3-part3/clean-verification.json`
- `submission/assignment3-part3/publication-verification.json`
- `submission/assignment3-part3/report.md`
- `submission/assignment4-part1/report.md`

Also exclude all ignored `.env` settings, `backend/instance/` databases and SQLite
sidecars, `.venv/`, node_modules, build/cache directories, browser downloads,
`frontend/test-results/`, `frontend/playwright-report/`, local editor files,
raw Desktop recordings, and everything under ignored `work/`. Preserve all of
those in place. Existing tracked `.env.example`, course CSVs, AGENTS/AI-USE and
earlier reports/evidence remain inherited and unchanged, not new staged changes.

## Report and submission status

`assignment4/part2/report.md` belongs in this source checkpoint as a clearly
marked draft. It truthfully leaves the Part 2 SHA, published supporting links,
actual hosted CI evidence and accessible Part 2 video pending. Do not insert the
Part 1 base SHA as the submitted Part 2 version, invent a future SHA/video URL,
or describe local tests as a green hosted workflow.

After a separately authorized commit/push, an upload copy can be prepared at
`submission/assignment4-part2/report.md`, outside this checkpoint, identifying
the actual tested Part 2 commit and accessible supporting links pinned to it.
That avoids trying to encode a source report's own future commit ID. Verify
hosted Actions and instructor repository/video access before calling the upload
copy ready. The Part 2 rubric requires one accessible 30–60-second video; none
has been supplied/verified for Part 2. Upload only finalized report.md to Canvas.

These submission gaps do not prevent reviewing/staging the accurately labeled
source checkpoint. The execution scope remains historical/controlled; continuous
feed-driven paper trading is not implemented or claimed. Keep the retrospective
availability and other practical limits in the report and requirements matrix.

## Local manifest and next authorization boundary

The local machine-readable manifest is:

`work/assignment4-part2-checkpoint/approved-files.json`

It contains the exact `include`/`exclude` arrays, base HEAD, file sizes/SHA-256
hashes and Git index-listing hash. It is ignored and is not included in the
checkpoint. A later staging operation must reread it, match this review's list,
recheck every hash and base HEAD, preserve the excluded files, and verify the
resulting staged path set. Any subsequent edit requires a refreshed review and
manifest; do not silently stage a drifted version.

No staging is authorized by this review request. Do not run `git add .` or
`git add -A`. With a later explicit instruction, create
`codex/assignment4-part2-workstation` from the unchanged Part 1 HEAD and stage
**only these 119 files**, then show the staged summary. That later instruction
would still not authorize committing, pushing, merging, provider calls,
publication or submission. A possible later commit message is
`Add Assignment 4.2 indicators simulated accounting and backtesting`.
