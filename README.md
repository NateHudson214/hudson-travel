# Hudson Travel

## Assignment 4.1 current verification

The Market view now includes Yahoo ingestion, WebSocket delivery, synchronized
candlestick/volume panes, status/age displays and isolated SQLite replay. Step 7
observed one actual Yahoo HTTP 200 response with 391 observations in temporary
storage; the controlled outage/restart demo and full regression checks passed.
This was one after-hours fetch, not proof of continuously changing market data.

Read the [requirements matrix, evidence and remaining review items](docs/assignment4-final-review.md)
and [local Assignment 4.1 report draft](assignment4/part1/report.md). For a repeatable
synthetic demonstration with no Yahoo calls, run from the repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 backend/.venv/bin/python -m backend.scripts.run_market_demo
```

Open `http://127.0.0.1:5188/#market`; use the clearly labeled demo controls for
outage, revisions, recovery and restart. Ctrl+C stops only the demo processes.
Normal application startup does not load these controls. No commit/publication
or submission is part of this review. Earlier milestone notes below are historical.

Hudson Travel is a small Vue and FastAPI application for searching offered
stays by hotel name and managing simulated bookings. Part 1 provides the hotel
search. The current Part 2 feature-branch work seeds SQLite and provides
frontend-driven booking creation, history, cancellation, and deletion.

The source CSV files in `backend/data/` are read-only seed inputs.

## Assignment 3 Part 3 — Work in progress

Started November 2, 2026 on `codex/assignment3-part3-refinements`, based on the
published Part 2 checkpoint `16deb696c24222519c88be73f6d29df1a3fbab76`.
The first refinement hides optional before/after conversation in Simpler view
until **Show more**, and corrects cancellation wording to refer to saved messages.
Compact ready-screen display save/reuse/reset remain available so a simpler
setup can still be saved explicitly. Pacing, user control, reduced motion and
independent support stay application-owned; travel is preserved.

[Part 3 plan and verified first step](docs/assignment3-part3-plan.md),
[15-scenario evaluation matrix / three behavior checks](docs/assignment3-part3-evaluation.md),
and [separate Part 3 report scaffold](assignment3/part3/report.md) distinguish
observed results from pending work. The full fifteen-scenario mocked evaluation and three behavior checks now passed
under the documented conditions. A fresh run observed 60.005 s DOM active /
60.002 s clock, with 17.146 s setup and twelve ordered cues. The [four repeated live attempts](docs/assignment3-part3-live-checks.md) produced
three expected selections and one timeout, without retries. The [isolated fresh-setup attempt](docs/assignment3-part3-setup.md) passed frontend/startup/browser checks; a [test-only fixture repair and dependency triage](docs/assignment3-part3-compatibility.md) now passes all 492 backend tests without version changes. The [four approved dependency updates](docs/assignment3-part3-dependencies.md) are verified in the isolated copy and recorded in the lockfile; its audit now reports seven moderate lint-tool findings, no high/critical findings. The original frontend installation has not been reinstalled. Both actual Part 3 recordings now have a [sampled media review](docs/assignment3-part3-media-review.md); hosted links are supplied with student-confirmed instructor access; final hosted playback and a committed clean checkout remain incomplete. The student's actual
creation/submission of a Part 2 recording was not confirmed.

The [final Part 3 readiness review](docs/assignment3-part3-readiness.md) maps the
full assignment to evidence and outstanding gates. Exact silent
[demo](docs/assignment3-part3-demo-script.md) and
[process/code](docs/assignment3-part3-process-script.md) scripts plus
[caption cards](assignment3/part3/recording-cards.html) are prepared; these are
supporting artifacts distinct from the two actual local videos. Hosted video links are in the Part 3 report, with viewing permission confirmed by the student. Final playback, a committed checkout, publication and repository-access checks remain pending.

Mocks remain default and were restored after the authorized live batch. Earlier steps installed no dependencies. The authorized fresh-setup attempt installed declared dependencies only in a temporary copy.
492 backend / 87 frontend tests, non-fixing lint and production build passed.
The original allowance now has eight reserved attempts/$0.80, leaving two/$0.20;
remaining allowance is not authorization for a live call. Prior milestone reports
and the separate Part 2 upload files are preserved. No Part 3 commit/publication
or Canvas submission has occurred.

## Assignment 3 Part 2 — Implementation progress

Open **Skills Prototype** in the application navigation (`/#skills`); Hudson
Travel remains the default (`/#travel`). The separate Vue view connects the
application-owned six-cycle breathing timer to isolated session APIs. It provides
Start, Pause, Resume, Stop, Leave, saved session history, simpler/static display
options, and persistent locally bundled U.S. crisis information. Device reduced
motion always keeps the cue still. Returning from crisis access stays paused.

