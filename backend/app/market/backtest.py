"""Pure retrospective bar simulation; no provider, clock, storage or live owner."""

from datetime import datetime
from fractions import Fraction
from hashlib import sha256
import json
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from .accounting import (AccountingError, Balance, FrozenModel, Money, Valuation,
                         exact, execute, execution_price, money, value_account)
from .indicators import SMAConfig, SMAEngine, decimal_sma
from .simulation import Evidence, Name, SimulationConfig, Time, identifier
from .storage import ObservationRecord


MAX_BARS = 1000
ALGORITHM = "historical-sma-v1"


class BacktestConfig(SimulationConfig):
    mode: Literal["historical_bar"] = "historical_bar"
    execution_policy: Literal["next-observed-completed-open-v1"] = "next-observed-completed-open-v1"
    algorithm_version: Literal["historical-sma-v1"] = ALGORITHM
    fast: Annotated[int, Field(strict=True, ge=1, le=MAX_BARS)] = 5
    slow: Annotated[int, Field(strict=True, ge=2, le=MAX_BARS)] = 20


class Selection(FrozenModel):
    start: Time | None = None
    end: Time | None = None

    @model_validator(mode="after")
    def range_order(self):
        if self.start is not None and self.end is not None and self.start >= self.end:
            raise ValueError("Dataset range must have start < end.")
        return self


class SnapshotInput(Selection):
    kind: Literal["snapshot"] = "snapshot"
    provenance: Literal["controlled", "submitted_historical"]
    candles: Annotated[tuple[Evidence, ...], Field(min_length=1, max_length=MAX_BARS)]
    through_sequence: Annotated[int, Field(strict=True, ge=0)] | None = None

    @field_validator("candles", mode="before")
    @classmethod
    def bounded_raw_prices(cls, value):
        # Guard exponent/digit size BEFORE the existing observation contract
        # expands decimal strings to canonical fixed-point form.
        if not isinstance(value, (tuple, list)) or not 1 <= len(value) <= MAX_BARS:
            raise ValueError("A bounded candle snapshot is required.")
        for item in value:
            if isinstance(item, dict) and isinstance(item.get("observation"), dict):
                for field in ("open", "high", "low", "close"):
                    money(item["observation"].get(field))
        return value


class JournalInput(Selection):
    kind: Literal["market_journal"] = "market_journal"
    through_sequence: Annotated[int, Field(strict=True, ge=0, le=9223372036854775807)] | None = None


class BacktestRequest(FrozenModel):
    run_id: Name
    config: BacktestConfig
    data: Annotated[SnapshotInput | JournalInput, Field(discriminator="kind")]


class DatasetSnapshot(FrozenModel):
    provenance: Literal["controlled", "submitted_historical", "local_market_journal"]
    label: str
    captured_at: Time
    source: str
    symbol: str
    interval_seconds: int
    start: Time
    end: Time
    through_sequence: int | None
    candles: Annotated[tuple[Evidence, ...], Field(min_length=1, max_length=MAX_BARS)]

    @property
    def content_hash(self):
        # Capturing the same immutable content at another time does not change it.
        payload = self.model_dump(mode="json", exclude={"captured_at"})
        return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def freeze_dataset(data: SnapshotInput, config: BacktestConfig, captured_at: datetime,
                   *, provenance=None) -> DatasetSnapshot:
    candles = sorted(data.candles, key=lambda item: item.observation.candle_start)
    identities = set()
    sequences = set()
    observation_ids = set()
    selected = []
    for item in candles:
        observation = item.observation
        for price in (observation.open, observation.high, observation.low, observation.close):
            money(price)
        if len(observation.canonical_json().encode()) > 8192:
            raise ValueError("Historical candle payload exceeds its byte limit.")
        if (observation.source, observation.symbol, observation.interval_seconds) != (
                config.source, config.symbol, config.interval_seconds):
            raise ValueError("Dataset source/symbol/interval must match the run.")
        if observation.candle_id in identities:
            raise ValueError("A snapshot requires one accepted head per candle identity.")
        identities.add(observation.candle_id)
        if item.sequence in sequences or observation.observation_id in observation_ids:
            raise ValueError("Snapshot head sequences and observation IDs must be unique.")
        sequences.add(item.sequence)
        observation_ids.add(observation.observation_id)
        if data.through_sequence is not None and item.sequence > data.through_sequence:
            raise ValueError("Snapshot evidence exceeds its supplied journal boundary.")
        if ((data.start is None or observation.candle_start >= data.start)
                and (data.end is None or observation.candle_end <= data.end)):
            selected.append(item)
    if not selected:
        raise ValueError("No candles are fully contained in the selected range.")
    for previous, current in zip(selected, selected[1:]):
        if previous.observation.candle_end > current.observation.candle_start:
            raise ValueError("Overlapping candle intervals are unsupported.")
    return DatasetSnapshot(provenance=provenance or data.provenance, label=config.dataset_identity,
        captured_at=captured_at, source=config.source, symbol=config.symbol,
        interval_seconds=config.interval_seconds, start=data.start or selected[0].observation.candle_start,
        end=data.end or selected[-1].observation.candle_end,
        through_sequence=data.through_sequence, candles=tuple(selected))


