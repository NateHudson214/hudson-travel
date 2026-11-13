"""One subscription-driven polling owner per application process."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from pathlib import Path

import httpx

from .storage import MarketStorageError, MarketStore
from .yahoo import FeedResult, ingest_yahoo_once, normalize_symbol


def utc_now():
    return datetime.now(timezone.utc)


class CursorAhead(ValueError):
    def __init__(self, watermark):
        self.watermark = watermark
        super().__init__("Cursor exceeds durable market history.")


class MarketFeedService:
    def __init__(self, path: Path, *, symbol="AAPL", poll_interval=60.0,
                 poll_timeout=20.0, heartbeat_interval=5.0, send_timeout=10.0,
                 now_provider=utc_now,
                 poller: Callable[..., Awaitable[FeedResult]] | None = None,
                 client_factory: Callable[[], httpx.AsyncClient] = httpx.AsyncClient):
        if min(poll_interval, poll_timeout, heartbeat_interval, send_timeout) <= 0:
            raise ValueError("Market intervals and deadlines must be positive.")
        self.path = Path(path)
        self.symbol = normalize_symbol(symbol)
        self.poll_interval = poll_interval
        self.poll_timeout = poll_timeout
        self.heartbeat_interval = heartbeat_interval
        self.send_timeout = send_timeout
        self.now_provider = now_provider
        self.poller = poller
        self.client_factory = client_factory
        self.store = None
        self.task = None
        self.subscribers = 0
        self.started = False
        self.generation = 0
        self.condition = asyncio.Condition()
        self.lock = asyncio.Lock()
        self.provider_status = "unknown"
        self.provider_reason = None
        self.provider_checked_at = None
        self.storage_status = "not_opened"
        self.runtime_error = None

    async def start(self):
        # Lifespan startup is deliberately lazy: no database or network activity.
        async with self.lock:
            self.started = True

    async def _notify(self):
        async with self.condition:
            self.generation += 1
            self.condition.notify_all()

    async def subscribe(self, after_sequence=0):
        async with self.lock:
            if not self.started:
                raise RuntimeError("Market service is not running.")
            if self.store is None:
                self.store = MarketStore(self.path)
                self.storage_status = "available"
            watermark = self.store.high_watermark()
            if after_sequence > watermark:
                raise CursorAhead(watermark)
            self.subscribers += 1
            if self.task is None or self.task.done():
                self.task = asyncio.create_task(self._run(), name="market-poll-owner")
            return watermark

    async def _stop_owner(self):
        if self.task is not None:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.task = None

    async def unsubscribe(self):
        async with self.lock:
            self.subscribers = max(0, self.subscribers - 1)
            if self.subscribers == 0:
                await self._stop_owner()

    async def close(self):
        async with self.lock:
            self.started = False
            await self._stop_owner()
        await self._notify()

    async def wait_for_change(self, generation):
        # The generation predicate avoids lost wakeups during replay or slow sends.
        async with self.condition:
            try:
                await asyncio.wait_for(self.condition.wait_for(
                    lambda: self.generation != generation or not self.started),
                    timeout=self.heartbeat_interval)
            except TimeoutError:
                pass

    async def _run(self):
        try:
            async with self.client_factory() as client:
                while True:
                    try:
                        if self.poller is None:
                            pending = ingest_yahoo_once(self.symbol, self.store, client=client,
                                                        now_provider=self.now_provider)
                        else:
                            pending = self.poller(self.symbol, self.store, client=client)
                        result = await asyncio.wait_for(pending, timeout=self.poll_timeout)
                        self.provider_status = result.status
                        self.provider_reason = result.reason
                        self.provider_checked_at = result.checked_at
                        self.storage_status = "available"
                        self.runtime_error = None
                    except TimeoutError:
                        self.provider_status = "unavailable"
                        self.provider_reason = "timeout"
                        self.provider_checked_at = self.now_provider()
                    except MarketStorageError:
                        self.storage_status = "unavailable"
                        self.runtime_error = "storage_unavailable"
                    except Exception:
                        # Do not leak raw exceptions or call a programming error a Yahoo outage.
                        self.provider_status = "unknown"
                        self.provider_reason = None
                        self.runtime_error = "poll_failed"
                    await self._notify()
                    # Delay after completion: slow requests never overlap or pile up.
                    await asyncio.sleep(self.poll_interval)
        except asyncio.CancelledError:
            raise
        except Exception:
            self.runtime_error = "client_failed"
            self.provider_status = "unknown"
            self.provider_reason = None
            await self._notify()

    def status(self):
        now = self.now_provider()
        latest, receipt = self.store.stream_summary(
            source="yahoo finance", symbol=self.symbol, interval_seconds=60)
        candle_start = latest.observation.candle_start if latest else None
        received_at = receipt.observation.received_at if receipt else None
        source_time = latest.observation.source_time if latest else None
        def age(value):
            return (now - value).total_seconds() if value is not None else None
        ages = {"candle_age_seconds": age(candle_start),
                "receipt_age_seconds": age(received_at),
                "provider_update_age_seconds": age(source_time)}
        def iso(value):
            return value.isoformat() if value is not None else None
        return {
            "type": "status", "connection_status": "connected",
            "source": "yahoo finance", "symbol": self.symbol,
            "lifecycle": ("stopped" if not self.started else "failed" if self.task and self.task.done()
                          else "polling" if self.task else "idle"),
            "provider_status": self.provider_status, "provider_reason": self.provider_reason,
            "provider_checked_at": iso(self.provider_checked_at),
            "storage_status": self.storage_status, "runtime_error": self.runtime_error,
            "freshness": {"timeliness": "unknown", "as_of": iso(now),
                          "latest_candle_start": iso(candle_start),
                          "last_received_at": iso(received_at),
                          "source_time": iso(source_time), **ages,
                          "clock_skew": any(value is not None and value < 0 for value in ages.values())},
        }
