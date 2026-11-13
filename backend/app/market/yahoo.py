"""One-shot Yahoo chart ingestion with injectable HTTP; no scheduler or routes."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import re
from typing import Literal
from uuid import uuid4

import httpx
from pydantic import ValidationError

from .contracts import MarketObservation
from .storage import MarketStore, ObservationRecord


CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
TIMEOUT_SECONDS = 10.0
MAX_RESPONSE_BYTES = 2_000_000
MAX_CANDLES = 2000
INTERVAL_SECONDS = 60


class UnavailableFeed(Exception):
    """Sanitized provider failure, safe for a future feed-status display."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class ChartBatch:
    observations: tuple[MarketObservation, ...]
    skipped_rows: int


@dataclass(frozen=True)
class FeedResult:
    status: Literal["available", "degraded", "unavailable"]
    reason: str | None
    checked_at: datetime
    records: tuple[ObservationRecord, ...] = ()
    skipped_rows: int = 0
    source: str = "yahoo finance"
    timeliness: str = "unknown"


def normalize_symbol(value: str) -> str:
    symbol = value.strip().upper()
    if not re.fullmatch(r"[A-Z0-9^][A-Z0-9.^=_-]{0,31}", symbol):
        raise ValueError("Use a Yahoo ticker of at most 32 supported characters.")
    return symbol


def _timestamp(value) -> datetime:
    if type(value) is not int or value < 0:
        raise ValueError("Invalid Unix timestamp.")
    return datetime.fromtimestamp(value, timezone.utc)


def parse_chart(payload, *, symbol: str, received_at: datetime, receipt_id: str) -> ChartBatch:
    """Parse first, then persist; unavailable metadata stays explicitly unknown."""
    symbol = normalize_symbol(symbol)
    if received_at.tzinfo is None or received_at.utcoffset() is None:
        raise ValueError("Receipt time must include a timezone.")
    if not isinstance(receipt_id, str) or not receipt_id.strip():
        raise ValueError("Receipt identity must not be blank.")
    try:
        chart = payload["chart"]
        if chart.get("error") is not None:
            raise UnavailableFeed("provider_error")
        results = chart["result"]
        if not results:
            raise UnavailableFeed("no_data")
        if not isinstance(results, list) or len(results) != 1:
            raise ValueError("Expected one chart result.")
        result = results[0]
        meta = result["meta"]
        if meta["symbol"].upper() != symbol or meta["dataGranularity"] != "1m":
            raise ValueError("Unexpected symbol or interval.")
        if meta["instrumentType"] not in {"EQUITY", "ETF"}:
            raise UnavailableFeed("unsupported_instrument")
        timestamps = result.get("timestamp")
        if timestamps is None or timestamps == []:
            raise UnavailableFeed("no_data")
        if not isinstance(timestamps, list) or len(timestamps) > MAX_CANDLES:
            raise ValueError("Invalid chart length.")
        starts = [_timestamp(value) for value in timestamps]
        if len(set(starts)) != len(starts):
            raise ValueError("Ambiguous duplicate candle timestamp.")
        quotes = result["indicators"]["quote"]
        if not isinstance(quotes, list) or len(quotes) != 1:
            raise ValueError("Expected one quote array.")
        arrays = {field: quotes[0][field] for field in ("open", "high", "low", "close", "volume")}
        if any(not isinstance(values, list) or len(values) != len(starts) for values in arrays.values()):
            raise ValueError("Chart arrays must align exactly.")
    except (KeyError, TypeError, AttributeError, ValueError, OverflowError, OSError):
        raise UnavailableFeed("malformed_response") from None

    valid = []
    skipped = 0
    for index, start in enumerate(starts):
        values = {field: array[index] for field, array in arrays.items()}
        if any(value is None for value in values.values()):
            skipped += 1
            continue
        try:
            # Never coerce numeric strings or booleans into provider prices.
            if any(isinstance(values[field], bool) or not isinstance(values[field], (int, float, Decimal))
                   for field in ("open", "high", "low", "close")):
                raise ValueError("Invalid provider price.")
            if start > received_at:
                raise ValueError("Future candle timestamp.")
            identity = hashlib.sha256(json.dumps([receipt_id, symbol, timestamps[index]],
                                                separators=(",", ":")).encode()).hexdigest()
            valid.append(MarketObservation(
                observation_id=identity, source="yahoo finance", symbol=symbol,
                interval_seconds=INTERVAL_SECONDS, candle_start=start,
                source_time=None, received_at=received_at, complete=False,
                completion_basis="unknown", **values))
        except (ValidationError, ValueError):
            skipped += 1
    if not valid:
        raise UnavailableFeed("no_usable_candles")

    # Use actual validated later timestamps, never the receipt clock, to infer closure.
    ordered = sorted(item.candle_start for item in valid)
    next_start = {start: successor for start, successor in zip(ordered, ordered[1:])}
    observations = []
    for item in valid:
        successor = next_start.get(item.candle_start)
        if successor is not None and successor >= item.candle_end:
            data = item.model_dump() | {"complete": True, "completion_basis": "successor_observed",
                                        "completion_evidence_time": successor}
            item = MarketObservation.model_validate(data)
        observations.append(item)
    return ChartBatch(tuple(observations), skipped)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _reject_constant(value):
    raise ValueError("Non-finite JSON number.")


async def ingest_yahoo_once(
    symbol: str, store: MarketStore, *, client: httpx.AsyncClient | None = None,
    now_provider: Callable[[], datetime] = _utc_now,
    receipt_id_provider: Callable[[], str] = lambda: str(uuid4()),
) -> FeedResult:
    """Fetch one 1-day/1-minute equity/ETF snapshot; no automatic retry or fallback."""
    symbol = normalize_symbol(symbol)
    owns_client = client is None
    http_client = client if client is not None else httpx.AsyncClient(follow_redirects=False)
    try:
        try:
            # Explicit streaming caps the body rather than trusting Content-Length.
            async with http_client.stream(
                "GET", CHART_URL + symbol,
                params={"range": "1d", "interval": "1m", "includePrePost": "false"},
                headers={"Accept": "application/json", "User-Agent": "HudsonCourseworkMarket/1.0"},
                timeout=TIMEOUT_SECONDS, follow_redirects=False,
            ) as response:
                if response.status_code == 429:
                    raise UnavailableFeed("rate_limited")
                if response.status_code in {401, 403}:
                    raise UnavailableFeed("access_denied")
                if response.status_code != 200:
                    raise UnavailableFeed("http_error")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_RESPONSE_BYTES:
                        raise UnavailableFeed("response_too_large")
            received_at = now_provider()
            try:
                payload = json.loads(body, parse_float=Decimal, parse_constant=_reject_constant)
            except (ValueError, UnicodeError):
                raise UnavailableFeed("malformed_response") from None
            batch = parse_chart(payload, symbol=symbol, received_at=received_at,
                                receipt_id=receipt_id_provider())
        except httpx.TimeoutException:
            return FeedResult("unavailable", "timeout", now_provider())
        except httpx.HTTPError:
            return FeedResult("unavailable", "network_error", now_provider())
        except UnavailableFeed as error:
            return FeedResult("unavailable", error.reason, now_provider())
    finally:
        if owns_client:
            await http_client.aclose()
    # Storage failure is deliberately not mislabeled as provider unavailability.
    records = tuple(store.ingest_many(list(batch.observations)))
    return FeedResult("degraded" if batch.skipped_rows else "available",
                      "skipped_invalid_rows" if batch.skipped_rows else None,
                      received_at, records, batch.skipped_rows)
