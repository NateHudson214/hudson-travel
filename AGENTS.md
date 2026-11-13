# Project Rules

These instructions apply to the entire repository.

## Architecture

- Keep backend code in `backend/` and frontend code in `frontend/`.
- Keep the FastAPI application entry point at `backend/app/main.py`.
- Keep HTTP endpoints under the `/api` prefix unless an endpoint is specifically
  intended for infrastructure or documentation.
- Keep Vue components focused and place reusable components under
  `frontend/src/components/`.

## Development

- Do not commit virtual environments, `node_modules`, build output, secrets, or
  local editor settings.
- Add or update tests when behavior changes.
- Prefer small, focused changes and document new setup requirements in
  `README.md`.
- Do not install or upgrade dependencies unless the task explicitly requires it.
- Keep secrets out of source control; document required environment variables in
  an `.env.example` file.
- Treat the instructor-supplied CSV files in `backend/data/` as read-only inputs.

## Verification

- Run relevant backend and frontend checks before declaring a change complete.
- If dependencies are unavailable, state which checks could not be run.

## Assignment 3 Skills Prototype

- Keep Assignment 3 as a separate view in this repository with its own database;
  preserve existing travel behavior and course CSVs. Keep the FastAPI entry point
  and frontend/backend layout described above.
- Part 1 is documentation-only unless the student explicitly requests an
  implementation experiment. Read docs/assignment3-part1-plan.md,
  docs/assignment3-part1-experience.md, and docs/assignment3-part1-technical.md
  before developing the skills experience. Clearly label proposals and
  distinguish measured results from design targets.
- Initial skill: six cycles of four-second inhale and six-second exhale, targeting
  60 active seconds. Keep the reviewed sequence in application-owned context.
  Do not let a model change the skill, timing, navigation, or saved preferences.
- Conversation is optional before/after breathing. The selected model boundary
  is reviewed reply IDs and approved fact IDs, rendered by the application;
  arbitrary model-written therapeutic prose is not an approved output.
- Keep Crisis support, Leave, and relevant Pause/Stop controls available during
  loading, failures, simpler view, and exercises. U.S. resource information must
  be labeled and independently bundled, not gated by a model or detector. Read
  docs/assignment3-part1-resources.md; reverify contacts before implementation.
- Use only fictional scenarios. Do not diagnose, claim therapy or monitoring,
  or offer/deploy/link the prototype as support for a real person in distress.
  Do not contact crisis services as a coursework test.
- Default tests and peer sessions to mocked responses. Live peer-testing calls
  require host selection and a durable budget of at most fifty dispatched calls;
  return to mock mode at the limit. No live calls are part of Part 1.
  The current student-selected skills allowance is ten dispatched calls/$1 total;
  preserve its durable ledger across history clearing and keep live mode disabled
  until separately authorized. See docs/assignment3-part2-adapter.md.
- Record timing from first exercise instruction through final planned step,
  including application delays. Report setup separately; exclude user-chosen
  pauses and crisis-resource access. Do not force users to leave at a deadline.
- Retain AI-USE.md and curated, redacted evidence. Never fabricate observations,
  failures, recordings, model identifiers, or submitted commits. Each milestone
  needs its own report.md: preserve assignment3/part1/report.md for Part 1 and
  use assignment3/part2/report.md for Part 2 without overwriting earlier reports.

## Course Macros

The existing macros below verify Hudson Travel. A skills-specific verification
procedure must be defined when the skills application is implemented.

Skills verification and current submission blockers are documented in
`docs/assignment3-part2-readiness.md` and the linked step verification guides.
A passing mock suite does not establish the actual model contribution required
by Part 2. Do not label a fixed mock or earlier hotel-model call as skills-model
evidence; live integration and calls require separate authorization.

### AutoLoop

Trigger: When the user says "AutoLoop", perform a bounded fix-and-verify loop.

1. Read `AGENTS.md`, `README.md`, and the relevant verification instructions.
2. State the acceptance check for the current task.
3. Run the smallest relevant check.
4. If the check fails for an in-scope source-code reason, inspect the evidence,
   make the smallest relevant correction, and rerun the check.
5. Repeat for no more than five correction cycles.
6. Stop early and ask for direction if the next action requires a dependency
   change, machine-level permission, destructive action, an unrelated process to
   be stopped, or broader scope.
7. Report every cycle, the final evidence, and anything not verified.

### SmokeTest

Trigger: When the user says "Run the smoke test", verify the working application
without changing source code or dependency declarations.

