"""Pure SMA projections of accepted journal prefixes; no feed, trading or I/O."""

from collections import deque
from dataclasses import dataclass
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
from typing import Iterable, Literal

from .contracts import MarketObservation
from .storage import ObservationRecord


@dataclass(frozen=True)
class SMAConfig:
    fast: int = 5
    slow: int = 20

    def __post_init__(self):
        if (type(self.fast) is not int or type(self.slow) is not int
                or not 0 < self.fast < self.slow):
            raise ValueError("SMA lengths must be integers with 0 < fast < slow.")


def decimal_sma(value: Fraction | None) -> Decimal | None:
    """34 significant digits, half-even; exact Fraction remains authoritative."""
    if value is None:
        return None
    with localcontext(Context(prec=34, rounding=ROUND_HALF_EVEN)):
        return Decimal(value.numerator) / Decimal(value.denominator)


@dataclass(frozen=True)
class IndicatorPoint:
    # Full record retains identity, candle/end/receipt/source clocks and completion.
    record: ObservationRecord
    fast: Fraction | None
    slow: Fraction | None
    comparison: Literal[-1, 0, 1] | None
    crossover: Literal["bullish", "bearish"] | None

    @property
    def fast_decimal(self) -> Decimal | None:
        return decimal_sma(self.fast)

    @property
    def slow_decimal(self) -> Decimal | None:
        return decimal_sma(self.slow)


def _point(record, fast, slow, previous_direction):
    direction = None if slow is None else (fast > slow) - (fast < slow)
    crossing = None
    if direction and previous_direction and direction != previous_direction:
        crossing = "bullish" if direction > 0 else "bearish"
    return IndicatorPoint(record, fast, slow, direction, crossing), direction or previous_direction


class _Heads:
    """Validate one complete, ordered, possibly redelivered journal prefix."""

    def __init__(self):
        self.cursor = 0
        self.scope = None
        self.heads = {}

    def apply(self, record):
        if (not isinstance(record, ObservationRecord)
                or type(record.sequence) is not int or record.sequence <= 0
                or type(record.revision) is not int or record.revision <= 0
                or record.outcome not in {"accepted", "duplicate", "stale", "incomplete_regression"}
                or not isinstance(record.observation, MarketObservation)):
            raise ValueError("Invalid indicator journal record.")
        observation = MarketObservation.model_validate(record.observation.model_dump())
        scope = (observation.source, observation.symbol, observation.interval_seconds)
        if self.scope is not None and self.scope != scope:
            raise ValueError("One source, symbol and interval are required per engine.")
        if record.sequence <= self.cursor:
            # Part 4.1 cursors make sequence redelivery a no-op. Feed ordered pages;
            # this is not a journal integrity checker or arbitrary event sorter.
            return False
        current = self.heads.get(observation.candle_id)
        if record.outcome == "accepted":
            expected = 1 if current is None else current.revision + 1
            if record.revision != expected:
                raise ValueError("Replay the prefix: accepted revision is not sequential.")
            if current and current.observation.complete and not observation.complete:
                raise ValueError("Accepted completion cannot regress.")
        elif current is None or current.revision != record.revision:
            raise ValueError("Audit outcome requires its previously accepted head.")
        self.scope = scope
        self.cursor = record.sequence
        if record.outcome != "accepted":
            return False
        self.heads[observation.candle_id] = record
        return True

    def completed(self):
        return sorted((r for r in self.heads.values() if r.observation.complete),
                      key=lambda r: r.observation.candle_start)


def calculate_smas(records: Iterable[ObservationRecord], config: SMAConfig = SMAConfig()
                   ) -> tuple[IndicatorPoint, ...]:
    """Reconstruct a journal prefix, then calculate each window independently.

    Records must be in persisted sequence order (gaps allowed for a scoped stream).
    This returns revised historical annotations, never an executable signal queue.
    """
    state = _Heads()
    for record in records:
        state.apply(record)
    completed = state.completed()
    closes = [Fraction(r.observation.close) for r in completed]
    points = []
    previous_direction = None
    for end, record in enumerate(completed, start=1):
        fast = (sum(closes[end-config.fast:end], Fraction()) / config.fast
                if end >= config.fast else None)
        slow = (sum(closes[end-config.slow:end], Fraction()) / config.slow
                if end >= config.slow else None)
        point, previous_direction = _point(record, fast, slow, previous_direction)
        points.append(point)
    return tuple(points)


class SMAEngine:
    """In-memory incremental projection. Recreate from a retained prefix to resume.

    Ordered append uses rolling sums. Corrections and late completed candles
    rebuild the projection, including the equality/last-nonzero direction state.
    No account decisions, persisted state, clock sampling or external effects.
    """

    def __init__(self, config: SMAConfig = SMAConfig()):
        self._config = config
        self._state = _Heads()
        self._reset_projection()

    @property
    def config(self):
        return self._config

    @property
    def cursor(self):
        return self._state.cursor

    @property
    def points(self) -> tuple[IndicatorPoint, ...]:
        return tuple(self._points)

    def _reset_projection(self):
        self._fast = deque()
        self._slow = deque()
        self._fast_sum = Fraction()
        self._slow_sum = Fraction()
        self._direction = None
        self._points = []

    def _append(self, record):
        close = Fraction(record.observation.close)
        self._fast.append(close)
        self._slow.append(close)
        self._fast_sum += close
        self._slow_sum += close
        if len(self._fast) > self.config.fast:
            self._fast_sum -= self._fast.popleft()
        if len(self._slow) > self.config.slow:
            self._slow_sum -= self._slow.popleft()
        fast = self._fast_sum / self.config.fast if len(self._fast) == self.config.fast else None
        slow = self._slow_sum / self.config.slow if len(self._slow) == self.config.slow else None
        point, self._direction = _point(record, fast, slow, self._direction)
        self._points.append(point)

    def apply(self, record: ObservationRecord) -> tuple[IndicatorPoint, ...]:
        if self._state.apply(record) and record.observation.complete:
            if (not self._points or record.observation.candle_start
                    > self._points[-1].record.observation.candle_start):
                self._append(record)
            else:
                self._reset_projection()
                for head in self._state.completed():
                    self._append(head)
        return self.points

    def extend(self, records: Iterable[ObservationRecord]) -> tuple[IndicatorPoint, ...]:
        """Consume ordered records; validation is per record, not an atomic batch."""
        for record in records:
            self.apply(record)
        return self.points
