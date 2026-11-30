"""Explicit synthetic workstation harness; all application stores are temporary."""
import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.scripts.market_demo import create_demo_app, synthetic_chart
from backend.app.market.backtest import BacktestRequest
from backend.app.market.backtest_routes import router as backtest_router
from backend.app.market.indicator_routes import router as indicator_router
from backend.app.market.backtest_storage import BacktestStore


def wave_chart(start):
    payload=synthetic_chart(start)
    quote=payload['chart']['result'][0]['indicators']['quote'][0]
    for index in range(30):
        value=round(100+6*math.sin(index*math.pi/6),2)
        quote['open'][index]=quote['close'][index]=value
        quote['high'][index]=value+2
        quote['low'][index]=value-2
    return payload


def create_workstation_demo(folder):
    folder=Path(folder)
    source=folder/'controlled-market.sqlite3'
    saved=folder/'controlled-backtests.sqlite3'
    app=create_demo_app(source,chart_factory=wave_chart)
    app.state.market_database_path=source
    app.state.backtest_database_path=saved
    app.state.backtest_now_provider=lambda:datetime.now(timezone.utc)
    app.include_router(backtest_router)
    app.include_router(indicator_router)
    fixture=Path(__file__).resolve().parents[2]/'evidence/assignment4-part2-step4/controlled-request.json'
    data=json.loads(fixture.read_text())
    data['run_id']='controlled-ledger'
    command=BacktestRequest.model_validate(data)
    BacktestStore(saved,protected_paths=[source]).create(command,datetime.now(timezone.utc))
    return app


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8768)
    args=parser.parse_args()
    import uvicorn
    with TemporaryDirectory(prefix='assignment42-workstation-demo-') as folder:
        print('CONTROLLED SYNTHETIC WORKSTATION — NO YAHOO OR MODEL REQUESTS',flush=True)
        uvicorn.run(create_workstation_demo(folder),host='127.0.0.1',port=args.port)


if __name__=='__main__': main()
