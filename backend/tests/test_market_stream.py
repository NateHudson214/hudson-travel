import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
import pytest
from starlette.websockets import WebSocketDisconnect

from backend.app.market.contracts import MarketObservation
from backend.app.market.routes import router
from backend.app.market import routes
from backend.app.market.service import MarketFeedService
from backend.app.market.storage import MarketStore, MarketStorageError
from backend.app.market.yahoo import FeedResult


NOW = datetime(2026, 11, 11, 15, 3, tzinfo=timezone.utc)


def observation(identity="a", **changes):
    return MarketObservation.model_validate(dict(
        observation_id=identity, source="yahoo finance", symbol="AAPL", interval_seconds=60,
        candle_start=NOW-timedelta(minutes=2), source_time=None, received_at=NOW-timedelta(seconds=5),
        open=100, high=105, low=99, close=102, volume=20, complete=False,
        completion_basis="unknown") | changes)


class ControlledPoller:
    def __init__(self):
        self.actions = asyncio.Queue()
        self.calls = self.active = self.maximum_active = self.cancelled = 0

    async def __call__(self, symbol, store, *, client):
        self.calls += 1
        self.active += 1
        self.maximum_active = max(self.maximum_active, self.active)
        try:
            action = await self.actions.get()
            if isinstance(action, Exception):
                raise action
            if isinstance(action, FeedResult):
                return action
            records = tuple(store.ingest_many(action))
            return FeedResult("available", None, NOW, records)
        except asyncio.CancelledError:
            self.cancelled += 1
            raise
        finally:
            self.active -= 1


async def eventually(predicate):
    async def wait():
        while not predicate():
            await asyncio.sleep(0.001)
    await asyncio.wait_for(wait(), 2)


@pytest.fixture
def harness(tmp_path):
    poller = ControlledPoller()
    clients = []
    def client_factory():
        client = httpx.AsyncClient(transport=httpx.MockTransport(
            lambda _: pytest.fail("Controlled stream test reached an HTTP provider")))
        clients.append(client)
        return client
    service = MarketFeedService(tmp_path / "market.sqlite3", poller=poller,
        poll_interval=0.005, heartbeat_interval=0.02, send_timeout=0.5,
        now_provider=lambda: NOW, client_factory=client_factory)
    @asynccontextmanager
    async def lifespan(app):
        app.state.market_service = service
        await service.start()
        try:
            yield
        finally:
            await service.close()
    app = FastAPI(lifespan=lifespan)
    app.include_router(router)
    return app, service, poller, clients


def until(ws, predicate, max_frames=100):
    for _ in range(max_frames):
        frame = ws.receive_json()
        if predicate(frame):
            return frame
    pytest.fail("Expected stream frame did not arrive within heartbeat bound")


def test_startup_is_lazy_and_shutdown_cleans_up(harness):
    app, service, poller, clients = harness
    with TestClient(app):
        assert service.started
        assert service.task is None
        assert not service.path.exists()
        assert poller.calls == 0 and clients == []
    assert not service.started
    assert service.task is None


def test_connection_replay_wire_identity_and_idle_disconnect(harness):
    app, service, poller, clients = harness
    persisted = MarketStore(service.path).ingest(observation())
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws") as ws:
            connected = ws.receive_json()
            assert connected["type"] == "connected" and connected["replay_through"] == 1
            status = ws.receive_json()
            assert status["connection_status"] == "connected"
            frame = ws.receive_json()
            assert frame["mode"] == "replay" and frame["sequence"] == persisted.sequence
            assert frame["candle_id"] == persisted.observation.candle_id
            assert frame["revision"] == 1 and frame["outcome"] == "accepted"
            assert frame["observation"]["observation_id"] == "a"
            assert frame["observation"]["source_time"] is None
            assert frame["observation"]["completion_basis"] == "unknown"
            assert ws.receive_json() == {"type": "replay_complete", "cursor": 1}
            client.portal.call(eventually, lambda: poller.calls == 1)
        client.portal.call(eventually, lambda: service.subscribers == 0 and service.task is None)
        assert poller.cancelled == 1
        assert all(c.is_closed for c in clients)


