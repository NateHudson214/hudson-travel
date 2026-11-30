"""Repeatable synthetic outage/replay demo. No Yahoo or model network access."""

import argparse
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import FastAPI, HTTPException
import httpx

from backend.app.market.routes import router
from backend.app.market.service import MarketFeedService
from backend.app.market.storage import MarketStore


def synthetic_chart(start):
    timestamps, values = [], {name: [] for name in ("open", "high", "low", "close", "volume")}
    for index in range(30):
        price = round(100 + index * .12 + (index % 3 - 1) * .4, 2)
        timestamps.append(int((start + timedelta(minutes=index)).timestamp()))
        for name, value in {"open": price, "high": round(price+1.2, 2), "low": round(price-.8, 2),
                            "close": round(price+(.6 if index % 2 == 0 else -.3), 2),
                            "volume": 100+index*40}.items():
            values[name].append(value)
    return {"chart": {"error": None, "result": [{"meta": {"symbol": "AAPL",
        "dataGranularity": "1m", "instrumentType": "EQUITY"}, "timestamp": timestamps,
        "indicators": {"quote": [values]}}]}}


def journal(store):
    result, cursor = [], 0
    through = store.high_watermark()
    while page := store.replay(after_sequence=cursor, through_sequence=through):
        result.extend(page)
        cursor = page[-1].sequence
    return result


def create_demo_app(path, *, poll_interval=2, chart_factory=None):
    state = {"mode": "available", "revised": False, "poll_requests": 0, "restart_count": 0,
             "replay_equal_after_reopen": None}
    start = datetime.now(timezone.utc).replace(second=0, microsecond=0)-timedelta(minutes=31)
    baseline = (chart_factory or synthetic_chart)(start)
    retired = []

    def controlled_http(request):
        state["poll_requests"] += 1
        if state["mode"] == "outage":
            raise httpx.ReadTimeout("Simulated coursework outage", request=request)
        import copy
        payload = copy.deepcopy(baseline)
        data = payload["chart"]["result"][0]
        if state["revised"]:
            data["indicators"]["quote"][0]["volume"][10] = 2500
            data["indicators"]["quote"][0]["volume"][29] = 3000
            data["indicators"]["quote"][0]["close"][29] = 104.2
        else:
            data["timestamp"].pop(5)
            for values in data["indicators"]["quote"][0].values():
                values.pop(5)
        return httpx.Response(200, json=payload)

    def make_service():
        return MarketFeedService(path, poll_interval=poll_interval, heartbeat_interval=1,
            client_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(controlled_http), trust_env=False))

    @asynccontextmanager
    async def lifespan(app):
        service = make_service()
        app.state.market_service = service
        await service.start()
        try:
            yield
        finally:
            await app.state.market_service.close()
            for old in retired:
                await old.close()

    app = FastAPI(title="CONTROLLED MARKET DEMO — SYNTHETIC DATA", lifespan=lifespan)
    app.include_router(router)

    @app.post("/api/market-demo/{action}")
    async def control(action: str):
        if action == "outage":
            state["mode"] = "outage"
        elif action == "recover":
            state["mode"] = "available"
        elif action == "revise":
            state["revised"] = True
        elif action == "restart":
            old = app.state.market_service
            await old.close()
            retired.append(old)
            store = MarketStore(path)
            before = journal(store)
            after = journal(MarketStore(path))
            state["replay_equal_after_reopen"] = before == after
            state["restart_count"] += 1
            app.state.market_service = make_service()
            await app.state.market_service.start()
        else:
            raise HTTPException(404, "Unknown controlled action")
        return {"controlled_demo": True, **state}

    @app.get("/api/market-demo/status")
    async def status():
        service = app.state.market_service
        store = service.store
        records = journal(store) if store else []
        heads = {}
        for row in records:
            if row.outcome == "accepted":
                heads[row.observation.candle_id] = row
        return {"controlled_demo": True, **state, "subscribers": service.subscribers,
                "owner_running": service.task is not None,
                "retired_owners_stopped": all(old.task is None for old in retired),
                "provider_status": service.provider_status, "journal_count": len(records),
                "candle_count": len(heads), "outcomes": {name: sum(row.outcome == name for row in records)
                    for name in ("accepted", "duplicate", "stale", "incomplete_regression")}}
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8767)
    args = parser.parse_args()
    import uvicorn
    with TemporaryDirectory(prefix="assignment4-controlled-demo-") as folder:
        uvicorn.run(create_demo_app(Path(folder)/"market.sqlite3"), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