Checkpoints save in order without blocking controls. Failures show **Not saved**
and an explicit retry. Reload never restarts breathing; review an unfinished
saved session and explicitly mark it interrupted only if it is no longer active
elsewhere. Closing the tab or choosing another exercise can lose unsent changes;
history reflects only acknowledged checkpoints. Display settings are recorded
per session. Explicit saved display choices are now available on the ready
screen: **Save display choices**, **Use last setup**, and **Reset display choices**.
Reload offers a saved setup without applying it; reuse never starts breathing.
Reset restores full view/device motion and clears only the saved setup, preserving
history. Reduced motion still overrides a saved gentle cue. Saving/reuse is optional;
changing controls or receiving a mock reply does not save choices automatically.
See [preferences and verification](docs/assignment3-part2-preferences.md).

No new dependency, environment setting, API key, or setup step is required.
Run the existing backend suite as documented below and npm test in frontend/;
the latter now includes both API-client and skills state-machine tests.
Skills session storage and lifecycle/history endpoints are now implemented under
`/api/skills/sessions`. The existing backend command serves them from
`backend/app/main.py`; the first skills request initializes the separate ignored
`backend/instance/skills_prototype.sqlite3` file. Travel startup and data remain
independent. No extra setup, dependency, environment variable, or model call is
needed. [Session API guide](docs/assignment3-part2-sessions.md) documents request
bodies, retries, state transitions, history pagination, and failure responses.

Optional **conversation before/after breathing** (mock by default) and separate read-only
conversation history are now connected. Text is stored locally without encryption;
use fictional messages only. Replies come from the approved application catalog,
with no live calls in default mode or automatic changes to the exercise. Exact retries
prevent duplicate pairs; skipping/Leave ignores late results. A sent turn may
finish saving before cancellation arrives. The existing skills database migrates from schema
v1–v4 to v5 without removing existing session, conversation, or preference data. No setup change is required for mocks.
See the [conversation API, verification, and limits](docs/assignment3-part2-conversations.md).

Both history views now offer **Clear saved skills history** with explicit
confirmation. It clears skills sessions/conversations and their child records,
keeps display choices/travel data, and rejects earlier queued saves/retries.
Cancel, Crisis support and Leave remain available in the confirmation. Failed
requests retain their original clear request for explicit retry; new activity
requires the current history generation. See [clear-history verification](docs/assignment3-part2-clear-history.md).

**Part 2 is not submission-ready:** four authorized real-model checks now
demonstrate basic reviewed reply/fact selection, and the app is back in mock mode. The approved checkpoint must be identified by its actual full SHA and
verified pinned links in the separate upload report. The
[readiness review and exact remaining steps](docs/assignment3-part2-readiness.md)
and [Part 2 report draft](assignment3/part2/report.md) distinguish these remaining
publication/review steps from later Part 3 work. The October 27 final review
rechecked mock failures, paused support return, Stop, offline support/Leave and
actual saved live replies in read-only browser history without new model calls.
The student approved the documented simpler-view and history-status-copy limits
on October 27 and authorized the checkpoint. The separate upload copy must still
record its actual commit and pinned evidence links. Follow the [checkpoint/submission checklist](docs/assignment3-part2-submission-checklist.md).
The last unchanged-source gate passed 492 backend/85 frontend tests, lint/build.

The pre-adapter readiness review ran 465 backend tests, 81 frontend tests, both linters and the
production build. One earlier verified production-preview run observed all twelve DOM
phase cues over 60.011 active seconds (clock 60.010 s; setup 12.055 s, ready-view
creation through Start). This is a single DOM observation, not hardware-paint or
clinical evidence. [Review evidence](docs/assignment3-part2-readiness.md) separates
it from an earlier run whose DOM timing was lost after reload and the prior
[60.004-second UI-step observation](docs/assignment3-part2-browser-verification.md).

The disabled adapter uses fixed `gpt-6-luna` and the backend-only `OPEN_AI` key.
`SKILLS_MODEL_MODE=mock` is the default; the actual environment file was not changed.
Do not enable live testing without separate student authorization. The selected
skills allowance is ten dispatched attempts/$1 total, enforced by a durable
ledger in the separate database. Each attempt reserves $0.10; failures/cancellation
are not refunded. History clearing preserves this ledger. Exhaustion returns new
turns to labeled mocks; retries never dispatch twice. There is no refill endpoint.
This is a conservative local reservation budget, not actual provider billing.
Use a single backend worker as in the startup commands. See the
[adapter contract, limits, and verification](docs/assignment3-part2-adapter.md).
No dependency change is required. Live account access/selection quality remains
subject to broader evaluation. Four authorized real skills-provider calls passed
their recorded expectations; no failed attempts or retries occurred. At that Part 2 checkpoint the durable
ledger had four reservations ($0.40), leaving six attempts/$0.60; current Part 3 allowance is stated above. These are
conservative reservations, not billed cost. See the
[live-check results and limits](docs/assignment3-part2-live-checks.md).