def test_two_clients_share_owner_until_last_disconnect(harness):
    app, service, poller, clients = harness
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws") as first:
            first.receive_json()
            with client.websocket_connect("/api/market/ws") as second:
                second.receive_json()
                client.portal.call(eventually, lambda: service.subscribers == 2 and poller.calls == 1)
                assert len(clients) == 1
                client.portal.call(poller.actions.put, [observation()])
                assert until(first, lambda m: m["type"] == "observation")["sequence"] == 1
                assert until(second, lambda m: m["type"] == "observation")["sequence"] == 1
            client.portal.call(eventually, lambda: service.subscribers == 1)
            assert service.task is not None and not clients[0].is_closed
        client.portal.call(eventually, lambda: service.task is None)
    assert poller.maximum_active == 1 and all(c.is_closed for c in clients)


def test_append_during_blocked_replay_has_no_gap_or_duplicate(harness, monkeypatch):
    app, service, poller, _ = harness
    MarketStore(service.path).ingest(observation())
    blocked = asyncio.Event()
    release = asyncio.Event()
    original_send = routes.send
    async def controlled_send(ws, owner, message):
        if message.get("mode") == "replay" and message["type"] == "observation":
            blocked.set()
            await release.wait()
        await original_send(ws, owner, message)
    monkeypatch.setattr(routes, "send", controlled_send)
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws") as ws:
            assert ws.receive_json()["replay_through"] == 1
            client.portal.call(blocked.wait)
            client.portal.call(poller.actions.put, [observation("b", close=103)])
            client.portal.call(eventually, lambda: service.generation >= 1)
            client.portal.call(release.set)
            replay = until(ws, lambda m: m["type"] == "observation")
            assert (replay["sequence"], replay["mode"]) == (1, "replay")
            assert until(ws, lambda m: m["type"] == "replay_complete")["cursor"] == 1
            live = until(ws, lambda m: m["type"] == "observation")
            assert (live["sequence"], live["mode"], live["revision"]) == (2, "live", 2)
            assert until(ws, lambda m: m["type"] == "checkpoint")["cursor"] == 2


def test_reconnect_resumes_after_saved_global_cursor_and_filters_other_symbols(harness):
    app, service, poller, _ = harness
    store = MarketStore(service.path)
    store.ingest_many([observation(), observation("other", symbol="MSFT"), observation("b", close=103)])
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws?after_sequence=1") as ws:
            assert ws.receive_json()["replay_through"] == 3
            frame = until(ws, lambda m: m["type"] == "observation")
            assert frame["sequence"] == 3 and frame["observation"]["symbol"] == "AAPL"
            assert until(ws, lambda m: m["type"] == "replay_complete")["cursor"] == 3
        client.portal.call(eventually, lambda: service.task is None)
        store.ingest(observation("c", close=104))
        with client.websocket_connect("/api/market/ws?after_sequence=3") as ws:
            frame = until(ws, lambda m: m["type"] == "observation")
            assert frame["sequence"] == 4 and frame["revision"] == 3


@pytest.mark.parametrize("reason", ["timeout", "rate_limited", "access_denied", "no_data"])
def test_provider_outage_does_not_disconnect_or_erase_saved_data(harness, reason):
    app, service, poller, _ = harness
    persisted = MarketStore(service.path).ingest(observation())
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws") as ws:
            ws.receive_json()
            client.portal.call(poller.actions.put, FeedResult("unavailable", reason, NOW))
            status = until(ws, lambda m: m["type"] == "status" and m["provider_status"] == "unavailable")
            assert status["connection_status"] == "connected" and status["provider_reason"] == reason
            assert status["freshness"]["timeliness"] == "unknown"
            assert status["freshness"]["candle_age_seconds"] == 120
            assert status["freshness"]["receipt_age_seconds"] == 5
            assert status["freshness"]["provider_update_age_seconds"] is None
            assert service.store.current(persisted.observation.candle_id) == persisted
            client.portal.call(poller.actions.put, [observation("recovered", close=104)])
            recovered = until(ws, lambda m: m["type"] == "observation" and m["mode"] == "live")
            assert recovered["sequence"] == 2
            assert until(ws, lambda m: m["type"] == "status" and m["provider_status"] == "available")["provider_reason"] is None


