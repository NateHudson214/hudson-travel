# Assignment 4 repository checkpoint review

**Proposed checkpoint only. Nothing has been staged, committed or pushed.**

The exact include list contains **62 files**: the 53 reviewed Assignment 4
changes, eight saved verification artifacts and this review. Fourteen older
Assignment 3 submission files are explicitly excluded and remain untouched.

## Outcome and verification

The selected implementation adds Yahoo ingestion, isolated SQLite journal/replay,
a single-owner WebSocket lifecycle, the Vue Market view, synchronized charts,
controlled demonstration tools, tests and supporting documentation. Existing
Travel/Skills components and CSV inputs have no source changes in this checkpoint.
The shared application entry point and navigation changes are limited to market
registration/lifecycle and the separate view. Ordinary startup remains lazy for
market storage and polling.

A temporary source snapshot was built from base HEAD
`7b928ff5986c6f6a7c1d54c5f6c172d320863e5f` plus the explicit 53 candidate files.
It excluded the untracked submission tree and local `.env`. **622 backend tests,
120 frontend tests, non-fixing Oxlint/ESLint and the production build passed.**
Source hashes did not change during checks, and the Git index listing remained
unchanged. This reused the existing Python/Node installations; it is not a fresh
dependency install or a verification of an already-created commit.

See [check results](../evidence/assignment4-checkpoint/checks.json),
[source snapshot verification](../evidence/assignment4-checkpoint/snapshot-check.json)
and [scope/dependency audit](../evidence/assignment4-checkpoint/scope-audit.json).
The only new lock entries are Lightweight Charts 5.3.0 and fancy-canvas 2.1.0;
no existing locked package was upgraded or removed. A targeted credential-token
scan of candidate text files found no matches. No provider request was made by
this checkpoint review. Earlier live evidence is retained as historical evidence.

## Exact files to include

### Project instructions documentation and report

- `.gitignore`
- `AGENTS.md`
- `AI-USE.md`
- `README.md`
- `assignment4/part1/report.md`
- `docs/assignment4-checkpoint-review.md`
- `docs/assignment4-demo-submission.md`
- `docs/assignment4-final-review.md`
- `docs/assignment4-market-charts.md`
- `docs/assignment4-market-storage.md`
- `docs/assignment4-market-stream.md`
- `docs/assignment4-market-view.md`
- `docs/assignment4-yahoo-ingestion.md`
- `docs/verification.md`

### Backend implementation and tests

- `backend/app/main.py`
- `backend/app/market/__init__.py`
- `backend/app/market/contracts.py`
- `backend/app/market/routes.py`
- `backend/app/market/service.py`
- `backend/app/market/storage.py`
- `backend/app/market/yahoo.py`
- `backend/scripts/__init__.py`
- `backend/scripts/market_demo.py`
- `backend/scripts/market_live_check.py`
- `backend/scripts/run_market_demo.py`
- `backend/tests/test_market.py`
- `backend/tests/test_market_stream.py`
- `backend/tests/test_market_verification.py`
- `backend/tests/test_market_yahoo.py`

### Evidence files

- `evidence/assignment4-checkpoint/backend-tests.txt`
- `evidence/assignment4-checkpoint/checks.json`
- `evidence/assignment4-checkpoint/eslint.txt`
- `evidence/assignment4-checkpoint/frontend-tests.txt`
- `evidence/assignment4-checkpoint/oxlint.txt`
- `evidence/assignment4-checkpoint/production-build.txt`
- `evidence/assignment4-checkpoint/scope-audit.json`
- `evidence/assignment4-checkpoint/snapshot-check.json`
- `evidence/assignment4-step5/controlled-market-ui.jpg`
- `evidence/assignment4-step6/controlled-market-charts.jpg`
- `evidence/assignment4-step7/backend-tests.txt`
- `evidence/assignment4-step7/browser-verification.json`
- `evidence/assignment4-step7/checks.json`
- `evidence/assignment4-step7/controlled-outage.jpg`
- `evidence/assignment4-step7/diff-check.txt`
- `evidence/assignment4-step7/eslint.txt`
- `evidence/assignment4-step7/frontend-tests.txt`
- `evidence/assignment4-step7/live-attempt.json`
- `evidence/assignment4-step7/oxlint.txt`
- `evidence/assignment4-step7/preservation.json`
- `evidence/assignment4-step7/production-build.txt`
- `evidence/assignment4-step7/video-metadata.json`

### Frontend implementation and dependency declarations

- `frontend/package-lock.json`
- `frontend/package.json`
- `frontend/scripts/market-demo.mjs`
- `frontend/src/App.vue`
- `frontend/src/api/market.js`
- `frontend/src/api/market.test.js`
- `frontend/src/api/marketChart.js`
- `frontend/src/api/marketChart.test.js`
- `frontend/src/components/MarketCharts.vue`
- `frontend/src/components/MarketView.vue`
- `frontend/vite.config.js`

## Exact older submission files to exclude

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

Also exclude `.env`, `backend/instance/`, `node_modules/`, `.venv/`,
`dist/`, caches, ignored `work/` files, and the raw Desktop MOV recording.
The included video-metadata JSON records duration/hash and user-reported
access; it is not the video itself. Keep the supplied video in its intended
hosting location. Keep existing Assignment 3 evidence/reports already in HEAD
as baseline history; do not re-add the untracked submission copies above.

## Report status and later upload copy

`assignment4/part1/report.md` belongs in this source checkpoint as an explicitly
marked draft. Its pending submitted SHA cannot truthfully be filled with the
older Assignment 3 HEAD or an invented future commit. After an authorized
commit exists, prepare a separate `submission/assignment4-part1/report.md`
upload copy with the actual full SHA and absolute supporting URLs pinned to
that commit. Keep that upload copy outside this checkpoint so it does not
attempt to identify its own commit hash.

The supplied local recording measures 58.97 seconds, and the user confirms
instructor video access. Full content/hosted playback and repository access
have not been independently checked. The source draft still marks the video
URL as pending: the supplied rubric calls for an accessible video link, while
the user subsequently said a link was unnecessary. Resolve that submission
difference before uploading; it does not prevent reviewing the source checkpoint.

Do not label an after-hours single Yahoo fetch as continuous market-hours
updates. Preserve the disclosed unknown source-update time, inferred
completion and reconciliation/precision/history limits in the final report.

## Next authorized boundary

The current branch is still `codex/assignment3-part3-refinements`. Before a later
commit, use a dedicated Assignment 4 branch such as
`codex/assignment4-part1-market-data` to keep the Assignment 3 checkpoint separate.
No branch change was made during this review.

Review this list first. A later explicit instruction may authorize staging
only these files and showing the staged diff. It does not authorize a commit
or push unless the user says so. Avoid `git add .` or `git add -A` because the
untracked older submission tree is present. A proposed later commit title is
`Add Assignment 4.1 market ingestion replay and charts`.
