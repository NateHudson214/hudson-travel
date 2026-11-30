"""Explicit isolated SQLite simulation journal and atomic account projection."""

from contextlib import contextmanager
from pathlib import Path
import json
import sqlite3

from .simulation import (COMMAND, SimulationConfig, SimulationState, Transition,
                         new_simulation, transition)
from .storage import DEFAULT_MARKET_PATH, PROTECTED_PATHS


APPLICATION_ID = 1297304881
SCHEMA_VERSION = 1
DEFAULT_SIMULATION_PATH = DEFAULT_MARKET_PATH.with_name("market_simulation.sqlite3")


class SimulationStorageError(Exception):
    pass


class SimulationConflict(SimulationStorageError):
    pass


def canonical(model):
    return json.dumps(model.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))


class SimulationStore:
    # An explicit path is required: import/startup never creates a database.
    def __init__(self, path: Path, *, protected_paths=()):
        self.path = Path(path)
        for protected in (*PROTECTED_PATHS, DEFAULT_MARKET_PATH, *map(Path, protected_paths)):
            if self.path.resolve() == protected.resolve() or (
                    self.path.exists() and protected.exists() and self.path.samefile(protected)):
                raise SimulationStorageError("Simulation must not open a protected database.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            tables = {r[0] for r in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            app_id = connection.execute("PRAGMA application_id").fetchone()[0]
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if not tables and not app_id and not version:
                connection.execute("""CREATE TABLE simulation_runs (
                    run_id TEXT PRIMARY KEY, initial_state TEXT NOT NULL,
                    state TEXT NOT NULL)""")
                connection.execute("""CREATE TABLE simulation_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL REFERENCES simulation_runs(run_id),
                    event_id TEXT NOT NULL, request TEXT NOT NULL,
                    result TEXT NOT NULL, effect_key TEXT,
                    UNIQUE(run_id,event_id), UNIQUE(run_id,effect_key))""")
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            elif (app_id != APPLICATION_ID or version != SCHEMA_VERSION
                  or tables != {"simulation_runs", "simulation_events"}):
                raise SimulationStorageError("Refusing an unrelated or unsupported simulation database.")

    @contextmanager
    def _connection(self):
        connection = None
        try:
            connection = sqlite3.connect(self.path, timeout=5)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys=ON")
            with connection:
                yield connection
        except sqlite3.Error as error:
            raise SimulationStorageError("Simulation database operation failed.") from error
        finally:
            if connection is not None:
                connection.close()

    def create_run(self, run_id, config: SimulationConfig, at):
        initial = new_simulation(run_id, config, at)
        payload = canonical(initial)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            prior = connection.execute("SELECT * FROM simulation_runs WHERE run_id=?", (run_id,)).fetchone()
            if prior:
                if prior["initial_state"] != payload:
                    raise SimulationConflict("Run identity already has different initial settings.")
                return SimulationState.model_validate_json(prior["state"])
            connection.execute("INSERT INTO simulation_runs VALUES (?,?,?)", (run_id, payload, payload))
        return initial

    def state(self, run_id):
        with self._connection() as connection:
            row = connection.execute("SELECT state FROM simulation_runs WHERE run_id=?", (run_id,)).fetchone()
            if row is None:
                raise SimulationStorageError("Unknown simulation run.")
            return SimulationState.model_validate_json(row["state"])

    def apply(self, run_id, command):
        command = COMMAND.validate_python(command)
        request = canonical(command)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            prior = connection.execute("SELECT * FROM simulation_events WHERE run_id=? AND event_id=?",
                                       (run_id, command.event_id)).fetchone()
            if prior:
                if prior["request"] != request:
                    raise SimulationConflict("Event identity already has a different payload.")
                # Return the original result, not the now potentially newer state.
                return Transition.model_validate_json(prior["result"])
            row = connection.execute("SELECT state FROM simulation_runs WHERE run_id=?", (run_id,)).fetchone()
            if row is None:
                raise SimulationStorageError("Unknown simulation run.")
            result = transition(SimulationState.model_validate_json(row["state"]), command)
            connection.execute("INSERT INTO simulation_events(run_id,event_id,request,result,effect_key) VALUES (?,?,?,?,?)",
                               (run_id, command.event_id, request, canonical(result), result.effect_key))
            connection.execute("UPDATE simulation_runs SET state=? WHERE run_id=?",
                               (canonical(result.state), run_id))
        return result

    def events(self, run_id, *, after_sequence=0, through_sequence=None, limit=500):
        if (type(after_sequence) is not int or after_sequence < 0
                or type(limit) is not int or not 1 <= limit <= 1000
                or (through_sequence is not None and (type(through_sequence) is not int
                                                       or through_sequence < after_sequence))):
            raise ValueError("Invalid simulation event cursor, boundary or limit.")
        with self._connection() as connection:
            rows = connection.execute("""SELECT * FROM simulation_events WHERE run_id=?
                AND sequence>? AND (? IS NULL OR sequence<=?) ORDER BY sequence LIMIT ?""",
                (run_id, after_sequence, through_sequence, through_sequence, limit)).fetchall()
            return tuple((r["sequence"], COMMAND.validate_json(r["request"]),
                          Transition.model_validate_json(r["result"])) for r in rows)

    def replay(self, run_id):
        """Read a consistent snapshot; replay explicit events without provider I/O."""
        with self._connection() as connection:
            connection.execute("BEGIN")
            run = connection.execute("SELECT * FROM simulation_runs WHERE run_id=?", (run_id,)).fetchone()
            if run is None:
                raise SimulationStorageError("Unknown simulation run.")
            state = SimulationState.model_validate_json(run["initial_state"])
            for row in connection.execute("SELECT * FROM simulation_events WHERE run_id=? ORDER BY sequence", (run_id,)):
                result = transition(state, COMMAND.validate_json(row["request"]))
                if canonical(result) != row["result"]:
                    raise SimulationStorageError("Simulation event replay differs from stored result.")
                state = result.state
            if canonical(state) != run["state"]:
                raise SimulationStorageError("Simulation replay differs from account state.")
            return state
