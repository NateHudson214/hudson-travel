"""Immutable backtest snapshots/results and bounded read-only market export."""

from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
import json
import sqlite3

from .backtest import (MAX_BARS, BacktestConfig, BacktestRequest, BacktestResult,
                       DatasetSnapshot, JournalInput, SnapshotInput, freeze_dataset, run_backtest)
from .accounting import FrozenModel, money
from .simulation_storage import DEFAULT_SIMULATION_PATH, canonical
from .storage import (APPLICATION_ID as MARKET_ID, SCHEMA_VERSION as MARKET_VERSION,
                      DEFAULT_MARKET_PATH, PROTECTED_PATHS, record)
from .simulation import Evidence


APPLICATION_ID = 1296192561
SCHEMA_VERSION = 1
DEFAULT_BACKTEST_PATH = DEFAULT_MARKET_PATH.with_name("market_backtests.sqlite3")


class BacktestStorageError(Exception):
    pass


class BacktestConflict(BacktestStorageError):
    pass


class BacktestNotFound(BacktestStorageError):
    pass


class HistoricalRun(FrozenModel):
    sequence: int
    run_id: str
    config: BacktestConfig
    snapshot: DatasetSnapshot
    snapshot_hash: str
    result: BacktestResult


def import_market_snapshot(path: Path, selection: JournalInput, config: BacktestConfig, captured_at):
    """Capture accepted heads at one source boundary without creating/writing it."""
    connection = None
    try:
        connection = sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro", uri=True, timeout=1)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        if (connection.execute("PRAGMA application_id").fetchone()[0] != MARKET_ID
                or connection.execute("PRAGMA user_version").fetchone()[0] != MARKET_VERSION):
            raise BacktestStorageError("Unsupported market journal for historical import.")
        calls = 0
        def bounded_query():
            nonlocal calls
            calls += 1
            return calls > 1000
        connection.set_progress_handler(bounded_query, 1000)
        high = connection.execute("SELECT COALESCE(MAX(sequence),0) FROM market_observations").fetchone()[0]
        through = high if selection.through_sequence is None else selection.through_sequence
        if through > high:
            raise ValueError("Requested historical boundary exceeds the market journal.")
        rows = connection.execute("""WITH heads AS (
            SELECT *,ROW_NUMBER() OVER (PARTITION BY candle_id ORDER BY sequence DESC) AS rank
            FROM market_observations WHERE sequence<=? AND outcome='accepted'
            AND json_extract(payload,'$.source')=? AND json_extract(payload,'$.symbol')=?
            AND json_extract(payload,'$.interval_seconds')=?)
            SELECT sequence,observation_id,candle_id,outcome,revision,
                   substr(payload,1,8193) AS payload,length(CAST(payload AS BLOB)) AS payload_bytes
            FROM heads WHERE rank=1
            AND (? IS NULL OR julianday(json_extract(payload,'$.candle_start'))>=julianday(?))
            AND (? IS NULL OR julianday(json_extract(payload,'$.candle_start'))<=julianday(?))
            LIMIT ?""",(through,config.source,config.symbol,config.interval_seconds,
                        selection.start.isoformat() if selection.start else None,
                        (selection.start-timedelta(seconds=1)).isoformat() if selection.start else None,
                        selection.end.isoformat() if selection.end else None,
                        (selection.end+timedelta(seconds=1)).isoformat() if selection.end else None,MAX_BARS+4)).fetchall()
        if len(rows) >= MAX_BARS+4:
            raise ValueError("Historical selection exceeds the candle limit; narrow its range.")
        if not rows:
            raise ValueError("No accepted market heads in the requested scope/range.")
        if any(row['payload_bytes']>8192 for row in rows):
            raise ValueError("Historical source candle exceeds its byte limit.")
        for row in rows:
            payload=json.loads(row['payload'])
            for field in ('open','high','low','close'): money(payload[field])
        items=tuple(Evidence.from_record(record(row)) for row in rows)
        # SQL range pruning is deliberately padded. Aware datetime comparisons
        # enforce exact containment rather than SQLite's floating date arithmetic.
        items=tuple(item for item in items if
                    (selection.start is None or item.observation.candle_start>=selection.start) and
                    (selection.end is None or item.observation.candle_end<=selection.end))
        data = SnapshotInput(provenance="submitted_historical", start=selection.start,end=selection.end,
                             through_sequence=through, candles=items)
        return freeze_dataset(data,config,captured_at,provenance="local_market_journal")
    except sqlite3.Error as error:
        raise BacktestStorageError("Market snapshot unavailable or query budget exceeded.") from error
    finally:
        if connection is not None:
            connection.close()


