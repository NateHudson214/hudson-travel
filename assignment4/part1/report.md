# Assignment 4 Part 1 report

Prepared November 12, 2026. This is a local report draft for student review,
not a submitted or published checkpoint. Updated to match the instructor's
supplied submission rubric. **Not upload-ready:** the submitted commit, video
link, repository-access check and final supporting URLs are pending. The recording
has been supplied, and the user confirms instructor access to the video.

## Repository and submitted version

Repository: [NateHudson214/hudson-travel](https://github.com/NateHudson214/hudson-travel).

Submitted Assignment 4 Part 1 commit: **PENDING — the Assignment 4 working tree
has not been committed or published.** The existing Assignment 3 base commit is
not the submitted Assignment 4 version.

## Short video

Video URL: **PENDING — paste the hosted viewing/share URL into this report.**

Recording supplied: `Screen Recording 2026-11-12 at 10.06.23 PM.mov`.
Read-only inspection of the supplied MOV metadata measured **58.97 seconds**,
within the required 30-second to 1-minute range. The user confirms that the
instructor has access to the video. See [recording metadata](../../evidence/assignment4-step7/video-metadata.json).
The attachment is a local recording, not a hosted viewing URL. Its full content
and hosted playback were not independently reviewed during this report update.

The planned demonstration labels synthetic controls explicitly and separately
shows the saved real Yahoo-fetch evidence. The supplied submission rubric does
not resolve any additional feature-specific recording expectations; confirm them
against the full technical assignment if needed.

## Completed work and design decisions

The application now combines Yahoo chart ingestion, a shared WebSocket feed,
Vue candlestick/volume panes, visible provenance/age/feed status, and an isolated
SQLite journal with deterministic replay. Stable identities, receipt/source
timestamp meanings, local revisions and completion evidence are preserved.
Unknown provider update time remains unknown, and completion inference is labeled.

The one authorized actual Yahoo request succeeded at 9:36 PM New York time on
November 12: HTTP 200, 391 observations, 0.427 seconds, no retry. Temporary SQLite
reopening reproduced the journal. It was an after-hours fetch and does not prove
ongoing real-time updates. The controlled browser demonstration separately
verified late/revised candles, duplicates, timeout/unavailable status, retained
charts, restart/replay, recovery and subscription cleanup using synthetic data.

Key decisions are one serial polling owner per application process; an append-only
observation journal plus current candle heads; paired browser state/cursor saves;
and candlestick/volume panes sharing a UTC time axis. Revisions replace price and
volume snapshots; duplicates never accumulate volume. Late observations retain
their history, and replay uses durable ingestion sequence. Existing travel and
skills behavior and databases remain separate.

## Verification results

Saved Step 7 verification: **622 backend tests and 120 frontend tests passed**, along with
both non-fixing linters and the production build. Existing application data,
dependencies and product source were preserved during Step 7.

## Supporting documents and evidence

These are local draft references. Before uploading this report by itself, replace
them with verified **absolute GitHub URLs pinned to the actual submitted commit**.
Relative repository links will not reliably resolve from a standalone Canvas file.

- [Requirements matrix and design/evidence review](../../docs/assignment4-final-review.md)
- [Actual single Yahoo-fetch evidence](../../evidence/assignment4-step7/live-attempt.json)
- [Controlled browser observations](../../evidence/assignment4-step7/browser-verification.json)
- [Test/lint/build results](../../evidence/assignment4-step7/checks.json)
- [AI-use disclosure](../../AI-USE.md)

## Remaining limitations and submission status

One after-hours fetch does not verify continuously changing market-hours prices.
Per-candle provider update time remains unavailable; completion is explicitly
inferred, and upstream revision chronology cannot always be established. The
implementation uses one worker, browser numeric chart precision, and unpruned
local history; broader accessibility/cross-browser coverage remains unverified.

The instructor's supplied submission rubric requires **only `report.md` on
Canvas**, including this summary, supporting links, repository URL/submitted
commit and one accessible 30–60-second video. No source files or ZIP archives are
to be uploaded to Canvas. The actual recording and user-confirmed instructor video
access are now supplied. The hosted video URL, final playback/content review,
repository access, final commit/pinned links and submission remain pending. No new commit,
publication or submission was made.
Base repository HEAD remains `7b928ff5986c6f6a7c1d54c5f6c172d320863e5f`, which predates
this uncommitted Assignment 4.1 work; it is not a submitted Assignment 4.1 SHA.
