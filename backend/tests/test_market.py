from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import sqlite3

import pytest
from pydantic import ValidationError

from backend.app.market.contracts import MarketObservation
from backend.app.market.storage import MarketStore, MarketStorageError, ObservationConflict
from backend.app.market import storage


def observation(identity="a", **changes):
    data = dict(observation_id=identity, source="Yahoo Finance", symbol="aapl",
                interval_seconds=60, candle_start="2026-11-11T15:00:00Z",
                source_time="2026-11-11T15:00:30Z", received_at="2026-11-11T15:00:31Z",
                open="100", high="105", low="99", close="102", volume=20, complete=False)
    return MarketObservation(**(data | changes))


@pytest.fixture
def store(tmp_path):
    return MarketStore(tmp_path / "market.sqlite3")


def test_normalized_identity_and_exact_decimal_prices():
    first = observation()
    second = observation(source=" yahoo finance ", symbol=" AAPL ",
                         candle_start="2026-11-11T10:00:00-05:00", open="100.00")
    assert first.candle_id == second.candle_id
    assert first.canonical_json() == second.canonical_json()
    assert first.candle_end == datetime(2026, 11, 11, 15, 1, tzinfo=timezone.utc)
    precise = observation(close="102.123456789012345678901234567890")
    assert precise.close == Decimal("102.12345678901234567890123456789")


@pytest.mark.parametrize("changes", [
    {"source": " "}, {"symbol": " "}, {"observation_id": " "},
    {"candle_start": "2026-11-11T15:00:00"},
    {"source_time": "2026-11-11T15:00:30"}, {"received_at": "2026-11-11T15:00:31"},
    {"source_time": "2026-11-11T14:59:59Z"}, {"complete": True},
    {"volume": -1}, {"volume": 1.5}, {"volume": True}, {"interval_seconds": 0},
    {"interval_seconds": True}, {"complete": "false"}, {"open": "NaN"},
    {"close": "Infinity"}, {"low": "-1"}, {"high": "101"}, {"low": "103"},
    {"unexpected": 1},
])
def test_invalid_contract(changes):
    with pytest.raises(ValidationError):
        observation(**changes)


def test_retry_is_idempotent_and_conflicting_id_rolls_back(store):
    first = store.ingest(observation())
    assert store.ingest(observation()) == first
    with pytest.raises(ObservationConflict):
        store.ingest(observation(close="103"))
    assert store.high_watermark() == 1
    assert store.current(observation().candle_id) == first


def test_duplicate_receipt_preserved_without_new_revision(store):
    store.ingest(observation())
    duplicate = store.ingest(observation("b", received_at="2026-11-11T15:00:40Z"))
    assert (duplicate.outcome, duplicate.revision) == ("duplicate", 1)
    assert len(store.replay()) == 2
    assert store.current(observation().candle_id).observation.observation_id == "a"
    # Numeric representation does not create a spurious correction.
    assert store.ingest(observation("c", open="100.000")).outcome == "duplicate"


def test_revisions_ties_and_stale_updates(store):
    store.ingest(observation())
    correction = store.ingest(observation("b", close="103"))
    assert (correction.outcome, correction.revision) == ("accepted", 2)
    newer = store.ingest(observation("c", source_time="2026-11-11T15:00:40Z"))
    assert newer.revision == 3
    stale = store.ingest(observation("d", source_time="2026-11-11T15:00:35Z", close="104"))
    assert (stale.outcome, stale.revision) == ("stale", 3)
    assert store.current(observation().candle_id) == newer
    assert [row.observation.observation_id for row in store.replay()] == ["a", "b", "c", "d"]


def test_completion_and_corrections_cannot_reopen_candle(store):
    store.ingest(observation())
    completed = store.ingest(observation("b", complete=True, source_time="2026-11-11T15:01:00Z"))
    assert completed.revision == 2
    regression = store.ingest(observation("c", source_time="2026-11-11T15:01:10Z"))
    assert (regression.outcome, regression.revision) == ("incomplete_regression", 2)
    correction = store.ingest(observation("d", complete=True, close="103",
                                        source_time="2026-11-11T15:01:20Z"))
    assert correction.revision == 3
    assert store.current(observation().candle_id) == correction