class HistoricalOrder(FrozenModel):
    order_id: Name
    signal_id: Name
    side: Literal["buy", "sell"]
    quantity: Literal[1] = 1
    status: Literal["pending", "filled", "rejected"] = "pending"
    reason: str = "crossover"
    decision_at: Time
    decision_bar: int
    frontier: Evidence


class HistoricalFill(FrozenModel):
    fill_id: Name
    order_id: Name
    side: Literal["buy", "sell"]
    quantity: Literal[1] = 1
    modeled_at: Time
    bar_index: int
    evidence: Evidence
    reference_open: Money
    execution_price: Money
    fee: Money
    realized_change: Money


class ClosedTrade(FrozenModel):
    entry_fill_id: Name
    exit_fill_id: Name
    quantity: Literal[1] = 1
    entry_price: Money
    exit_price: Money
    entry_fee: Money
    exit_fee: Money
    realized_pnl: Money


class HistoricalDecision(FrozenModel):
    signal_id: Name
    bar_index: int
    modeled_at: Time
    frontier: Evidence
    fast_exact: str | None
    slow_exact: str | None
    crossover: Literal["bullish", "bearish"] | None
    reason: str
    order_id: Name | None


class EquityPoint(FrozenModel):
    bar_index: int
    modeled_at: Time
    balance: Balance
    valuation: Valuation


class BacktestStats(FrozenModel):
    starting_cash: Money
    ending_cash: Money
    ending_quantity: int
    ending_cost_basis: Money
    ending_equity: Money
    realized_pnl: Money
    unrealized_pnl: Money
    total_pnl: Money
    return_percent: str
    return_exact: str
    max_drawdown_percent: str
    max_drawdown_exact: str
    win_rate_percent: str | None
    filled_orders: int
    closed_trades: int
    pending_orders: int
    rejected_orders: int


class BacktestResult(FrozenModel):
    processed_bars: int
    final_balance: Balance
    stats: BacktestStats
    orders: tuple[HistoricalOrder, ...]
    fills: tuple[HistoricalFill, ...]
    trades: tuple[ClosedTrade, ...]
    decisions: tuple[HistoricalDecision, ...]
    equity: tuple[EquityPoint, ...]