class BacktestStore:
    def __init__(self, path: Path, *, protected_paths=()):
        self.path = Path(path)
        for protected in (*PROTECTED_PATHS,DEFAULT_MARKET_PATH,DEFAULT_SIMULATION_PATH,*map(Path,protected_paths)):
            if self.path.resolve() == protected.resolve() or (
                    self.path.exists() and protected.exists() and self.path.samefile(protected)):
                raise BacktestStorageError("Backtests must not open an existing application database.")
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            tables={r[0] for r in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            app_id=connection.execute("PRAGMA application_id").fetchone()[0]
            version=connection.execute("PRAGMA user_version").fetchone()[0]
            if not tables and not app_id and not version:
                connection.execute("""CREATE TABLE backtest_runs (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT NOT NULL UNIQUE,
                    request TEXT NOT NULL,config TEXT NOT NULL,snapshot TEXT NOT NULL,
                    snapshot_hash TEXT NOT NULL,result TEXT NOT NULL)""")
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            elif app_id!=APPLICATION_ID or version!=SCHEMA_VERSION or tables!={"backtest_runs"}:
                raise BacktestStorageError("Refusing an unrelated or unsupported backtest database.")

    @contextmanager
    def _connection(self):
        connection=None
        try:
            connection=sqlite3.connect(self.path,timeout=5)
            connection.row_factory=sqlite3.Row
            with connection:
                yield connection
        except sqlite3.Error as error:
            raise BacktestStorageError("Backtest database operation failed.") from error
        finally:
            if connection is not None:
                connection.close()

    @staticmethod
    def _run(row):
        snapshot=DatasetSnapshot.model_validate_json(row['snapshot'])
        if snapshot.content_hash!=row['snapshot_hash']:
            raise BacktestStorageError("Saved historical snapshot hash does not match.")
        return HistoricalRun(sequence=row['sequence'],run_id=row['run_id'],
            config=BacktestConfig.model_validate_json(row['config']),snapshot=snapshot,
            snapshot_hash=row['snapshot_hash'],result=BacktestResult.model_validate_json(row['result']))

    def get(self, run_id):
        with self._connection() as connection:
            row=connection.execute('SELECT * FROM backtest_runs WHERE run_id=?',(run_id,)).fetchone()
            if row is None: raise BacktestNotFound("Unknown backtest run.")
            return self._run(row)

    def existing(self, request: BacktestRequest):
        with self._connection() as connection:
            row=connection.execute('SELECT * FROM backtest_runs WHERE run_id=?',(request.run_id,)).fetchone()
            if row is None: return None
            if row['request']!=canonical(request):
                raise BacktestConflict("Run identity already has different backtest inputs.")
            return self._run(row)

    def create(self, request: BacktestRequest, captured_at, *, market_path: Path | None=None):
        existing=self.existing(request)
        if existing is not None: return existing
        if isinstance(request.data,JournalInput):
            if market_path is None: raise BacktestStorageError("Market snapshot path is not configured.")
            snapshot=import_market_snapshot(market_path,request.data,request.config,captured_at)
        else:
            snapshot=freeze_dataset(request.data,request.config,captured_at)
        # CPU work happens before the short write transaction. Incomplete work is
        # never saved; a restart safely recomputes it under the same request ID.
        if len(canonical(snapshot).encode())>8388608:
            raise ValueError("Frozen dataset exceeds 8 MiB.")
        result=run_backtest(request.run_id,request.config,snapshot)
        if len(canonical(result).encode())>16777216:
            raise ValueError("Historical result exceeds 16 MiB.")
        with self._connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row=connection.execute('SELECT * FROM backtest_runs WHERE run_id=?',(request.run_id,)).fetchone()
            if row is not None:
                if row['request']!=canonical(request):
                    raise BacktestConflict("Run identity already has different backtest inputs.")
                return self._run(row)
            connection.execute('INSERT INTO backtest_runs(run_id,request,config,snapshot,snapshot_hash,result) VALUES (?,?,?,?,?,?)',
                (request.run_id,canonical(request),canonical(request.config),canonical(snapshot),snapshot.content_hash,canonical(result)))
            row=connection.execute('SELECT * FROM backtest_runs WHERE run_id=?',(request.run_id,)).fetchone()
            return self._run(row)

    def list(self, *, after_sequence=0, limit=50):
        if type(after_sequence) is not int or after_sequence<0 or type(limit) is not int or not 1<=limit<=100:
            raise ValueError("Invalid backtest list page.")
        with self._connection() as connection:
            rows=connection.execute("""SELECT sequence,run_id,snapshot_hash,
                json_extract(config,'$.mode') AS mode,json_extract(config,'$.symbol') AS symbol,
                json_extract(result,'$.stats') AS stats FROM backtest_runs
                WHERE sequence>? ORDER BY sequence LIMIT ?""",(after_sequence,limit)).fetchall()
            return tuple({'sequence':row['sequence'],'run_id':row['run_id'],
                          'snapshot_hash':row['snapshot_hash'],'mode':row['mode'],
                          'symbol':row['symbol'],'stats':json.loads(row['stats'])} for row in rows)

    def replay(self, run_id):
        run=self.get(run_id)
        result=run_backtest(run.run_id,run.config,run.snapshot)
        if canonical(result)!=canonical(run.result):
            raise BacktestStorageError("Backtest replay differs from saved results.")
        return run
