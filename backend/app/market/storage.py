"""Atomic market reconciliation and bounded, receipt-sequence replay."""

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import sqlite3
from typing import Literal

from .contracts import MarketObservation


BACKEND = Path(__file__).resolve().parents[2]
DEFAULT_MARKET_PATH = BACKEND / "instance" / "market.sqlite3"
PROTECTED_PATHS = tuple(BACKEND / "instance" / name for name in (
    "hudson_travel.sqlite3", "skills_prototype.sqlite3"))
APPLICATION_ID = 1296782385
SCHEMA_VERSION = 1
Outcome = Literal["accepted", "duplicate", "stale", "incomplete_regression"]


class MarketStorageError(Exception):
    pass


class ObservationConflict(MarketStorageError):
    """An observation ID was reused with different content."""


@dataclass(frozen=True)
class ObservationRecord:
    sequence: int
    observation: MarketObservation
    outcome: Outcome
    revision: int


def record(row) -> ObservationRecord:
    return ObservationRecord(row["sequence"], MarketObservation.model_validate_json(row["payload"]),
                             row["outcome"], row["revision"])


class MarketStore:
    def __init__(self, path: Path = DEFAULT_MARKET_PATH):
        self.path = Path(path)
        for protected in PROTECTED_PATHS:
            if self.path.resolve() == protected.resolve() or (
                self.path.exists() and protected.exists() and self.path.samefile(protected)
            ):
                raise MarketStorageError("Market storage must be separate from travel and skills.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            tables = {row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            app_id = connection.execute("PRAGMA application_id").fetchone()[0]
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if not tables and app_id == 0 and version == 0:
                connection.execute("""CREATE TABLE market_observations (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    observation_id TEXT NOT NULL UNIQUE,
                    candle_id TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    outcome TEXT NOT NULL CHECK(outcome IN
                        ('accepted','duplicate','stale','incomplete_regression')),
                    revision INTEGER NOT NULL CHECK(revision > 0))""")
                connection.execute("""CREATE TABLE market_candles (
                    candle_id TEXT PRIMARY KEY,
                    sequence INTEGER NOT NULL REFERENCES market_observations(sequence))""")
                connection.execute("CREATE INDEX market_history ON market_observations(candle_id, sequence)")
                connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            elif (app_id != APPLICATION_ID or version != SCHEMA_VERSION
                  or tables != {"market_observations", "market_candles"}):
                raise MarketStorageError("Refusing an unrelated or unsupported database.")

    @contextmanager
    def _connection(self):
        connection = None
        try:
            connection = sqlite3.connect(self.path, timeout=5)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                yield connection
        except sqlite3.Error as error:
            raise MarketStorageError("Market database operation failed.") from error
        finally:
            if connection is not None:
                connection.close()

    def ingest(self, observation: MarketObservation) -> ObservationRecord:
        return self.ingest_many([observation])[0]

    def ingest_many(self, observations: list[MarketObservation]) -> list[ObservationRecord]:
        """Commit a fully validated poll atomically, including all audit records."""
        validated = [MarketObservation.model_validate(item.model_dump()) for item in observations]
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            return [self._ingest(connection, item) for item in validated]

    def _ingest(self, connection, observation: MarketObservation) -> ObservationRecord:
        payload = observation.canonical_json()
        prior = connection.execute("SELECT * FROM market_observations WHERE observation_id=?",
                                   (observation.observation_id,)).fetchone()
        if prior is not None:
            if record(prior).observation.canonical_json() != payload:
                raise ObservationConflict("Observation ID already has different content.")
            return record(prior)
        head = connection.execute("""SELECT o.* FROM market_candles c
            JOIN market_observations o ON o.sequence=c.sequence WHERE c.candle_id=?""",
                                  (observation.candle_id,)).fetchone()
        outcome = "accepted"
        revision = 1
        if head is not None:
            current = record(head)
            revision = current.revision
            if (observation.source_time is not None
                and current.observation.source_time is not None
                and observation.source_time < current.observation.source_time):
                outcome = "stale"
            elif observation.snapshot_json() == current.observation.snapshot_json():
                outcome = "duplicate"
            elif current.observation.complete and not observation.complete:
                outcome = "incomplete_regression"
            else:
                revision += 1
        cursor = connection.execute("""INSERT INTO market_observations
            (observation_id,candle_id,payload,outcome,revision) VALUES (?,?,?,?,?)""",
            (observation.observation_id, observation.candle_id, payload, outcome, revision))
        sequence = cursor.lastrowid
        if outcome == "accepted":
            connection.execute("""INSERT INTO market_candles VALUES (?,?)
                ON CONFLICT(candle_id) DO UPDATE SET sequence=excluded.sequence""",
                (observation.candle_id, sequence))
        return ObservationRecord(sequence, observation, outcome, revision)

    def replay(self, *, after_sequence: int = 0, through_sequence: int | None = None,
               limit: int = 500) -> list[ObservationRecord]:
        if (type(after_sequence) is not int or after_sequence < 0
            or type(limit) is not int or not 1 <= limit <= 1000
            or (through_sequence is not None and
                (type(through_sequence) is not int or through_sequence < after_sequence))):
            raise ValueError("Invalid replay cursor, upper bound, or limit.")
        with self._connection() as connection:
            rows = connection.execute("""SELECT * FROM market_observations
                WHERE sequence > ? AND (? IS NULL OR sequence <= ?)
                ORDER BY sequence LIMIT ?""",
                (after_sequence, through_sequence, through_sequence, limit)).fetchall()
            return [record(row) for row in rows]

    def current(self, candle_id: str) -> ObservationRecord | None:
        with self._connection() as connection:
            row = connection.execute("""SELECT o.* FROM market_candles c
                JOIN market_observations o ON o.sequence=c.sequence WHERE c.candle_id=?""",
                                     (candle_id,)).fetchone()
            return record(row) if row else None

    def high_watermark(self) -> int:
        with self._connection() as connection:
            return connection.execute("SELECT COALESCE(MAX(sequence),0) FROM market_observations").fetchone()[0]

    def stream_summary(self, *, source: str, symbol: str, interval_seconds: int):
        """Read candle and receipt clocks separately; duplicates count as receipts."""
        where = """json_extract(o.payload,'$.source') = ?
            AND json_extract(o.payload,'$.symbol') = ?
            AND json_extract(o.payload,'$.interval_seconds') = ?"""
        parameters = (source, symbol, interval_seconds)
        with self._connection() as connection:
            # One read transaction keeps both clocks consistent with the same journal.
            connection.execute("BEGIN")
            latest = connection.execute(f"""SELECT o.* FROM market_candles c
                JOIN market_observations o ON o.sequence=c.sequence WHERE {where}
                ORDER BY julianday(json_extract(o.payload,'$.candle_start')) DESC,
                o.sequence DESC LIMIT 1""", parameters).fetchone()
            receipt = connection.execute(f"""SELECT o.* FROM market_observations o
                WHERE {where} ORDER BY o.sequence DESC LIMIT 1""", parameters).fetchone()
            return (record(latest) if latest else None, record(receipt) if receipt else None)