## Assignment 3.1 — Skills prototype design checkpoint

Assignment 3's approved design specifies a separate **Skills Prototype** view
and SQLite database in this repository. Part 1 was documentation-only; its
published documents preserve that proposal. Current implementation progress is
described above. The setup below runs the travel interface and shared backend;
both travel and the skills interface are connected.

The selected scope is six cycles of paced breathing (four seconds in, six
seconds out; 60 active seconds) with optional model conversation before or
after. Timing and navigation belong to the application. The model selects
reviewed replies and facts; it does not generate therapeutic instructions.
Clearly labeled U.S. crisis information is now a persistent, locally rendered
panel independent of the model and backend responses.

This is a coursework skills prototype for fictional testing only. It must not
diagnose, provide therapy, imply monitoring, or be offered/deployed as support
for someone in distress. Findings inform software design, not effectiveness.

Part 1 materials:

- [Requirements and milestone plan](docs/assignment3-part1-plan.md)
- [Experience flow, sketch, and R/D tradeoffs](docs/assignment3-part1-experience.md)
- [Technical design and planned reuse](docs/assignment3-part1-technical.md)
- [U.S. resource design and source verification](docs/assignment3-part1-resources.md)
- [Curated, redacted evidence log](evidence/assignment3-part1-log.md)
- [Documentation verification and runtime limits](docs/assignment3-part1-verification.md)
- [AI-use disclosure draft](AI-USE.md)
- [Part 1 submission report draft](assignment3/part1/report.md)
- [Final readiness review and checkpoint/submission steps](docs/assignment3-part1-readiness.md)

No new installation, dependency, environment variable, credential, or service
startup is needed to review Part 1. Read the Markdown files in a viewer that
renders Mermaid to see the flow diagram. The structural text sketch is also
included. Part 1 proposed backend/instance/skills_prototype.sqlite3; Part 2 now
creates it lazily on the first skills API request. Existing .env values are backend-only and must not be
copied into design evidence. Document future settings in .env.example before
implementation; no new settings are declared at this milestone.

The Part 1 report remains a draft until student review, an exact submitted
commit, published document links, and Canvas upload are
complete. The student-reported drafting model is GPT-6.1 Sol with medium effort;
desktop version is unavailable. Part 2 browser evidence now covers one timed exercise, backend-outage resource
access, and persistence after service restart. Full accessibility, broader live model
selection reliability, and clean-checkout behavior remain unverified.

## Prerequisites

- Python 3.11 or newer
- Node.js ^22.18.0 or >=24.12.0
- npm

## Backend setup

Hudson Travel reads the Geoapify credential from `.env` in the project root.
Create that local file from the key-free `.env.example`, then set:

```text
GEOAPIFY_API_KEY=your-local-key
OPENROUTER_API_KEY=your-local-openrouter-key
OPENROUTER_MODEL=nvidia/nemotron-3.5-lightning:free
OPEN_AI=your-local-openai-key
OPENAI_MODEL=gpt-6-luna
```

All credentials are loaded only by the Python backend and must not be placed
in Vue code or a `VITE_` variable. The local `.env` file is ignored by Git.
Restart the backend after creating `.env` or changing any value. The safe
`GET /api/health` response reports only whether each key is configured and
never returns a credential. It also reports the non-secret OpenRouter and
OpenAI model identifiers. A missing or blank `OPENROUTER_MODEL` uses the
reviewed free default `nvidia/nemotron-3.5-lightning:free`; a missing or blank
`OPENAI_MODEL` uses `gpt-6-luna`. Provider pricing, model availability, quotas,
and rate limits may change. OpenAI configuration and health reporting are now
implemented. After correcting the local `OPEN_AI` value, one controlled live
two-stage request completed on October 8, 2026. The read-only query and grounded
no-match answer were persisted, refreshed, and restored after service restart.
The model supplied 2024 dates for an otherwise yearless question. The versioned
prompt now explicitly defines the October 10–14, 2026 course-data range and
requires 2026 for yearless October date ranges. A single authorized rerun used
2026, but treated "through October 12" as checkout October 13 and returned an
incorrect $32.55 total for records totaling $325.50. That run is persistence
evidence, not final grounded-answer evidence; no retry was made.

The follow-up correction makes the required wording unambiguous: October 12 is
the excluded checkout boundary, so the requested nights are October 10 and 11.
For total-cost queries, SQL returns an integer `total_cost_cents`. The model
returns that same integer plus a `{{total_cost}}` marker; the provider-neutral
route boundary verifies the integer against retrieved records and replaces the
marker using cents divided by exactly 100. A missing, shifted, unsupported, or
free-form dollar amount is rejected safely. This safeguard is verified only
with mocked responses. One later authorized live attempt reached the proposal
stage, where the local validator rejected the proposed query for safety with
HTTP 422. The answer stage did not run, no retry occurred, and no success
evidence was created.

