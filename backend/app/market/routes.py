"""Durable replay-to-live WebSocket transport; no in-memory observation queues."""

import asyncio
from contextlib import suppress

import anyio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from .storage import MarketStorageError
from .service import CursorAhead


router = APIRouter(prefix="/api/market", tags=["market"])
PAGE_SIZE = 250


async def send(websocket, service, message):
    await asyncio.wait_for(websocket.send_json(message), timeout=service.send_timeout)


async def close(websocket, service, *, code, reason=""):
    await asyncio.wait_for(websocket.close(code=code, reason=reason),
                           timeout=service.send_timeout if service else 1.0)


async def stream(websocket, service, cursor, watermark):
    store = service.store
    async def drain(through, mode):
        nonlocal cursor
        while cursor < through:
            page = store.replay(after_sequence=cursor, through_sequence=through, limit=PAGE_SIZE)
            if not page:
                raise MarketStorageError("Market replay cursor has a gap.")
            for row in page:
                observation = row.observation
                if (observation.symbol == service.symbol and observation.source == "yahoo finance"
                    and observation.interval_seconds == 60):
                    await send(websocket, service, {
                        "type": "observation", "mode": mode, "sequence": row.sequence,
                        "candle_id": observation.candle_id, "revision": row.revision,
                        "outcome": row.outcome, "observation": observation.model_dump(mode="json"),
                    })
                cursor = row.sequence
            await asyncio.sleep(0)

    await send(websocket, service, {"type": "connected", "protocol_version": 1,
        "connection_status": "connected", "symbol": service.symbol,
        "after_sequence": cursor, "replay_through": watermark})
    await send(websocket, service, service.status())
    await drain(watermark, "replay")
    await send(websocket, service, {"type": "replay_complete", "cursor": cursor})
    while service.started:
        generation = service.generation
        through = store.high_watermark()
        if through > cursor:
            await drain(through, "live")
            # Cursor spans filtered rows too; persist only after preceding frames are applied.
            await send(websocket, service, {"type": "checkpoint", "cursor": cursor})
        await send(websocket, service, service.status())
        await service.wait_for_change(generation)
    await close(websocket, service, code=1001, reason="Market service stopped")


async def watch_disconnect(websocket, service):
    while True:
        message = await websocket.receive()
        if message["type"] == "websocket.disconnect":
            return
        # This is a receive-only observation subscription; no client commands.
        await close(websocket, service, code=1008, reason="Client commands are not supported")
        return


@router.websocket("/ws")
async def market_socket(websocket: WebSocket):
    await websocket.accept()
    service = getattr(websocket.app.state, "market_service", None)
    if service is None or not service.started:
        with suppress(WebSocketDisconnect, OSError, RuntimeError):
            await asyncio.wait_for(websocket.send_json(
                {"type": "error", "reason": "service_unavailable"}), timeout=1.0)
            await close(websocket, service, code=1013)
        return
    raw = websocket.query_params.get("after_sequence", "0")
    if not raw.isascii() or not raw.isdigit() or len(raw) > 19:
        with suppress(WebSocketDisconnect, OSError, RuntimeError):
            await send(websocket, service, {"type": "error", "reason": "invalid_cursor"})
            await close(websocket, service, code=1008)
        return
    cursor = int(raw)
    subscribed = False
    tasks = []
    try:
        # Validate against durable history before starting any provider request.
        watermark = await service.subscribe(after_sequence=cursor)
        subscribed = True
        tasks = [asyncio.create_task(stream(websocket, service, cursor, watermark)),
                 asyncio.create_task(watch_disconnect(websocket, service))]
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    except CursorAhead as error:
        with suppress(WebSocketDisconnect, OSError, RuntimeError):
            await send(websocket, service, {"type": "error", "reason": "cursor_ahead",
                                            "high_watermark": error.watermark})
            await close(websocket, service, code=1008)
    except TimeoutError:
        with suppress(WebSocketDisconnect, OSError, RuntimeError):
            await close(websocket, service, code=1013, reason="Slow client; reconnect using saved cursor")
    except (WebSocketDisconnect, OSError):
        pass
    except MarketStorageError:
        with suppress(WebSocketDisconnect, OSError, RuntimeError, TimeoutError):
            await send(websocket, service, {"type": "error", "reason": "storage_unavailable"})
            await close(websocket, service, code=1011)
    finally:
        # ASGI servers/test clients may cancel the request while disconnect cleanup
        # is awaiting. Shield the bounded cleanup so shared ownership is released.
        with anyio.CancelScope(shield=True):
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            if subscribed:
                await service.unsubscribe()
