"""Pure, explicit controlled simulation transitions. Never subscribes to data."""

from datetime import datetime, timezone
from hashlib import sha256
from fractions import Fraction
import json
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, TypeAdapter, field_validator, model_validator

from .accounting import (AccountingError, Balance, FrozenModel, Money, Nonnegative,
                         Positive, exact, execute, execution_price, value_account)
from .contracts import MarketObservation
from .indicators import SMAConfig, calculate_smas
from .storage import ObservationRecord


Name = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")]
Sequence = Annotated[int, Field(strict=True, ge=1)]


def utc(value):
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Simulation times must include a timezone.")
    return value.astimezone(timezone.utc)


Time = Annotated[datetime, AfterValidator(utc)]


class SimulationConfig(FrozenModel):
    strategy_version: Literal["sma-crossover-v1"] = "sma-crossover-v1"
    mode: Literal["controlled"] = "controlled"
    execution_policy: Literal["explicit-future-open-v1"] = "explicit-future-open-v1"
    source: str = Field(default="yahoo finance", min_length=1, max_length=64)
    symbol: str = Field(default="AAPL", min_length=1, max_length=64)
    interval_seconds: Annotated[int, Field(strict=True, gt=0, le=86400)] = 60
    currency: Literal["USD"] = "USD"
    fast: Annotated[int, Field(strict=True)] = 5
    slow: Annotated[int, Field(strict=True)] = 20
    starting_cash: Positive = "10000"
    fee: Nonnegative = "0"
    slippage_bps: Annotated[Nonnegative, Field(lt=10000)] = "0"
    dataset_identity: str = Field(min_length=1, max_length=256)

    @field_validator("source", "symbol")
    @classmethod
    def names(cls, value, info):
        value = value.strip()
        if not value:
            raise ValueError("Scope cannot be blank.")
        return value.lower() if info.field_name == "source" else value.upper()

    @model_validator(mode="after")
    def lengths(self):
        SMAConfig(self.fast, self.slow)
        return self


class Evidence(FrozenModel):
    sequence: Sequence
    revision: Sequence
    observation: MarketObservation

    @classmethod
    def from_record(cls, record: ObservationRecord):
        if record.outcome != "accepted":
            raise ValueError("Only accepted evidence may price or mark an account.")
        return cls(sequence=record.sequence, revision=record.revision, observation=record.observation)


class Event(FrozenModel):
    event_id: Name
    at: Time


class DecisionEvent(Event):
    type: Literal["decision"] = "decision"
    history: Annotated[tuple[ObservationRecord, ...], Field(min_length=1, max_length=10000)]
    bootstrap: Annotated[bool, Field(strict=True)] = False


class FillEvent(Event):
    type: Literal["fill"] = "fill"
    order_id: Name
    evidence: Evidence


class MarkEvent(Event):
    type: Literal["mark"] = "mark"
    evidence: Evidence


class StopEvent(Event):
    type: Literal["stop"] = "stop"
    reason: str = Field(min_length=1, max_length=256)


Command = Annotated[DecisionEvent | FillEvent | MarkEvent | StopEvent, Field(discriminator="type")]
COMMAND = TypeAdapter(Command)


class Order(FrozenModel):
    order_id: Name
    signal_id: Name
    side: Literal["buy", "sell"]
    quantity: Literal[1] = 1
    status: Literal["pending", "filled", "rejected", "cancelled"] = "pending"
    reason: str = "crossover"
    decision_at: Time
    decision_cursor: Sequence
    frontier: Evidence
    input_revisions: tuple[Evidence, ...]


class Fill(FrozenModel):
    fill_id: Name
    order_id: Name
    side: Literal["buy", "sell"]
    quantity: Literal[1] = 1
    at: Time
    evidence: Evidence
    reference_open: Positive
    execution_price: Positive
    fee: Nonnegative
    realized_change: Money


