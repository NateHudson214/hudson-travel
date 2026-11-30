"""Test-only isolation gates; no sockets or provider requests are dispatched."""
import socket

from fastapi.testclient import TestClient
import pytest

from backend.scripts.market_browser_test import block_external_connections, create_browser_app


@pytest.mark.parametrize('address', [('203.0.113.1', 443), ('query1.finance.yahoo.com', 443), ('::ffff:203.0.113.1', 443)])
def test_external_socket_is_denied_before_connect(monkeypatch, address):
    called = []
    monkeypatch.setattr(socket.socket, 'connect', lambda *args: called.append(args))
    monkeypatch.setattr(socket.socket, 'connect_ex', lambda *args: called.append(args))
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *args, **kwargs: called.append(args))
    # Register restoration before the guard replaces the methods.
    denied = block_external_connections()
    with socket.socket() as sock:
        with pytest.raises(OSError, match='forbidden'):
            sock.connect(address)
        with pytest.raises(OSError, match='forbidden'):
            sock.connect_ex(address)
    with pytest.raises(OSError, match='DNS is forbidden'):
        socket.getaddrinfo(address[0], address[1])
    assert len(denied) == 3
    assert called == []


def test_guard_keeps_loopback_and_unix_ipc(monkeypatch):
    called = []
    monkeypatch.setattr(socket.socket, 'connect', lambda *args: called.append(args))
    monkeypatch.setattr(socket.socket, 'connect_ex', lambda *args: called.append(args))
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *args, **kwargs: called.append(args))
    denied = block_external_connections()
    with socket.socket() as sock:
        sock.connect(('127.0.0.1', 8878))
        sock.connect_ex(('::1', 8878))
    with socket.socket(socket.AF_UNIX) as sock:
        sock.connect('/tmp/controlled-test-no-real-socket')
    socket.getaddrinfo('127.0.0.1', 8878)
    assert len(called) == 4
    assert denied == []


def test_browser_app_uses_real_routes_and_temporary_stores(monkeypatch, tmp_path):
    from backend.app.main import app
    # The launcher runs in a dedicated process; restore its singleton changes
    # when exercising its factory inside pytest.
    monkeypatch.setattr(app.state, '_state', app.state._state.copy())
    monkeypatch.setattr(app.router, 'routes', list(app.router.routes))
    monkeypatch.setattr(app.router, 'lifespan_context', app.router.lifespan_context)
    monkeypatch.setattr(app, 'middleware_stack', None)
    controlled = create_browser_app(tmp_path, [])
    with TestClient(controlled) as client:
        assert controlled.state.database_path == tmp_path / 'controlled-travel.sqlite3'
        assert controlled.state.skills_database_path == tmp_path / 'controlled-skills.sqlite3'
        assert controlled.state.market_database_path == tmp_path / 'controlled-market.sqlite3'
        assert controlled.state.backtest_database_path == tmp_path / 'controlled-backtests.sqlite3'
        assert not controlled.state.skills_live_enabled_provider()
        assert controlled.state.openai_key_provider() is None
        assert controlled.state.openrouter_key_provider() is None
        assert controlled.state.geoapify_key_provider() is None
        trips = client.get('/api/trips', params={'hotel_name': ' harbor lantern hotel '}).json()
        assert trips and all(row['hotel_name'] == 'Harbor Lantern Hotel' for row in trips)
        assert client.get('/api/skills/preferences').status_code == 200
        ledger = client.get('/api/market/backtests/controlled-ledger').json()
        assert ledger['stats']['ending_cash'] == '10008'
        assert client.post('/api/market-demo/outage').status_code == 200
        status = client.get('/api/market-demo/status').json()
        assert status['poll_requests'] == 0
        assert status['owner_running'] is False
        assert status['mode'] == 'outage'
        assert client.get('/api/browser-test/status').json()['external_connection_attempts'] == 0
    assert controlled.state.market_service.task is None


@pytest.mark.parametrize('fail', [False, True])
def test_launcher_removes_temporary_directory_on_return_or_error(monkeypatch, capsys, fail):
    import signal
    from types import SimpleNamespace
    import uvicorn
    from backend.scripts import market_browser_test as launcher

    folders, handlers = [], []
    monkeypatch.setattr(launcher, 'block_external_connections', lambda: [])
    monkeypatch.setattr(signal, 'signal', lambda kind, handler: handlers.append(kind))
    monkeypatch.setattr('sys.argv', ['market_browser_test', '--port', '8878'])

    def factory(folder, denied):
        folders.append(launcher.Path(folder))
        assert folders[-1].is_dir()
        return SimpleNamespace(state=SimpleNamespace(market_service=SimpleNamespace(task=None)))

    def serve(*args, **kwargs):
        if fail:
            raise RuntimeError('controlled startup failure')

    monkeypatch.setattr(launcher, 'create_browser_app', factory)
    monkeypatch.setattr(uvicorn, 'run', serve)
    if fail:
        with pytest.raises(RuntimeError, match='controlled startup failure'):
            launcher.main()
    else:
        launcher.main()
        assert '"temporary_directory_removed": true' in capsys.readouterr().out
    assert folders and all(not folder.exists() for folder in folders)
    assert handlers == [signal.SIGINT, signal.SIGTERM]
