"""Browser-test application. Explicit entry point; temporary stores and no outbound sockets."""
from contextlib import asynccontextmanager
from datetime import date
import argparse
import ipaddress
import json
from pathlib import Path
import socket
import signal
from tempfile import TemporaryDirectory


def block_external_connections():
    """Fail closed even if a future adapter accidentally bypasses MockTransport."""
    denied = []
    connect, connect_ex = socket.socket.connect, socket.socket.connect_ex
    getaddrinfo = socket.getaddrinfo

    def allowed(sock, address):
        if sock.family == socket.AF_UNIX:
            return True
        try:
            return ipaddress.ip_address(address[0]).is_loopback
        except (ValueError, TypeError, IndexError):
            return False

    def guarded(method):
        def call(sock, address):
            if not allowed(sock, address):
                denied.append(str(address))
                raise OSError("External connections are forbidden in controlled browser tests")
            return method(sock, address)
        return call

    def guarded_lookup(host, *args, **kwargs):
        try:
            permitted = host is None or ipaddress.ip_address(host).is_loopback
        except (ValueError, TypeError):
            permitted = False
        if not permitted:
            denied.append(str(host))
            raise OSError('External DNS is forbidden in controlled browser tests')
        return getaddrinfo(host, *args, **kwargs)

    socket.getaddrinfo = guarded_lookup
    socket.socket.connect = guarded(connect)
    socket.socket.connect_ex = guarded(connect_ex)
    return denied


def create_browser_app(folder, denied):
    # This script runs in its own process. Do not use its configured singleton in
    # a normal server or import it as the application entry point.
    from backend.app.main import app, DATA_DIRECTORY
    from backend.app.database import initialize_database
    from backend.scripts.market_workstation_demo import create_workstation_demo

    folder = Path(folder)
    demo = create_workstation_demo(folder)
    # Independent known loss: buy 100 with 1% slippage + $1 fee, then sell
    # 90 with 1% slippage - $1 fee => 101 + 1 basis, 89.1 - 1 proceeds,
    # realized -13.9 and final cash 9986.1. Prices/times are synthetic.
    from datetime import datetime, timezone
    from backend.app.market.backtest import BacktestRequest
    from backend.app.market.backtest_storage import BacktestStore
    fixture = Path(__file__).resolve().parents[2] / 'evidence/assignment4-part2-step4/controlled-request.json'
    loss = json.loads(fixture.read_text())
    loss['run_id'] = 'controlled-loss'
    loss['config'].update(dataset_identity='controlled-loss', slippage_bps='100')
    loss['data']['candles'][5]['observation'].update(open='90', low='90')
    BacktestStore(demo.state.backtest_database_path, protected_paths=[demo.state.market_database_path]).create(
        BacktestRequest.model_validate(loss), datetime.now(timezone.utc))
    initialize_database(folder / 'controlled-travel.sqlite3', DATA_DIRECTORY)
    app.state.database_path = folder / 'controlled-travel.sqlite3'
    app.state.skills_database_path = folder / 'controlled-skills.sqlite3'
    app.state.market_database_path = demo.state.market_database_path
    app.state.backtest_database_path = demo.state.backtest_database_path
    app.state.backtest_now_provider = demo.state.backtest_now_provider
    app.state.today_provider = date.today
    for key in ('geoapify_key_provider', 'openrouter_key_provider', 'openai_key_provider'):
        setattr(app.state, key, lambda: None)
    app.state.skills_live_enabled_provider = lambda: False
    # Demo control closures and real application routes share the test state.
    demo.state = app.state
    for route in demo.routes:
        if getattr(route, 'path', '').startswith('/api/market-demo/'):
            app.router.routes.append(route)

    @asynccontextmanager
    async def lifespan(application):
        async with demo.router.lifespan_context(application):
            yield

    app.router.lifespan_context = lifespan

    @app.get('/api/browser-test/status')
    async def isolation_status():
        return {'controlled': True, 'external_connection_attempts': len(denied),
                'temporary_stores': sorted(p.name for p in folder.glob('*.sqlite3'))}

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8878)
    args = parser.parse_args()
    denied = block_external_connections()
    import uvicorn
    # Uvicorn re-emits its captured signal after graceful shutdown. A no-op
    # original handler lets Python finish the TemporaryDirectory context rather
    # than exit on SIGTERM before removing the isolated stores.
    signal.signal(signal.SIGINT, lambda *_: None)
    signal.signal(signal.SIGTERM, lambda *_: None)
    with TemporaryDirectory(prefix='assignment42-browser-test-') as folder:
        print('CONTROLLED SYNTHETIC BROWSER TEST — NO PROVIDER NETWORK; TEMPORARY STORES', flush=True)
        application = create_browser_app(folder, denied)
        uvicorn.run(application, host='127.0.0.1', port=args.port)
    owner_stopped = application.state.market_service is None or application.state.market_service.task is None
    print('CONTROLLED_BROWSER_CLEANUP ' + json.dumps({
        'temporary_directory_removed': not Path(folder).exists(), 'owner_stopped': owner_stopped,
        'external_connection_attempts': len(denied)}), flush=True)
    if Path(folder).exists() or not owner_stopped:
        raise SystemExit('Controlled browser server did not clean up')
    if denied:
        raise SystemExit('Browser test attempted an external connection')


if __name__ == '__main__':
    main()