class SimulationState(FrozenModel):
    run_id: Name
    config: SimulationConfig
    created_at: Time
    last_at: Time
    balance: Balance
    cursor: Annotated[int, Field(strict=True, ge=0)] = 0
    history_count: Annotated[int, Field(strict=True, ge=0)] = 0
    history_digest: str = ""
    frontier_start: Time | None = None
    orders: tuple[Order, ...] = ()
    fills: tuple[Fill, ...] = ()
    mark: Evidence | None = None
    stopped: Annotated[bool, Field(strict=True)] = False

    @property
    def pending(self):
        return next((order for order in self.orders if order.status == "pending"), None)

    @property
    def valuation(self):
        return value_account(self.balance, self.mark.observation.close if self.mark else None)


def new_simulation(run_id: str, config: SimulationConfig, at: datetime) -> SimulationState:
    return SimulationState(run_id=run_id, config=config, created_at=at, last_at=at,
                           balance=Balance(cash=config.starting_cash))


class Transition(FrozenModel):
    state: SimulationState
    status: Literal["pending", "filled", "rejected", "ignored", "marked", "stopped"]
    reason: str
    effect_key: str | None = None


def identifier(kind, *parts):
    return kind+"_"+sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


def history_digest(history):
    return sha256(json.dumps([(r.sequence, r.revision, r.outcome, r.observation.canonical_json())
                             for r in history], separators=(",", ":")).encode()).hexdigest()


def _scope(config, observation):
    if (config.source, config.symbol, config.interval_seconds) != (
            observation.source, observation.symbol, observation.interval_seconds):
        raise ValueError("Simulation evidence scope does not match the run.")


def _change(state, **changes):
    # Unlike model_copy, reconstruction validates generated balances/state.
    return SimulationState(**(dict(state) | changes))


def _orders(state, updated):
    return tuple(updated if order.order_id == updated.order_id else order for order in state.orders)


def _decision(state, event):
    history = event.history
    sequence = 0
    for record in history:
        _scope(state.config, record.observation)
        if type(record.sequence) is not int or record.sequence <= sequence:
            raise ValueError("Decision history must be a strictly ordered journal prefix.")
        sequence = record.sequence
        if record.observation.received_at > event.at:
            raise ValueError("A decision cannot predate receipt of its inputs.")
        if record.observation.complete:
            clocks = (record.observation.candle_end, record.observation.source_time,
                      record.observation.completion_evidence_time)
            if any(clock is not None and clock > event.at for clock in clocks):
                raise ValueError("Completed evidence is not available on this decision clock.")
    known = tuple(fill.evidence for fill in state.fills) + ((state.mark,) if state.mark else ())
    by_sequence = {record.sequence: record for record in history}
    for item in known:
        record = by_sequence.get(item.sequence)
        if record is None or record.outcome != "accepted" or Evidence.from_record(record) != item:
            raise ValueError("Decision history must include previously used fill and mark evidence.")
    if len(history) < state.history_count or (state.history_count and
            history_digest(history[:state.history_count]) != state.history_digest):
        raise ValueError("Previously consumed history cannot be replaced or truncated.")
    points = calculate_smas(history, SMAConfig(state.config.fast, state.config.slow))
    point = points[-1] if points else None
    frontier = point.record.observation.candle_start if point else None
    updated = _change(state, cursor=sequence, history_count=len(history),
                      history_digest=history_digest(history),
                      frontier_start=frontier if frontier is not None else state.frontier_start)
    if event.bootstrap:
        return Transition(state=updated, status="ignored", reason="bootstrap_only")
    if frontier is None:
        return Transition(state=updated, status="ignored", reason="no_completed_candle")
    if state.frontier_start is not None and frontier <= state.frontier_start:
        return Transition(state=updated, status="ignored", reason="frontier_already_evaluated")
    if point.slow is None:
        return Transition(state=updated, status="ignored", reason="indicator_warmup")
    if point.crossover is None:
        return Transition(state=updated, status="ignored", reason="no_crossover")
    if state.pending:
        return Transition(state=updated, status="ignored", reason="order_pending")
    side = "buy" if point.crossover == "bullish" else "sell"
    if side == "buy" and state.balance.quantity:
        return Transition(state=updated, status="ignored", reason="already_long")
    if side == "sell" and not state.balance.quantity:
        return Transition(state=updated, status="ignored", reason="already_flat")
    key = identifier("decision", state.run_id, state.config.strategy_version,
                     point.record.observation.candle_id, side)
    order = Order(order_id=identifier("order", key), signal_id=event.event_id, side=side,
                  decision_at=event.at, decision_cursor=sequence,
                  frontier=Evidence.from_record(point.record),
                  input_revisions=tuple(Evidence.from_record(p.record) for p in points))
    return Transition(state=_change(updated, orders=state.orders+(order,)),
                      status="pending", reason=point.crossover, effect_key=key)