def test_heartbeat_refreshes_ages_without_new_data(harness):
    app, service, _, _ = harness
    MarketStore(service.path).ingest(observation())
    clock = [NOW]
    service.now_provider = lambda: clock[0]
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws") as ws:
            before = until(ws, lambda m: m["type"] == "status")
            client.portal.call(lambda: clock.__setitem__(0, NOW + timedelta(seconds=10)))
            after = until(ws, lambda m: m["type"] == "status" and m["freshness"]["receipt_age_seconds"] == 15)
            assert after["freshness"]["candle_age_seconds"] == before["freshness"]["candle_age_seconds"] + 10


@pytest.mark.parametrize("cursor", ["-1", "abc", "1.5", "9"*30, "１２", "1"])
def test_invalid_or_ahead_cursors_never_start_a_poll(harness, cursor):
    app, service, poller, clients = harness
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws?after_sequence=" + cursor) as ws:
            frame = ws.receive_json()
            assert frame["type"] == "error"
            assert frame["reason"] == ("cursor_ahead" if cursor == "1" else "invalid_cursor")
            with pytest.raises(WebSocketDisconnect) as error:
                ws.receive_json()
            assert error.value.code == 1008
        assert poller.calls == 0 and clients == [] and service.subscribers == 0


def test_storage_failures_are_separate_from_provider_status(harness):
    app, service, poller, _ = harness
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws") as ws:
            ws.receive_json()
            client.portal.call(poller.actions.put, MarketStorageError("private path"))
            status = until(ws, lambda m: m["type"] == "status" and m["storage_status"] == "unavailable")
            assert status["provider_status"] == "unknown"
            assert status["runtime_error"] == "storage_unavailable"
            assert "private path" not in str(status)


def test_full_poll_deadline_cancels_hung_poller_and_remains_connected(harness):
    app, service, poller, _ = harness
    service.poll_timeout = 0.02
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws") as ws:
            status = until(ws, lambda m: m["type"] == "status" and m["provider_status"] == "unavailable")
            assert status["provider_reason"] == "timeout"
            assert status["connection_status"] == "connected"
            assert poller.maximum_active == 1 and poller.cancelled >= 1


def test_shutdown_with_active_subscription_cancels_owner_and_wakes_stream(harness):
    app, service, poller, clients = harness
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws") as ws:
            ws.receive_json()
            client.portal.call(eventually, lambda: poller.active == 1)
            client.portal.call(service.close)
            with pytest.raises(WebSocketDisconnect) as error:
                while True:
                    ws.receive_json()
            assert error.value.code == 1001
        client.portal.call(eventually, lambda: service.subscribers == 0)
    assert service.task is None and poller.active == 0
    assert all(c.is_closed for c in clients)


def test_service_not_started_reports_unavailable_without_storage(tmp_path):
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws") as ws:
            assert ws.receive_json() == {"type": "error", "reason": "service_unavailable"}
            with pytest.raises(WebSocketDisconnect) as error:
                ws.receive_json()
            assert error.value.code == 1013


def test_client_command_closes_connection_and_releases_subscription(harness):
    app, service, _, _ = harness
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws") as ws:
            ws.receive_json()
            ws.send_text("unexpected command")
            with pytest.raises(WebSocketDisconnect) as error:
                while True:
                    ws.receive_json()
            assert error.value.code == 1008
        client.portal.call(eventually, lambda: service.task is None and service.subscribers == 0)


def test_slow_send_is_closed_without_blocking_shared_owner(harness, monkeypatch):
    app, service, poller, _ = harness
    service.send_timeout = 0.02
    from starlette.websockets import WebSocket
    original = WebSocket.send_json
    async def slow_send(self, data, *args, **kwargs):
        if data["type"] == "observation":
            await asyncio.sleep(60)
        return await original(self, data, *args, **kwargs)
    monkeypatch.setattr(WebSocket, "send_json", slow_send)
    MarketStore(service.path).ingest(observation())
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws") as ws:
            with pytest.raises(WebSocketDisconnect) as error:
                while True:
                    ws.receive_json()
            assert error.value.code == 1013
        client.portal.call(eventually, lambda: service.task is None)


