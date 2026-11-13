import asyncio
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
import json
import sqlite3

import httpx
import pytest
from pydantic import ValidationError

from backend.app.market.contracts import MarketObservation
from backend.app.market.storage import MarketStore, ObservationConflict, MarketStorageError
from backend.app.market.yahoo import ingest_yahoo_once, parse_chart, UnavailableFeed


NOW = datetime(2026, 11, 11, 15, 3, tzinfo=timezone.utc)
START = int(datetime(2026, 11, 11, 15, tzinfo=timezone.utc).timestamp())


def chart():
    """Synthetic Yahoo-shaped response; never claimed to be captured live data."""
    return {"chart": {"error": None, "result": [{
        "meta": {"symbol": "AAPL", "dataGranularity": "1m", "instrumentType": "EQUITY",
                 "regularMarketTime": START + 125, "regularMarketVolume": 900000},
        "timestamp": [START, START + 60, START + 120],
        "indicators": {"quote": [{"open": [100, 101, 102], "high": [105, 106, 107],
                                   "low": [99, 100, 101], "close": [102, 103, 104],
                                   "volume": [20, 30, 0]}]},
    }]}}


def result(payload):
    return payload["chart"]["result"][0]


def parse(payload=None, receipt="r1", now=NOW):
    return parse_chart(chart() if payload is None else payload, symbol=" aapl ",
                       received_at=now, receipt_id=receipt)


@pytest.fixture
def store(tmp_path):
    return MarketStore(tmp_path / "market.sqlite3")


def poll(store, handler, *, receipt="r1"):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            response = await ingest_yahoo_once(" aapl ", store, client=client,
                                               now_provider=lambda: NOW,
                                               receipt_id_provider=lambda: receipt)
            assert not client.is_closed  # caller retains ownership
            return response
    return asyncio.run(run())


def test_real_field_meanings_and_completion_inference():
    batch = parse()
    assert batch.skipped_rows == 0
    assert [o.volume for o in batch.observations] == [20, 30, 0]
    assert [o.source_time for o in batch.observations] == [None, None, None]
    assert [o.complete for o in batch.observations] == [True, True, False]
    assert batch.observations[0].completion_basis == "successor_observed"
    assert batch.observations[0].completion_evidence_time == batch.observations[1].candle_start
    assert batch.observations[-1].completion_basis == "unknown"
    # Quote-level regularMarketTime/Volume are never stamped onto individual bars.
    assert batch.observations[-1].received_at == NOW


def test_poll_query_is_bounded_and_persists_before_return(store):
    calls = []
    def handler(request):
        calls.append(request)
        assert request.url.host == "query1.finance.yahoo.com"
        assert request.url.path == "/v8/finance/chart/AAPL"
        assert dict(request.url.params) == {"range": "1d", "interval": "1m", "includePrePost": "false"}
        assert request.extensions["timeout"]["read"] == 10.0
        return httpx.Response(200, json=chart())
    feed = poll(store, handler)
    assert len(calls) == 1
    assert (feed.status, feed.reason, feed.timeliness) == ("available", None, "unknown")
    assert len(feed.records) == 3
    assert store.high_watermark() == 3
    assert store.current(feed.records[0].observation.candle_id) == feed.records[0]
    assert MarketStore(store.path).replay() == list(feed.records)


def test_retry_new_receipt_duplicate_and_corrections(store):
    original = poll(store, lambda _: httpx.Response(200, json=chart()))
    assert poll(store, lambda _: httpx.Response(200, json=chart())).records == original.records
    duplicate = poll(store, lambda _: httpx.Response(200, json=chart()), receipt="r2")
    assert all(row.outcome == "duplicate" for row in duplicate.records)
    changed = chart()
    result(changed)["indicators"]["quote"][0]["volume"][0] = 25
    revised = poll(store, lambda _: httpx.Response(200, json=changed), receipt="r3")
    assert (revised.records[0].outcome, revised.records[0].revision) == ("accepted", 2)
    assert revised.records[0].observation.volume == 25  # replacement, not 20+25
    assert len(store.replay()) == 9