The persisted rejected proposal was diagnosed without execution or provider
traffic. It used a compound `UNION` shape and three joins, both outside the
existing safety boundary. The validator remains unchanged. The repository
prompt now requires the demonstration query to be one flat `SELECT` with no
compound form and exactly two joins across the three approved tables. Mocked
integration coverage verifies the October 10–11 retrieval and backend-grounded
`$200.00` result; at that stage, a corrected live result was still unverified.

One final authorized live run succeeded on October 9, 2026. The model proposed
one flat query with exactly two joins and the required `2026-10-10`/
`2026-10-12` inclusive/exclusive boundary. The validator accepted it, read-only
SQLite retrieval returned Hotel State College with two requested nights, 20
minimum rooms, and `total_cost_cents: 20000`, and the backend rendered the
grounded `$200.00` answer with the simulated-data disclosure. Conversation
`C000005`, messages `M000009` and `M000010`, and run `R000007` survived refresh
and a full service restart without another advisor POST or provider request.
The conversation-detail endpoint now returns the latest completed run's safe
grading fields, so reopening `C000005` also restores its SQL, structured
parameters, retrieved records, status, run ID, prompt version, and persisted
assistant answer. Read-only browser verification passed before and after a full
service restart using GET requests only. The student reviewed and accepted the
two PNGs as submission evidence. The Network image proves GET-only restoration;
the advisor image shows the saved question, `$200.00` answer, and simulated-data
disclosure, while the lower SQL, parameters, record, run ID, and prompt version
remain supported by the recorded browser verification rather than that crop.

The backend Geoapify controller resolves a supplied U.S. postcode through the
Forward Geocoding API. It sends the structured `postcode`, `type=postcode`,
`filter=countrycode:us`, and `format=json` parameters with a finite timeout. A
usable result must match the requested postcode and U.S. country code and
contain valid latitude and longitude coordinates. The internal result contains
only the postcode, country code, coordinates, and an available locality. Missing
configuration, an unresolved postcode, and provider failures remain distinct
sanitized errors. `GET /api/demo/zip-location` calls this controller with the
fixed demonstration ZIP `16802` and returns only the small location response.
Missing configuration returns HTTP 503, an unresolved ZIP returns HTTP 404, and
a provider failure returns HTTP 502 without exposing credentials or raw provider
details.

The graded entered-ZIP extension adds:

```text
GET /api/zip-location?zip_code={zip_code}
```

The route treats the ZIP as text, trims surrounding whitespace, and requires
exactly five ASCII digits so values such as `02113` keep their leading zero.
Missing or invalid input returns HTTP 400. Valid requests use the same backend
controller and sanitized 404, 503, and 502 mappings as the fixed demonstration.

Assignment 2 Part 1 adds the backend hotel-search contract:

```text
GET /api/hotels/nearby?zip_code={zip_code}
```

The route validates and resolves the exact U.S. ZIP, then asks Geoapify Places
for up to 20 `accommodation.hotel` features inside a strict 5,000-metre circle
around the returned point. The backend returns the resolved location,
`radius_meters`, `result_limit`, and sanitized hotel records containing the
provider place ID, optional name and formatted address, coordinates, and
optional distance. A successful search with no usable hotels returns HTTP 200
with an empty `hotels` array. Invalid ZIP, unresolved ZIP, missing
configuration, and provider failures remain distinct safe 400, 404, 503, and
502 responses. No key or provider URL is returned to Vue.

From the repository root:

```bash
python3 -m venv backend/.venv
source backend/.venv/bin/activate
python -m pip install -r backend/requirements.txt
uvicorn app.main:app --reload --reload-dir backend/app --app-dir backend
```

The API is available at <http://127.0.0.1:8000>. On first startup it creates
`backend/instance/hudson_travel.sqlite3`, creates the relational schema, and
seeds all four supplied CSVs in one transaction. Later startups use the saved
database without reloading deleted or changed seed records. The `instance/`
directory is ignored by Git.

Search with a request such as:

```text
GET http://127.0.0.1:8000/api/trips?hotel_name=Harbor%20Lantern%20Hotel
```

Interactive API documentation is available at <http://127.0.0.1:8000/docs>.

The implemented Part 2 backend endpoints are:

```text
GET    /api/users
GET    /api/bookings
POST   /api/bookings
PATCH  /api/bookings/{booking_id}
DELETE /api/bookings/{booking_id}
```

`POST /api/bookings` accepts `user_id` and `trip_id`; the backend assigns the
booking ID, booking date, and initial `confirmed` status. Cancellation retains
the record with `cancelled` status, while deletion permanently removes it.

The Assignment 2 Part 2 in-class local-hotel endpoints are:

```text
GET    /api/saved-hotels/ids
GET    /api/saved-hotels?zip_code={zip_code}
POST   /api/saved-hotels
DELETE /api/saved-hotels/{provider_place_id}
```

