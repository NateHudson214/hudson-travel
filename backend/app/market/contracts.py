"""Provider-neutral candle observations; no feed or application startup effects."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


Price = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]


class MarketObservation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    observation_id: str = Field(min_length=1, max_length=128)
    source: str = Field(min_length=1, max_length=64)
    symbol: str = Field(min_length=1, max_length=64)
    interval_seconds: int = Field(strict=True, gt=0, le=86400)
    candle_start: datetime
    source_time: datetime | None
    received_at: datetime
    open: Price
    high: Price
    low: Price
    close: Price
    volume: int = Field(strict=True, ge=0)
    complete: bool = Field(strict=True)
    completion_basis: Literal["provider_reported", "successor_observed", "unknown"] = "provider_reported"
    completion_evidence_time: datetime | None = None

    @field_validator("observation_id", "source", "symbol")
    @classmethod
    def names(cls, value: str, info):
        value = value.strip()
        if not value:
            raise ValueError("Identity fields cannot be blank.")
        if info.field_name == "source":
            return value.lower()
        return value.upper() if info.field_name == "symbol" else value

    @field_validator("candle_start", "source_time", "received_at", "completion_evidence_time")
    @classmethod
    def utc_time(cls, value: datetime | None):
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamps must include a timezone.")
        return value.astimezone(timezone.utc)

    @field_validator("open", "high", "low", "close")
    @classmethod
    def canonical_price(cls, value: Decimal):
        # Remove insignificant zeros without Decimal context rounding.
        text = format(value, "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return Decimal(text) if value else Decimal(0)

    @model_validator(mode="after")
    def candle_values(self):
        if not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise ValueError("OHLC prices must lie within low/high.")
        if self.source_time is not None and self.source_time < self.candle_start:
            raise ValueError("Source time must not precede the candle.")
        if self.complete:
            if self.completion_basis == "provider_reported":
                if self.source_time is None or self.source_time < self.candle_end:
                    raise ValueError("Provider completion requires source time at or after candle end.")
            elif self.completion_basis == "successor_observed":
                if self.completion_evidence_time is None or self.completion_evidence_time < self.candle_end:
                    raise ValueError("Inferred completion requires a later candle timestamp.")
            else:
                raise ValueError("An unknown completion basis cannot mark a candle complete.")
        elif self.completion_basis == "successor_observed":
            raise ValueError("Successor evidence must mark the candle complete.")
        if self.completion_basis != "successor_observed" and self.completion_evidence_time is not None:
            raise ValueError("Completion evidence time is only valid for successor inference.")
        return self

    @property
    def candle_end(self) -> datetime:
        return self.candle_start + timedelta(seconds=self.interval_seconds)

    @property
    def candle_id(self) -> str:
        return json.dumps([self.source, self.symbol, self.interval_seconds,
                           self.candle_start.isoformat()], separators=(",", ":"))

    def canonical_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))

    def snapshot_json(self) -> str:
        # Separate receipt identity from the provider's version of the candle.
        data = self.model_dump(mode="json", exclude={"observation_id", "received_at"})
        return json.dumps(data, sort_keys=True, separators=(",", ":"))