@pytest.mark.parametrize("changes", [
    {"source": "other"}, {"symbol": "MSFT"}, {"interval_seconds": 300},
    {"candle_start": "2026-11-11T14:59:00Z"},
])
def test_identity_dimensions_and_late_historical_candles_are_independent(store, changes):
    store.ingest(observation())
    late = store.ingest(observation("b", **changes))
    assert late.revision == 1
    assert late.outcome == "accepted"
    assert store.current(late.observation.candle_id) == late
    assert store.current(observation().candle_id).observation.observation_id == "a"


def test_restart_and_paginated_replay_restore_each_prefix(store):
    store.ingest(observation())
    store.ingest(observation("b", close="103", received_at="2026-11-11T15:00:29Z"))
    store.ingest(observation("c", source_time="2026-11-11T15:00:20Z"))
    store.ingest(observation("d", symbol="MSFT"))
    restarted = MarketStore(store.path)
    watermark = restarted.high_watermark()
    restarted.ingest(observation("e", symbol="GOOG"))
    state = {}
    cursor = 0
    seen = []
    while page := restarted.replay(after_sequence=cursor, through_sequence=watermark, limit=1):
        row = page[0]
        seen.append(row)
        if row.outcome == "accepted":
            state[row.observation.candle_id] = row
        cursor = row.sequence
    assert [row.sequence for row in seen] == [1, 2, 3, 4]
    assert seen[1].observation.received_at < seen[0].observation.received_at
    assert state[observation().candle_id] == restarted.current(observation().candle_id)
    assert len(state) == 2  # GOOG was appended after this replay's upper bound.
    assert restarted.replay(through_sequence=1)[0].revision == 1


def test_concurrent_writers_serialize_and_same_id_is_idempotent(store):
    with ThreadPoolExecutor(max_workers=4) as workers:
        results = list(workers.map(lambda _: MarketStore(store.path).ingest(observation()), range(8)))
    assert len(set(row.sequence for row in results)) == 1
    with ThreadPoolExecutor(max_workers=4) as workers:
        results = list(workers.map(lambda i: store.ingest(observation(str(i), close=str(101 + i / 10))), range(4)))
    assert sorted(row.revision for row in results) == [2, 3, 4, 5]
    assert store.high_watermark() == 5


@pytest.mark.parametrize("kwargs", [{"after_sequence": -1}, {"limit": 0}, {"limit": 1001},
                                     {"through_sequence": -1}, {"after_sequence": True},
                                     {"after_sequence": 3, "through_sequence": 2}])
def test_replay_validates_bounds(store, kwargs):
    with pytest.raises(ValueError):
        store.replay(**kwargs)


def test_foreign_database_is_untouched(tmp_path):
    path = tmp_path / "travel.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE travel (value TEXT)")
        connection.execute("INSERT INTO travel VALUES ('preserve')")
    before = hashlib.sha256(path.read_bytes()).digest()
    with pytest.raises(MarketStorageError):
        MarketStore(path)
    assert hashlib.sha256(path.read_bytes()).digest() == before


def test_protected_path_and_alias_are_rejected(tmp_path, monkeypatch):
    path = tmp_path / "skills.sqlite3"
    path.touch()
    alias = tmp_path / "alias.sqlite3"
    alias.symlink_to(path)
    hardlink = tmp_path / "hard.sqlite3"
    hardlink.hardlink_to(path)
    monkeypatch.setattr(storage, "PROTECTED_PATHS", (path,))
    for candidate in (path, alias, hardlink):
        with pytest.raises(MarketStorageError):
            MarketStore(candidate)
    assert path.read_bytes() == b""


def test_future_schema_is_rejected_without_mutation(store):
    with sqlite3.connect(store.path) as connection:
        connection.execute("PRAGMA user_version=99")
    before = store.path.read_bytes()
    with pytest.raises(MarketStorageError):
        MarketStore(store.path)
    assert store.path.read_bytes() == before


def test_empty_store_and_unchecked_invalid_model(store):
    assert store.high_watermark() == 0
    assert store.replay() == []
    assert store.current("missing") is None
    invalid = observation().model_copy(update={"volume": -1})
    with pytest.raises(ValidationError):
        store.ingest(invalid)
    assert store.high_watermark() == 0
