"""Exactly one bounded Yahoo attempt; temporary storage and durable evidence."""

import argparse
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time

import httpx

from backend.app.market.storage import MarketStore
from backend.app.market.yahoo import ingest_yahoo_once


async def run_check(output: Path, *, transport=None, deadline=20):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    report = {"kind": "single_live_yahoo_attempt", "symbol": "AAPL", "attempt_limit": 1,
              "started_at": datetime.now(timezone.utc).isoformat(), "deadline_seconds": deadline,
              "transport_retries": 0, "redirects": False, "state": "reserved",
              "http_requests": 0, "http_status": None}
    # An existing evidence file is a stop condition, never an invitation to retry.
    with output.open("x") as file:
        json.dump(report, file, indent=2)
    async def request_hook(request):
        report["http_requests"] += 1
        if report["http_requests"] > 1:
            raise RuntimeError("Single-attempt limit exceeded")
    async def response_hook(response):
        report["http_status"] = response.status_code
    started = time.monotonic()
    try:
        with TemporaryDirectory(prefix="assignment4-live-") as folder:
            path = Path(folder) / "market.sqlite3"
            store = MarketStore(path)
            async with httpx.AsyncClient(transport=transport if transport is not None else
                httpx.AsyncHTTPTransport(retries=0), follow_redirects=False, trust_env=False,
                event_hooks={"request": [request_hook], "response": [response_hook]}) as client:
                try:
                    result = await asyncio.wait_for(ingest_yahoo_once("AAPL", store, client=client), deadline)
                    report.update(status=result.status, reason=result.reason)
                except TimeoutError:
                    report.update(status="unavailable", reason="overall_deadline")
            rows = store.replay(limit=1000)
            if len(rows) == 1000:
                rows += store.replay(after_sequence=rows[-1].sequence, limit=1000)
            restored = MarketStore(path).replay(limit=1000)
            if len(restored) == 1000:
                restored += MarketStore(path).replay(after_sequence=restored[-1].sequence, limit=1000)
            report.update(observation_count=len(rows), high_watermark=store.high_watermark(),
                reopen_replay_matches=rows == restored,
                observations=[{"sequence": row.sequence, "revision": row.revision,
                    "outcome": row.outcome, "observation": row.observation.model_dump(mode="json")} for row in rows],
                temporary_database_removed_on_exit=True)
    except Exception as error:
        report.update(status="verification_error", reason=type(error).__name__)
    report.update(state="complete", elapsed_seconds=round(time.monotonic()-started, 3),
                  completed_at=datetime.now(timezone.utc).isoformat())
    output.write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True,
                        help="New evidence file; existing files are refused without dispatch")
    args = parser.parse_args()
    result = asyncio.run(run_check(args.evidence))
    print(json.dumps({key: result.get(key) for key in
        ("state", "status", "reason", "http_requests", "http_status", "observation_count", "elapsed_seconds")}))


if __name__ == "__main__":
    main()