def test_main_lifespan_integrates_market_without_touching_skills(tmp_path, monkeypatch):
    from backend.app.main import app
    path = tmp_path / "market.sqlite3"
    skills = tmp_path / "skills.sqlite3"
    poller = ControlledPoller()
    services = []
    def factory(application):
        service = MarketFeedService(path, poller=poller, now_provider=lambda: NOW)
        services.append(service)
        return service
    monkeypatch.setitem(app.state._state, "database_path", tmp_path / "travel.sqlite3")
    monkeypatch.setitem(app.state._state, "skills_database_path", skills)
    monkeypatch.setitem(app.state._state, "market_service_factory", factory)
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert not path.exists() and not skills.exists()
        with client.websocket_connect("/api/market/ws") as ws:
            assert ws.receive_json()["type"] == "connected"
        assert not skills.exists()
    assert not services[0].started and services[0].task is None
    assert app.state.market_service is None


def test_summary_uses_latest_candle_and_latest_receipt_independently(tmp_path):
    store = MarketStore(tmp_path / "market.sqlite3")
    latest = store.ingest(observation())
    store.ingest(observation("msft", symbol="MSFT", candle_start=NOW))
    duplicate = store.ingest(observation("dup", received_at=NOW))
    head, receipt = store.stream_summary(source="yahoo finance", symbol="AAPL", interval_seconds=60)
    assert head == latest and receipt == duplicate
    historical = store.ingest(observation("old", candle_start=NOW-timedelta(days=1)))
    head, receipt = store.stream_summary(source="yahoo finance", symbol="AAPL", interval_seconds=60)
    assert head == latest and receipt == historical


def test_default_adapter_is_used_with_controlled_http(tmp_path):
    from backend.tests.test_market_yahoo import chart
    requests = []
    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=chart())
    service = MarketFeedService(tmp_path / "market.sqlite3", now_provider=lambda: NOW,
        poll_interval=60, client_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    async def run():
        await service.start()
        await service.subscribe()
        await eventually(lambda: service.provider_status == "available")
        assert service.store.high_watermark() == 3
        await service.unsubscribe()
        await service.close()
    asyncio.run(run())
    assert len(requests) == 1


def test_new_service_after_restart_resumes_durable_cursor(tmp_path):
    path = tmp_path / "market.sqlite3"
    store = MarketStore(path)
    store.ingest(observation())
    services = []
    @asynccontextmanager
    async def lifespan(app):
        service = MarketFeedService(path, poller=ControlledPoller(), now_provider=lambda: NOW,
            client_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(
                lambda _: pytest.fail("Restart test made an external request"))))
        services.append(service)
        app.state.market_service = service
        await service.start()
        try:
            yield
        finally:
            await service.close()
    app = FastAPI(lifespan=lifespan)
    app.include_router(router)
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws") as ws:
            assert until(ws, lambda m: m["type"] == "replay_complete")["cursor"] == 1
    store.ingest(observation("b", close=103))
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws?after_sequence=1") as ws:
            status = until(ws, lambda m: m["type"] == "status")
            assert status["provider_status"] == "unknown"
            assert status["freshness"]["receipt_age_seconds"] == 5
            row = until(ws, lambda m: m["type"] == "observation")
            assert row["sequence"] == 2 and row["observation"]["observation_id"] == "b"
            assert row["revision"] == 2 and row["mode"] == "replay"
    assert len(services) == 2 and services[0] is not services[1]
    assert all(service.task is None for service in services)


def test_heartbeat_detects_committed_append_without_notification(harness):
    app, service, _, _ = harness
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws") as ws:
            until(ws, lambda m: m["type"] == "replay_complete")
            external = MarketStore(service.path).ingest(observation())
            row = until(ws, lambda m: m["type"] == "observation")
            assert row["sequence"] == external.sequence and row["mode"] == "live"


def test_replay_storage_read_failure_closes_with_sanitized_error(harness, monkeypatch):
    app, service, _, _ = harness
    def fail(*args, **kwargs):
        raise MarketStorageError("private filesystem diagnostic")
    monkeypatch.setattr(MarketStore, "stream_summary", fail)
    with TestClient(app) as client:
        with client.websocket_connect("/api/market/ws") as ws:
            assert until(ws, lambda m: m["type"] == "error") == {"type": "error", "reason": "storage_unavailable"}
            with pytest.raises(WebSocketDisconnect) as error:
                ws.receive_json()
            assert error.value.code == 1011
        client.portal.call(eventually, lambda: service.task is None)