1. Read `AGENTS.md`, `README.md`, and `docs/verification.md`.
2. Run the backend pytest suite.
3. Run the frontend API-client tests, lint, and production build.
4. Check the intended backend and frontend ports. Never stop an unrelated
   process.
5. Start only the backend and frontend processes needed for this test in
   Codex-managed terminals.
6. Verify successful, unmatched, and blank-hotel-name API requests.
7. Use automated browser control to verify `Harbor Lantern Hotel`, lowercase,
   surrounding-space, partial-name, `Not a Real Hotel`, and blank-hotel-name
   searches against the acceptance behavior in `docs/verification.md`.
8. Confirm table values agree with the joined CSV records and that validation or
   request errors clear stale results.
9. Confirm that the browser displays no application error and report any UI
   behavior that could not be tested.
10. Unless the user asks to keep the app running, stop only the processes created
    by this smoke test.
11. Report concise evidence from tests, builds, endpoints, every automated UI
    interaction, and service cleanup.

### Combined Trigger

When the user says "AutoLoop: run the smoke test", run the SmokeTest macro. If an
in-scope check fails, use the AutoLoop rules to make the smallest correction and
repeat the smoke test until it passes, five correction cycles are exhausted, or
a stopping condition is reached.


## Assignment 4.1 Market Data

- Keep market logic in `backend/app/market/` and market storage separate from
  travel/skills databases. Do not reinterpret existing course CSVs as feed data.
- Follow `docs/assignment4-market-storage.md` for identity, source/receipt time,
  completion, revision, duplicate/stale handling and bounded journal replay.
- Preserve observation history. Replay uses persisted sequence, not wall-clock
  sorting, and applies only accepted records to reconstructed candle state.
- Use temporary databases and controlled observations in storage tests. Feed
  integration must document actual upstream time and completion semantics.

- Read `docs/assignment4-yahoo-ingestion.md` before integrating the Yahoo feed.
  Preserve missing per-candle update time as null and label completion inference.
  A usable HTTP response does not establish real-time freshness. Never substitute
  quote-level metadata for candle metadata or add overlapping volume snapshots.
- Keep provider tests controlled and use temporary market storage. Preserve feed
  unavailability without synthetic fallback. Future polling needs one serial owner.

- Read `docs/assignment4-market-stream.md` before changing market lifecycle or
  transport. Keep one serial owner per application process and use one worker.
  Start polling only for market subscriptions; cancel and await the owner and
  close its HTTP client on last disconnect and lifespan shutdown.
- Deliver journal sequences through a fixed initial replay boundary, then resume
  after the last scanned sequence. Keep sends bounded and release subscriptions
  during cancellation. Provider outage must not erase candles or imply socket
  disconnection; missing source update times remain unknown.

- Read `docs/assignment4-market-view.md` before changing the Vue market client.
  Keep Market outside KeepAlive so unmount releases sockets, timers and the
  subscription. Preserve Travel and Skills caching and existing HTTP proxy rules.
- Save market candle heads and their cursor as one versioned browser-storage
  entry. Apply only accepted revisions, ignore redelivered sequences, and never
  advance a saved cursor separately from reconstructed state. Missing provider
  source-update time stays Unknown; connection failure does not imply provider
  failure. Keep controlled browser evidence explicitly labeled synthetic.

- Read `docs/assignment4-market-charts.md` before changing chart presentation.
  Keep price/volume aligned on one time axis and preserve observed timestamps;
  never sum replacement volume snapshots or fabricate missing candles. Charts
  consume accepted state without changing persistence/cursor semantics.
- Preserve provisional/inferred completion labels, exact stored price strings
  outside numeric rendering, accessible tabular fallback and TradingView credit.
  Dispose chart, observer, crosshair callback and scheduled paint on unmount.

- Read `docs/assignment4-final-review.md` before final verification or claims of
  completion. Keep the repeatable demo explicitly synthetic, in temporary storage,
  and separate from normal startup. Its MockTransport must never dispatch Yahoo
  or model traffic. Preserve existing environment files, CSVs and databases.
- The authorized Step 7 live attempt is exhausted: do not repeat it, select another
  evidence filename to bypass the guard, or silently retry without explicit new
  user authorization. Live evidence and controlled evidence must remain distinct.
- Keep Assignment 4.1 reporting in `assignment4/part1/report.md`. Do not present
  the earlier Assignment 3 HEAD as a tested/submitted Assignment 4.1 commit.