def _fill(state, event):
    order = state.pending
    if order is None or order.order_id != event.order_id:
        raise ValueError("Fill requires the matching pending order.")
    evidence = event.evidence
    observation = evidence.observation
    _scope(state.config, observation)
    if (evidence.sequence <= order.decision_cursor
            or observation.candle_start <= order.frontier.observation.candle_start
            or observation.candle_start < order.decision_at
            or observation.received_at > event.at
            or observation.candle_start > event.at):
        raise ValueError("Fill requires subsequently received eligible future-open evidence.")
    price = execution_price(observation.open, order.side, state.config.slippage_bps)
    try:
        balance = execute(state.balance, order.side, price, state.config.fee)
    except AccountingError as error:
        rejected = Order(**(dict(order) | {"status":"rejected", "reason":str(error)}))
        return Transition(state=_change(state, orders=_orders(state, rejected)),
                          status="rejected", reason=str(error))
    fill = Fill(fill_id=identifier("fill", state.run_id, order.order_id), order_id=order.order_id,
                side=order.side, at=event.at, evidence=evidence, reference_open=observation.open,
                execution_price=price, fee=state.config.fee,
                realized_change=exact(Fraction(balance.realized)-Fraction(state.balance.realized)))
    filled = Order(**(dict(order) | {"status":"filled"}))
    return Transition(state=_change(state, balance=balance, orders=_orders(state, filled),
                                   fills=state.fills+(fill,)), status="filled", reason="simulated_future_open",
                      effect_key="fill:"+order.order_id)


def transition(state: SimulationState, command: Command) -> Transition:
    """Apply one explicitly supplied controlled event; no automatic replay owner.

    Same-event retry handling belongs to SimulationStore. Pure callers must feed
    each event once. No mutable state is changed if validation/execution raises.
    """
    event = COMMAND.validate_python(command)
    if state.stopped:
        raise ValueError("The simulation is stopped; create a new run.")
    if event.at < state.last_at:
        raise ValueError("Simulation events cannot move backwards in availability time.")
    current = _change(state, last_at=event.at)
    if isinstance(event, DecisionEvent):
        return _decision(current, event)
    if isinstance(event, FillEvent):
        return _fill(current, event)
    if isinstance(event, MarkEvent):
        _scope(state.config, event.evidence.observation)
        if (event.evidence.observation.received_at > event.at
                or event.evidence.observation.candle_start > event.at):
            raise ValueError("A mark cannot predate receipt or its candle label.")
        if state.mark is not None:
            previous, latest = state.mark, event.evidence
            if latest.sequence <= previous.sequence:
                return Transition(state=current, status="ignored", reason="mark_redelivery")
            if (latest.observation.candle_start < previous.observation.candle_start
                    or (latest.observation.candle_id == previous.observation.candle_id
                        and latest.revision <= previous.revision)):
                return Transition(state=current, status="ignored", reason="older_mark")
        return Transition(state=_change(current, mark=event.evidence), status="marked", reason="last_observed_close")
    orders = current.orders
    if current.pending:
        cancelled = Order(**(dict(current.pending) | {"status":"cancelled", "reason":event.reason}))
        orders = _orders(current, cancelled)
    return Transition(state=_change(current, stopped=True, orders=orders), status="stopped", reason=event.reason)
