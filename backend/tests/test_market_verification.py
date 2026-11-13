import asyncio
import json
import hashlib
from pathlib import Path
import subprocess
import sys

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.scripts.market_live_check import run_check
from backend.scripts.market_demo import create_demo_app, journal
from backend.app.market.storage import MarketStore
from backend.app.market.yahoo import parse_chart
from backend.tests.test_market_yahoo import chart
from backend.tests.test_market_stream import eventually


def receive_until(ws, predicate):
    for _ in range(2000):
        frame = ws.receive_json()
        if predicate(frame):
            return frame
    pytest.fail("Expected controlled demo frame was not received")


def test_single_attempt_refuses_reusing_evidence_and_never_retries(tmp_path):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(429, text="upstream details must not enter evidence")
    output = tmp_path / "attempt.json"
    result = asyncio.run(run_check(output, transport=httpx.MockTransport(handler)))
    assert result["http_requests"] == 1 and result["http_status"] == 429
    assert (result["status"], result["reason"]) == ("unavailable", "rate_limited")
    assert result["observation_count"] == 0
    assert result["reopen_replay_matches"]
    assert "upstream details" not in output.read_text()
    with pytest.raises(FileExistsError):
        asyncio.run(run_check(output, transport=httpx.MockTransport(handler)))
    assert len(calls) == 1


def test_controlled_success_retains_identity_times_and_reopen_replay(tmp_path):
    result = asyncio.run(run_check(tmp_path / "mock.json", transport=httpx.MockTransport(
        lambda _: httpx.Response(200, json=chart()))))
    assert result["status"] == "available"
    assert result["observation_count"] == 3
    assert result["http_requests"] == 1 and result["reopen_replay_matches"]
    assert result["temporary_database_removed_on_exit"]
    first = result["observations"][0]
    assert first["observation"]["source_time"] is None
    assert first["observation"]["completion_basis"] == "successor_observed"
    assert first["observation"]["observation_id"]
    assert json.loads((tmp_path / "mock.json").read_text())["state"] == "complete"


def test_overall_deadline_stops_one_slow_request_without_retry(tmp_path):
    async def handler(request):
        await asyncio.sleep(.1)
        return httpx.Response(200, json=chart())
    result = asyncio.run(run_check(tmp_path / "slow.json", transport=httpx.MockTransport(handler), deadline=.01))
    assert result["reason"] == "overall_deadline"
    assert result["http_requests"] == 1 and result["observation_count"] == 0


def test_repeatable_demo_runs_real_adapter_stream_outage_revision_and_restart(tmp_path):
    path = tmp_path / "demo.sqlite3"
    app = create_demo_app(path, poll_interval=.01)
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws") as ws:
            receive_until(ws, lambda frame: frame["type"] == "status" and frame["provider_status"] == "available")
            assert client.get("/api/market-demo/status").json()["candle_count"] == 29
            client.post("/api/market-demo/revise")
            correction = receive_until(ws, lambda frame: frame["type"] == "observation"
                and frame["outcome"] == "accepted" and frame["observation"]["volume"] == 3000)
            assert correction["revision"] == 2
            client.post("/api/market-demo/outage")
            status = receive_until(ws, lambda frame: frame["type"] == "status" and frame["provider_status"] == "unavailable")
            assert status["provider_reason"] == "timeout" and status["connection_status"] == "connected"
            assert status["freshness"]["source_time"] is None
            facts = client.get("/api/market-demo/status").json()
            assert facts["candle_count"] == 30
            assert facts["outcomes"]["duplicate"] > 0
            cursor = facts["journal_count"]
            saved = path.read_bytes()
            restarted = client.post("/api/market-demo/restart").json()
            assert restarted["replay_equal_after_reopen"]
            with pytest.raises(WebSocketDisconnect) as error:
                while True:
                    ws.receive_json()
            assert error.value.code == 1001
        with client.websocket_connect(f"/api/market/ws?after_sequence={cursor}") as ws:
            assert receive_until(ws, lambda frame: frame["type"] == "replay_complete")["cursor"] == cursor
            receive_until(ws, lambda frame: frame["type"] == "status" and frame["provider_status"] == "unavailable")
            assert path.read_bytes() == saved
            assert client.get("/api/market-demo/status").json()["retired_owners_stopped"]
        client.portal.call(eventually, lambda: app.state.market_service.subscribers == 0
                           and app.state.market_service.task is None)
        assert client.post("/api/market-demo/unknown").status_code == 404


def test_journal_replay_survives_a_separate_python_process(tmp_path):
    from datetime import datetime, timezone
    path = tmp_path / "restart.sqlite3"
    store = MarketStore(path)
    batch = parse_chart(chart(), symbol="AAPL", received_at=datetime.now(timezone.utc), receipt_id="controlled-restart")
    store.ingest_many(list(batch.observations))
    serialized = json.dumps([row.observation.canonical_json() for row in journal(store)])
    expected = hashlib.sha256(serialized.encode()).hexdigest()
    code = ("import hashlib,json,sys; from pathlib import Path; "
            "from backend.app.market.storage import MarketStore; "
            "s=MarketStore(Path(sys.argv[1])); "
            "data=json.dumps([r.observation.canonical_json() for r in s.replay()]); "
            "print(hashlib.sha256(data.encode()).hexdigest())")
    completed = subprocess.run([sys.executable, "-B", "-c", code, str(path)],
        cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, timeout=10, check=True)
    assert completed.stdout.strip() == expected