class BacktestEngine:
    """Prefix-only stepping: opening execution precedes close/indicator access."""

    def __init__(self, run_id: str, config: BacktestConfig, start: datetime):
        self.run_id, self.config = run_id, config
        self.balance = Balance(cash=config.starting_cash)
        self.indicator = SMAEngine(SMAConfig(config.fast, config.slow))
        self.orders, self.fills, self.trades, self.decisions = [], [], [], []
        self.equity = [EquityPoint(bar_index=0, modeled_at=start, balance=self.balance,
                                  valuation=value_account(self.balance))]
        self.previous = None
        self.entry = None
        self.peak = Fraction(config.starting_cash)
        self.drawdown = Fraction(0)

    def _opening(self, item, index):
        pending = next((order for order in self.orders if order.status == "pending"), None)
        if pending is None:
            return
        # This routine uses opening price/label only; no current high/low/close.
        reference = item.observation.open
        reason = None
        if reference <= 0:
            reason = "nonpositive_open"
        else:
            price = execution_price(reference, pending.side, self.config.slippage_bps)
            try:
                balance = execute(self.balance, pending.side, price, self.config.fee)
            except AccountingError as error:
                reason = str(error)
        if reason:
            updated = HistoricalOrder(**(dict(pending) | {"status":"rejected", "reason":reason}))
        else:
            fill = HistoricalFill(fill_id=identifier("fill", pending.order_id), order_id=pending.order_id,
                side=pending.side, modeled_at=item.observation.candle_start, bar_index=index,
                evidence=item, reference_open=reference, execution_price=price, fee=self.config.fee,
                realized_change=exact(Fraction(balance.realized)-Fraction(self.balance.realized)))
            self.fills.append(fill)
            if pending.side == "buy":
                self.entry = fill
            else:
                self.trades.append(ClosedTrade(entry_fill_id=self.entry.fill_id, exit_fill_id=fill.fill_id,
                    entry_price=self.entry.execution_price, exit_price=fill.execution_price,
                    entry_fee=self.entry.fee, exit_fee=fill.fee, realized_pnl=fill.realized_change))
                self.entry = None
            self.balance = balance
            updated = HistoricalOrder(**(dict(pending) | {"status":"filled"}))
        self.orders = [updated if order.order_id == updated.order_id else order for order in self.orders]

    def step(self, item: Evidence):
        observation = item.observation
        if not observation.complete:
            raise ValueError("Step accepts completed snapshot candles only.")
        if (observation.source, observation.symbol, observation.interval_seconds) != (
                self.config.source, self.config.symbol, self.config.interval_seconds):
            raise ValueError("Historical candle scope mismatch.")
        if self.previous is not None and observation.candle_start < self.previous.observation.candle_end:
            raise ValueError("Historical steps must be chronological and non-overlapping.")
        index = len(self.decisions)+1
        if index > MAX_BARS:
            raise ValueError("Historical run exceeds its bar limit.")
        self._opening(item, index)
        # A private computational sequence/revision projects already frozen heads.
        # Original journal identities/revisions/clocks are retained in item/results.
        point = self.indicator.apply(ObservationRecord(index, observation, "accepted", 1))[-1]
        valuation = value_account(self.balance, observation.close)
        self.equity.append(EquityPoint(bar_index=index, modeled_at=observation.candle_end,
                                      balance=self.balance, valuation=valuation))
        equity = Fraction(valuation.equity)
        self.peak = max(self.peak, equity)
        self.drawdown = max(self.drawdown, (self.peak-equity)/self.peak)
        signal_id = identifier("signal", self.run_id, observation.candle_id)
        order = None
        if point.slow is None:
            reason = "indicator_warmup"
        elif point.crossover is None:
            reason = "no_crossover"
        elif point.crossover == "bullish" and self.balance.quantity:
            reason = "already_long"
        elif point.crossover == "bearish" and not self.balance.quantity:
            reason = "already_flat"
        else:
            side = "buy" if point.crossover == "bullish" else "sell"
            order = HistoricalOrder(order_id=identifier("order", signal_id, side), signal_id=signal_id,
                side=side, decision_at=observation.candle_end, decision_bar=index, frontier=item)
            self.orders.append(order)
            reason = "order_pending"
        self.decisions.append(HistoricalDecision(signal_id=signal_id, bar_index=index,
            modeled_at=observation.candle_end, frontier=item,
            fast_exact=str(point.fast) if point.fast is not None else None,
            slow_exact=str(point.slow) if point.slow is not None else None,
            crossover=point.crossover, reason=reason, order_id=order.order_id if order else None))
        self.previous = item

    def result(self):
        valuation = self.equity[-1].valuation
        change = (Fraction(valuation.equity)-Fraction(self.config.starting_cash))/Fraction(self.config.starting_cash)
        wins = sum(trade.realized_pnl > 0 for trade in self.trades)
        stats = BacktestStats(starting_cash=self.config.starting_cash, ending_cash=self.balance.cash,
            ending_quantity=self.balance.quantity, ending_cost_basis=self.balance.cost_basis,
            ending_equity=valuation.equity, realized_pnl=self.balance.realized,
            unrealized_pnl=valuation.unrealized, total_pnl=valuation.total_pnl,
            return_percent=str(decimal_sma(change*100)), return_exact=str(change),
            max_drawdown_percent=str(decimal_sma(self.drawdown*100)), max_drawdown_exact=str(self.drawdown),
            win_rate_percent=str(decimal_sma(Fraction(wins*100,len(self.trades)))) if self.trades else None,
            filled_orders=len(self.fills), closed_trades=len(self.trades),
            pending_orders=sum(o.status == "pending" for o in self.orders),
            rejected_orders=sum(o.status == "rejected" for o in self.orders))
        return BacktestResult(processed_bars=len(self.decisions), final_balance=self.balance, stats=stats,
            orders=tuple(self.orders), fills=tuple(self.fills), trades=tuple(self.trades),
            decisions=tuple(self.decisions), equity=tuple(self.equity))


def run_backtest(run_id: str, config: BacktestConfig, snapshot: DatasetSnapshot) -> BacktestResult:
    engine = BacktestEngine(run_id, config, snapshot.start)
    for item in snapshot.candles:
        if item.observation.complete:
            engine.step(item)
    return engine.result()