`POST /api/saved-hotels` stores one provider hotel together with the searched
ZIP and resolved location context. The provider `place_id` is retained exactly
as the local hotel key; provider name and address remain nullable. The same
transaction creates five simulated classroom nights for October 10–14, 2026.
Their defaults are $100.00 (`10000` cents) and 20 rooms. Repeating a save does
not duplicate rows or overwrite an edited rate or room count. Removing a saved
hotel transactionally removes its ZIP associations and demo nights without
touching Assignment 1 hotel, trip, user, or booking records.

The SQLite additions are `saved_hotels`, `saved_hotel_searches`, and
`demo_hotel_nights`. The association table supports multiple hotels for one ZIP
and multiple ZIPs for one hotel while preventing a duplicate hotel/ZIP pair.
An empty valid local ZIP lookup is HTTP 200 with an empty hotel list; a database
failure remains a clear error and does not trigger a live-provider fallback.

### Assignment 2 Part 2 provider client foundations

The backend has a focused OpenRouter client for the hotel advisor. Its first
function sends a natural-language question with
only the `saved_hotels`, `saved_hotel_searches`, and `demo_hotel_nights` schema
and forces one `propose_hotel_query` tool call. It returns an untrusted SQL and
parameter proposal but does not validate or execute it. Its second function
sends an already accepted query, bound parameters, bounded retrieved records,
and the original question through a forced `return_grounded_answer` tool call.
Strictly parsed arguments contain only a status (`answered`, `no_matches`, or
`insufficient_data`) and answer. Local checks reject a status that conflicts
with whether retrieved records exist.

Both functions use the backend-only key, configured model, finite timeouts,
deterministic settings, and bounded output tokens. Authentication, rate-limit,
unavailable-model, transport, provider, and malformed-response failures become
sanitized internal errors. Mocked tests cover the request and response contract;
no live OpenRouter request has been made. The read-only SQL validator and
retrieval layer are implemented separately as described below and are now
wired into the mocked backend endpoint. This client remains available for
compatibility but is no longer the route default.

### Assignment 2 Part 2 read-only retrieval boundary

The advisor query module accepts an untrusted query proposal and an explicitly
supplied SQLite path. Before opening a connection it requires one bounded,
parameterized `SELECT` (or non-recursive `WITH ... SELECT`) over only
`saved_hotels`, `saved_hotel_searches`, and `demo_hotel_nights`; rejects unsafe
syntax, operations, tables, parameters, joins, and unbounded results; and never
interpolates values into SQL.

Execution opens a fresh SQLite URI connection with `mode=ro`, enables
`query_only`, disables trusted-schema behavior, installs a deny-by-default
authorizer and progress handler, and uses `Connection.execute` with bound
parameters. Row count, text-cell size, serialized result size, and JSON-safe
scalar output are bounded. Sanitized internal errors disclose no query,
database path, or SQLite details. Focused tests use temporary databases only
and verify that valid multi-night retrieval and adversarial attempts leave all
stored rows unchanged.

### Assignment 2 Part 2 hotel-advisor backend endpoint

```text
POST /api/hotel-advisor
{"question":"Which saved hotel has rooms from October 10 through October 12, and what is the total cost?"}
```

The route trims a required string question, limits it to 500 characters, and
returns HTTP 400 before any workflow stage for invalid input. For valid input it
calls the SQL proposer, passes the exact proposal and application database path
to the read-only executor, and passes the normalized question, accepted SQL,
bound parameters, and exact bounded records to the grounded-answer call. The
response contains `status`, `question`, `proposed_sql`, `query_parameters`,
`retrieved_records`, and `answer` for grading evidence.

Rejected or excessive queries return 422 without a second provider request;
database execution/result failures return 500. Missing provider configuration
returns 503, rate limits return 429, and authentication, model, transport,
provider, or malformed-response failures return a sanitized 502. A valid empty
retrieval still reaches the grounded-answer stage so it can explain the
no-match state. Focused route tests inject all three stages and use only the
temporary test database. A bounded October 8, 2026 browser smoke test also
verified the complete Vue/FastAPI/validator/read-only SQLite/persistence path
with deterministic local-only provider mocks. Live provider connectivity is
verified, while a correct grounded matching answer remains pending.

The prioritized OpenAI path now shares provider-neutral `QueryProposal`,
`GroundedAnswer`, and sanitized provider-error contracts with that existing
workflow. The repository-owned instructions are loaded explicitly from
`prompts/hotel-assistant.md`; the SHA-256 of its exact bytes is exposed
internally as the prompt version for later persistence.

