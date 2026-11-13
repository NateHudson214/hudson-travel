# Assignment 4 Part 1 video and submission checklist

The instructor-supplied rubric requires one Canvas upload: **`report.md`**. It
must summarize work, design, verification and limits; link supporting evidence;
identify the GitHub repository and submitted commit; and link one accessible
**30–60-second video**. Source code stays in GitHub. Do not upload code or ZIP
archives to Canvas. Earlier 3–4-minute rehearsal guidance is superseded.

## Proposed 50 to 60 second recording

An actual recording has now been supplied. MOV metadata measures **58.97 seconds**;
the user confirms instructor video access. The hosted viewing URL is still missing
from the report, and full content/hosted playback have not been independently
reviewed. See [recording metadata](../evidence/assignment4-step7/video-metadata.json).
The following remains a rehearsal plan, not a transcript of that recording. Keep the demo's
synthetic-data banner visible. Do not open the normal live Market view or rerun
the consumed live checker while following the current no-provider-request scope.

| Time | Screen/action | Suggested narration |
| --- | --- | --- |
| 0–8 s | Show saved `live-attempt.json` summary: HTTP 200, 391 observations, one request | “One actual after-hours Yahoo request saved and replayed 391 observations. Continuous live changes are not verified.” |
| 8–16 s | Switch to the controlled demo; show banner, price/volume panes and status | “This separate demonstration uses labeled synthetic data through the same application components.” |
| 16–25 s | Apply late candle/revisions; wait for 30 candles and latest volume 3000/revision 2 | “Late candles and corrections update both panes. Volume is replaced, not accumulated.” |
| 25–35 s | Simulate feed unavailable; wait for Unavailable while still connected | “The provider is unavailable; the socket stays connected, saved charts remain, and ages increase.” |
| 35–48 s | Restart service and replay; reload and confirm corrected values remain | “SQLite replay and the saved browser state restore the corrected observations.” |
| 48–58 s | Restore controlled feed; show Available and Unknown source-update time | “Recovery preserves revisions. Missing source-update time stays unknown. Saved checks passed 622 backend and 120 frontend tests.” |

Rehearse before recording. Two-second controlled polls, reconnect/reload and
window switching consume time; actual measured video duration must be between
30 and 60 seconds. Trim optional narration rather than misrepresenting a result.
Keep the actual Yahoo evidence separate from simulated screen data. The supplied
rubric defines submission format, but does not itself certify that simulation
satisfies every feature-specific requirement in the full assignment.

## Final checklist

- [ ] Confirm the full Part 1 feature requirements as well as this submission rubric.
- [x] Record one actual video and measure its duration: supplied MOV is 58.97 seconds.
- [ ] Watch the final hosted recording end to end.
- [ ] Ensure the required features and readable status/chart labels are visible.
- [ ] Keep synthetic-data labels and actual Yahoo evidence clearly distinguished.
- [x] Instructor video access confirmed by the user.
- [ ] Copy the hosted viewing URL into the report and verify final playback.
- [ ] Review `assignment4/part1/report.md` for work completed, key decisions, results and limits.
- [ ] Identify the actual Assignment 4 submitted commit after separately authorized versioning/publication; do not use the older Assignment 3 HEAD.
- [ ] Verify the submitted version exists in the linked GitHub repository and the instructor can access it.
- [ ] Replace local supporting links in the upload copy with verified absolute GitHub URLs pinned to that commit.
- [ ] Add the actual commit and accessible 30–60-second video URL; remove pending markers only after verification.
- [ ] Confirm all evidence/report/video links open from the standalone report.
- [ ] Upload **only `report.md`** to Canvas. Keep source code in GitHub; upload no code files or ZIP archives.
- [ ] Reopen/download the submitted report and retain the Canvas confirmation.

The commit, hosted video URL, playback/repository checks and Canvas actions remain pending. This guide
does not authorize provider requests, dependency changes, commits, publication
or submission.