@pytest.mark.parametrize("status,reason", [(429, "rate_limited"), (401, "access_denied"),
                                         (403, "access_denied"), (404, "http_error"),
                                         (503, "http_error"), (302, "http_error")])
def test_http_failures_are_unavailable_preserve_state_and_do_not_retry(store, status, reason):
    existing = store.ingest_many(list(parse().observations))
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(status, text="secret upstream details", headers={"Location": "https://elsewhere.invalid"})
    response = poll(store, handler)
    assert response.status == "unavailable" and response.reason == reason
    assert not response.records
    assert "secret" not in repr(response)
    assert len(calls) == 1
    assert store.replay() == existing


@pytest.mark.parametrize("error,reason", [(httpx.ReadTimeout, "timeout"),
                                        (httpx.ConnectError, "network_error")])
def test_transport_failure(store, error, reason):
    def handler(request):
        raise error("sensitive provider diagnostic", request=request)
    response = poll(store, handler)
    assert (response.status, response.reason) == ("unavailable", reason)
    assert store.high_watermark() == 0


@pytest.mark.parametrize("body", [b"not json", b"<html>Access denied</html>", b"{", b'\xff',
                                 b'{"chart": NaN}', b'[]'])
def test_invalid_json_response(store, body):
    response = poll(store, lambda _: httpx.Response(200, content=body))
    assert (response.status, response.reason) == ("unavailable", "malformed_response")
    assert store.high_watermark() == 0


def test_size_limit(store, monkeypatch):
    monkeypatch.setattr("backend.app.market.yahoo.MAX_RESPONSE_BYTES", 20)
    response = poll(store, lambda _: httpx.Response(200, json=chart()))
    assert response.reason == "response_too_large"
    assert store.high_watermark() == 0


@pytest.mark.parametrize("mutation,reason", [
    (lambda p: p["chart"].update(error={"description": "private upstream text"}), "provider_error"),
    (lambda p: p["chart"].update(result=None), "no_data"),
    (lambda p: result(p).update(timestamp=[]), "no_data"),
    (lambda p: result(p)["meta"].update(symbol="MSFT"), "malformed_response"),
    (lambda p: result(p)["meta"].update(dataGranularity="5m"), "malformed_response"),
    (lambda p: result(p)["meta"].update(instrumentType="CRYPTOCURRENCY"), "unsupported_instrument"),
    (lambda p: result(p)["indicators"]["quote"][0].update(volume=[1]), "malformed_response"),
    (lambda p: result(p).update(timestamp=[START, START, START + 120]), "malformed_response"),
    (lambda p: result(p).update(timestamp=[True, START + 60, START + 120]), "malformed_response"),
    (lambda p: result(p).update(timestamp=[10**30, START + 60, START + 120]), "malformed_response"),
])
def test_invalid_shapes_do_not_partially_write(store, mutation, reason):
    payload = chart()
    mutation(payload)
    response = poll(store, lambda _: httpx.Response(200, json=payload))
    assert response.status == "unavailable" and response.reason == reason
    assert store.high_watermark() == 0


@pytest.mark.parametrize("field,value", [("volume", None), ("volume", -1), ("volume", True),
                                        ("volume", 2.5), ("open", None), ("close", "103"),
                                        ("high", 1), ("low", -1), ("open", True)])
def test_partial_rows_are_skipped_and_feed_is_degraded(store, field, value):
    payload = chart()
    result(payload)["indicators"]["quote"][0][field][1] = value
    response = poll(store, lambda _: httpx.Response(200, json=payload))
    assert (response.status, response.reason, response.skipped_rows) == ("degraded", "skipped_invalid_rows", 1)
    assert len(response.records) == 2
    assert response.records[0].observation.completion_evidence_time == datetime.fromtimestamp(START+120, timezone.utc)


def test_all_missing_volume_is_unavailable_without_zero_filling(store):
    payload = chart()
    result(payload)["indicators"]["quote"][0]["volume"] = [None, None, None]
    response = poll(store, lambda _: httpx.Response(200, json=payload))
    assert response.reason == "no_usable_candles"
    assert store.high_watermark() == 0