The focused OpenAI client uses direct `httpx` requests to the Responses API,
`OPEN_AI`, and `OPENAI_MODEL`. It sends `store: false`, finite timeouts,
bounded output limits, and one forced strict function call for each stage. The
first result is converted to the shared untrusted query proposal; the second is
converted to the shared grounded answer and checked against record presence.
All OpenAI tests use `httpx.MockTransport`. The preserved OpenRouter client
continues to pass its compatibility tests, while `POST /api/hotel-advisor` now
uses the OpenAI proposal and grounded-answer callables by default. Mocked
end-to-end route tests exercise both model stages around real read-only
retrieval from a temporary database. A controlled live request later completed
both provider stages and the local read-only retrieval boundary. It produced a
grounded no-match result because the model bound the yearless October dates to
2024 instead of the stored 2026 demonstration dates. Focused prompt regression
coverage now requires the 2026 yearless-date rule. The subsequent live run used
2026 and retrieved records, but its checkout boundary and total were incorrect,
so a correct grounded live answer remains unverified.

Advisor history is now stored additively in `advisor_conversations`,
`advisor_messages`, and `advisor_runs`. A request without `conversation_id`
starts a conversation; a request with a known ID continues it with at most the
12 most recent user/assistant messages supplied as provider context. Short
transactions persist the user message and pending run before the first model
stage, the proposal and retrieval evidence between stages, and the assistant
message after success. Provider waits never hold a SQLite write transaction.
Failed attempts retain only a safe category and message.

Successful advisor responses preserve the grading fields and additionally
return `conversation_id`, `user_message_id`, `assistant_message_id`, `run_id`,
and `prompt_version`. The read-only history endpoints are:

```text
GET /api/advisor/conversations
GET /api/advisor/conversations/{conversation_id}
```

They return bounded user-visible conversation information only. They do not
return hidden prompts, audit SQL, provider metadata, credentials, raw errors,
or database paths. Persistence and follow-up behavior have been verified with
temporary SQLite databases and mocked provider responses in both automated and
visible-browser checks, including page refresh and full service restart. One
live OpenAI no-match workflow and the later incorrect-answer workflow both have
refresh/restart persistence evidence; a correct matching answer remains
pending.

## Frontend setup

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open <http://127.0.0.1:5173>. Vite proxies `/api` requests to the backend at
port 8000 during development. The **ZIP lookup demonstration** panel sends
`GET /api/demo/zip-location` only to FastAPI and displays the fixed ZIP 16802
location without placing the Geoapify credential in Vue. The same panel also
accepts an entered five-digit ZIP as text, validates it locally, sends it to
`GET /api/zip-location`, and displays the returned location in a plain table.
Invalid or failed entered-ZIP lookups clear stale dynamic results and show clear
feedback. The Part 1 nearby-hotel interface uses a separate five-digit ZIP
search. It now checks SQLite first. Saved matches are labeled **Saved locally**,
include the five dated simulated rate/room rows, and are explicitly described as
an incomplete subset. Only a successful empty local lookup falls through to the
existing live endpoint, whose results are labeled **API results**. A local
database error stops the search instead of contacting Geoapify. Live result
cards offer **Add to Local**; saved provider IDs are reloaded after page refresh,
and saved cards offer **Remove from Local**. The list and markers continue to
share one selected provider place ID. Leaflet uses standard OpenStreetMap tiles
with visible tile attribution, and provider identity/location attribution stays
visible for live and saved records. Automated checks and the bounded October 1,
2026 browser verification passed. That verification covered frontend Add and
Remove, refresh and full-service restart persistence, local-first Network
behavior, DB Browser editing, the visible edited rate/room values, existing
workflow regressions, and a clean console.
Search for a hotel,
choose a traveler and one of the displayed offered stays, and use **Create
booking**. The booking-history table is loaded from SQLite and provides
**Cancel**, **Delete**, and **Refresh history** actions. Cancelled records remain
visible; deleted records disappear only after the backend confirms deletion and
history is reloaded.

The **Ask about saved hotels** panel uses only the local FastAPI advisor routes.
It loads persisted conversation summaries at startup, reopens the most recently
updated conversation, supports new conversations and follow-up questions, and
reloads history from SQLite after a successful answer. It displays ordered
messages, proposed SQL, bound parameters, retrieved local records, the grounded
answer, and answered/no-match/insufficient-data status. Nightly rates and room
availability are labeled as simulated course data. Advisor errors remain
isolated from ZIP, nearby-hotel, map, Assignment 1 search, and booking state.
API-client tests, both linters, and the production build pass. The bounded
mocked browser check verified loading and disabled controls, ordered new and
follow-up messages, grading evidence, new/reopened conversations, refresh and
restart persistence, safe failures, isolated existing travel state, and a
clean console. No external provider request was made during that mocked check.
A later controlled live workflow completed both OpenAI stages, validated and
executed one read-only query, and persisted its grounded no-match result. The
model chose 2024 for the yearless October question rather than the stored 2026
dates. The prompt correction caused the next live proposal to use 2026, but it
bound checkout to October 13 and the answer reported $32.55 for records totaling
$325.50. Both runs remain connectivity, persistence, and boundary evidence—not
final matching-answer submission evidence.