def test_out_of_order_rows_keep_provider_order_and_correct_successor_evidence():
    payload = chart()
    result(payload)["timestamp"] = [START + 120, START, START + 60]
    batch = parse(payload)
    assert [o.complete for o in batch.observations] == [False, True, True]
    assert batch.observations[1].completion_evidence_time == datetime.fromtimestamp(START+60, timezone.utc)


def test_latest_bar_stays_provisional_even_with_old_clock_and_quote_metadata():
    batch = parse(now=datetime(2026, 11, 12, 15, tzinfo=timezone.utc))
    assert not batch.observations[-1].complete
    assert batch.observations[-1].source_time is None


def test_unknown_source_time_uses_journal_order_and_preserves_replay(store):
    first = parse().observations[-1]
    store.ingest(first)
    # No provider revision/as-of exists: preserve the later ingested correction;
    # do not pretend the candle opening timestamp can establish snapshot freshness.
    changed = first.model_copy(update={"observation_id": "correction", "volume": 50})
    accepted = store.ingest(changed)
    assert accepted.revision == 2
    assert store.current(first.candle_id) == accepted
    assert store.replay()[0].observation.source_time is None


def test_batch_storage_conflict_rolls_back_every_row(store):
    observations = list(parse().observations)
    store.ingest(observations[1])
    observations[1] = observations[1].model_copy(update={"volume": 999})
    with pytest.raises(ObservationConflict):
        store.ingest_many(observations)
    assert store.high_watermark() == 1
    assert store.current(observations[0].candle_id) is None


def test_storage_failure_is_not_mislabeled_as_unavailable(store, monkeypatch):
    def fail(_):
        raise MarketStorageError("disk failure")
    monkeypatch.setattr(store, "ingest_many", fail)
    with pytest.raises(MarketStorageError):
        poll(store, lambda _: httpx.Response(200, json=chart()))


def test_old_step2_payload_retries_and_history_stay_compatible(store):
    original = parse().observations[-1].model_copy(update={"source_time": NOW,
                                                         "completion_basis": "provider_reported"})
    store.ingest(original)
    old_payload = original.model_dump(mode="json", exclude={"completion_basis", "completion_evidence_time"})
    with sqlite3.connect(store.path) as connection:
        connection.execute("UPDATE market_observations SET payload=?", (json.dumps(old_payload),))
    assert store.ingest(original).sequence == 1
    assert store.replay()[0].observation == original


@pytest.mark.parametrize("changes", [
    {"complete": True, "completion_basis": "unknown"},
    {"complete": True, "completion_basis": "provider_reported"},
    {"complete": True, "completion_basis": "successor_observed"},
    {"complete": False, "completion_basis": "successor_observed"},
    {"completion_evidence_time": NOW},
])
def test_completion_provenance_is_validated(changes):
    data = parse().observations[-1].model_dump() | changes
    with pytest.raises(ValidationError):
        MarketObservation.model_validate(data)


@pytest.mark.parametrize("symbol", ["", "../AAPL", "AAPL?x=1", "https://elsewhere.invalid", "A"*33])
def test_invalid_symbol_never_contacts_provider(store, symbol):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(
            lambda _: pytest.fail("Invalid symbol dispatched a request"))) as client:
            with pytest.raises(ValueError):
                await ingest_yahoo_once(symbol, store, client=client)
    asyncio.run(run())


def test_decimal_prices_survive_json_decoding_exactly(store):
    body = json.dumps(chart()).replace('"open": [100,', '"open": [100.12345678901234567890123456789,')
    response = poll(store, lambda _: httpx.Response(200, content=body))
    assert response.records[0].observation.open == Decimal("100.12345678901234567890123456789")


def test_future_bar_does_not_complete_valid_latest_bar():
    payload = chart()
    result(payload)["timestamp"][-1] = START + 10000
    batch = parse(payload)
    assert batch.skipped_rows == 1
    assert not batch.observations[-1].complete