## Verification

After both environments are prepared, run the automated checks documented in
`docs/verification.md`. The current checks cover:

- `Harbor Lantern Hotel` returns its two offered stays.
- Lowercase, surrounding-space, and partial `Lantern` searches return the same
  two stays.
- `Not a Real Hotel` returns an empty list and a clear no-results message.
- A blank hotel name produces a clear validation error and clears stale results.
- Exact one-time seed counts and IDs.
- Persistent creation, cancellation, and deletion using temporary test
  databases.
- Monotonic booking IDs that are not reused after deletion.
- Frontend clients for loading travelers/history and sending the exact create,
  cancel, and delete requests.

Dependencies belong only in the project-local ignored directories
`backend/.venv/` and `frontend/node_modules/`. The development SQLite file also
remains local and ignored. The automated source checks, frontend-driven browser
CRUD, browser refresh, controlled failure, and full process-restart persistence
checks passed on September 14, 2026.

## Assignment 2 Part 2 chatbot checkpoint

The reviewed chatbot implementation and accepted evidence are preserved in
[`acdd832c1a78c0351238ca18f1c54bb6b90340b7`](https://github.com/NateHudson214/hudson-travel/commit/acdd832c1a78c0351238ca18f1c54bb6b90340b7).
The non-fast-forward merge into `main` is
[`6ea8d491e286e11bdbc2dbb0c714d7a66a4ff7ef`](https://github.com/NateHudson214/hudson-travel/commit/6ea8d491e286e11bdbc2dbb0c714d7a66a4ff7ef).
The student completed the final VS Code review, and the complete automated,
documentation, evidence, protected-file, ignore, and read-only database gate
passed on the feature branch and merged `main`. The feature branch and final
merged checkpoint are published; Canvas submission remains a manual step.


## Assignment 4.1 — Step 2 market storage

Provider-neutral candle observations and isolated SQLite reconciliation/replay
are implemented in `backend/app/market/`. No market feed, WebSocket, chart,
route or startup integration is enabled. No new dependency or configuration is
needed. Market storage is separate from travel and skills databases and opens
only when explicitly instantiated. See [the contract, reconciliation rules,
replay procedure and focused test command](docs/assignment4-market-storage.md).


## Assignment 4.1 — Step 3 Yahoo ingestion

A one-shot Yahoo Finance chart adapter now feeds the isolated market store using
the existing httpx dependency. It preserves unknown provider update times and
labels successor-based candle completion as inferred. Controlled-response tests
cover feed unavailability without replacing saved data. No scheduler, startup
integration, WebSocket or chart is enabled. See
[provider semantics, limits and test command](docs/assignment4-yahoo-ingestion.md).


## Assignment 4.1 — Step 4 backend market stream

The backend exposes `ws://localhost:8000/api/market/ws?after_sequence=0`.
Market startup is lazy: the first subscription starts one shared AAPL polling
owner, and the last disconnect or application shutdown stops it and closes its
HTTP client. Use the existing single-worker startup command. Ordinary travel and
skills use does not open a market database or poll Yahoo. No new dependency,
frontend view, WebSocket proxy or chart is added at this step.

The stream replays persisted observations and resumes live delivery from durable
journal cursors. Provider availability, connection state and data age stay
separate. See [protocol, lifecycle, limits and controlled verification](docs/assignment4-market-stream.md).


## Assignment 4.1 — Step 5 Market view

Open `http://localhost:5173/#market` with the normal backend/frontend commands.
The separate Market tab shows AAPL candle observations, source, connection and
provider status, candle/receipt ages and unknown source-update time. Opening the
view subscribes to the feed; leaving it closes this subscription and its timers.
Saved browser state and replay cursor are kept together; Disconnect/Reconnect
and Rebuild saved market data provide explicit recovery controls.

The existing Vite development proxy now forwards the market WebSocket path. No
charts, new dependencies, package changes or backend changes are added in Step 5.
See [client behavior, cache limits and controlled verification](docs/assignment4-market-view.md).


## Assignment 4.1 — Step 6 market charts

Market now includes synchronized candlestick and volume panes using
`lightweight-charts` 5.3.0 (and required `fancy-canvas` 2.1.0). The shared time axis
is UTC. Faded/amber candles are provisional; the inspector and existing table
retain exact strings, revisions and completion labels. Existing source/age/feed
status remains visible. Late and revised observations replace chart points without
changing the feed, browser cursor or SQLite contract. Leaving Market removes
the chart, resize observer and callbacks along with its existing subscription.

The exact dependency additions are recorded in the frontend manifest/lockfile;
normal fresh setup uses those files. See [library references, attribution, limits
and controlled browser verification](docs/assignment4-market-charts.md).
Live Yahoo availability is not established by synthetic chart verification.


## Assignment 4.2 — Step 1 implementation plan

The [Step 1 plan](docs/assignment4-part2-plan.md)
defines SMA/crossover rules, unfinished/revised candle handling, simulated
execution/accounting, historical versus observation-time evaluation, and future
reference, browser and GitHub Actions checks. No new setup or dependency is
required for this planning milestone. Part 4.1 and its evidence remain intact.


## Assignment 4.2 — Step 2 pure indicators

The backend now has a pure 5/20 SMA and crossover engine with exact rational
comparisons, completed-candle filtering, revision/late-candle rebuilds and
incremental append calculations. It adds no feed, API, trading, chart or setup
changes. See [semantics, standard-library references, independent verification
and the focused test command](docs/assignment4-part2-indicators.md).


## Assignment 4.2 — Step 3 simulated accounting and persistence

Pure controlled simulation logic now tracks one-share crossover decisions, orders,
fills, exact cash/basis and realized/unrealized P/L. An explicitly opened separate
SQLite store provides atomic event/account updates, retries and deterministic
replay. It is not connected to feed ingestion, application startup or the UI,
and no new setup or dependency is needed. See [execution/accounting assumptions,
controlled evidence, tests and the ingestion-batch prerequisite](docs/assignment4-part2-simulation.md).


## Assignment 4.2 — Step 4 historical backtesting API

The backend now supports bounded historical SMA backtests with frozen input/config
snapshots, next-selected-completed-open execution, exact accounting, trades and
close-sampled equity results. `/api/market/backtests` uses supplied snapshots or
read-only exports of the existing market journal; it never fetches a provider.
Saved runs live in a separate, lazily created backtest database. No new dependency
or setup step is needed. See [API requests, historical timing assumptions, limits
and controlled verification](docs/assignment4-part2-backtesting.md).


## Assignment 4.2 — Step 5 Vue workstation

Market now shows backend-calculated completed-candle SMAs/crossovers and a separate
historical workstation for immutable runs, exact account results, trade ledgers
and equity. Existing feed source/ages/status stay visible; current observations
never automatically trade. No new dependency is needed. See [presentation rules,
bounded adapter, controlled browser evidence and isolated demo command](docs/assignment4-part2-workstation.md).


## Assignment 4.2 — Step 6 controlled browser tests and GitHub Actions

A pinned development-only Playwright runner now retains four repeatable Chromium
workstation scenarios, with temporary travel/skills/market/backtest stores, a
clearly labeled synthetic feed and external-network guards. The browser suite
owns separate test services and checks their cleanup. Normal providers, live
skills mode and observation-driven trading are not enabled.

See [setup, coverage, primary references, local evidence and hosted CI gaps](docs/assignment4-part2-browser-ci.md).
Fresh frontend setup uses `npm ci --ignore-scripts --no-audit --no-fund`; browser
setup separately downloads the matching Chromium headless shell (and Playwright
helper) with `PLAYWRIGHT_BROWSERS_PATH=../.browser-cache npx --no-install playwright install --only-shell chromium`
from `frontend/`. Run `PLAYWRIGHT_BROWSERS_PATH=../.browser-cache npm run test:browser`.
The downloaded cache and browser results are ignored. `npm run lint:check` runs
both linters without fixes; existing lint scripts remain available.

The workflow runs backend tests, frontend tests, non-fixing lint, production build
and controlled browser tests on every push and pull request. It pins official
actions and tool versions, uses read-only repository permissions and needs no
secrets. CI installs backend requirements with `backend/constraints-ci.txt`,
which captures the tested Python versions without changing normal requirements;
this is not a hash-locked or cross-platform guarantee. Local verification passed
801 backend / 147 frontend / 4 browser tests, lint and build. **No GitHub Actions
run has been verified: publication and Linux-hosted checks require a later
authorized commit/push.** Source databases and runtime packages were preserved.


## Assignment 4.2 — Step 7 integrated evidence and report

The [Part 2 requirements/evidence review](docs/assignment4-part2-final-review.md)
and [local report draft](assignment4/part2/report.md) separate controlled browser/
accounting tests, the earlier actual Yahoo retrieval, and a new offline historical
backtest of that saved snapshot. No new provider request was made. The offline
5/20 run used 390 completed bars (one provisional excluded), ended flat with
cash/equity 9997.88385009765625 USD and realized P/L -2.11614990234375 USD.
This one-session modeled loss is not evidence of live execution or general
strategy performance. Temporary storage reopen/replay and independent SMA/ledger
checks passed without opening the normal application stores.

Current local checks passed 801 backend / 147 frontend / 4 controlled browser
tests, non-fixing lint and production build using existing installations. The
report remains a draft: a submitted Part 2 commit, published supporting links,
actual hosted GitHub Actions evidence, instructor access checks and an accessible
30–60-second Part 2 video are still pending. No commit, push, publication or
Canvas submission occurred. Earlier reports/databases and feed contracts remain
preserved; observation-driven trading remains disabled.
