"""Exact one-share coursework accounting. No broker, clock, storage or feed."""

from decimal import Decimal
from fractions import Fraction
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator


def money(value):
    if type(value) not in (str, int, Decimal):
        raise ValueError("Money requires a decimal string, Decimal or integer, never float/bool.")
    try:
        result = Decimal(value)
    except (ValueError, ArithmeticError) as error:
        raise ValueError("Invalid monetary value.") from error
    if not result.is_finite():
        raise ValueError("Money must be finite.")
    # Explicit resource bounds, including computed results; never silently round.
    if len(result.as_tuple().digits) > 1000 or abs(result.as_tuple().exponent) > 1000:
        raise ValueError("Monetary precision/exponent exceeds supported bounds.")
    return result


Money = Annotated[Decimal, BeforeValidator(money)]
Nonnegative = Annotated[Money, Field(ge=0)]
Positive = Annotated[Money, Field(gt=0)]
Quantity = Annotated[int, Field(strict=True, ge=0, le=1)]


class FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", validate_default=True)


def exact(value: Fraction) -> Decimal:
    """Convert a terminating rational to Decimal using integers, not context math."""
    denominator = value.denominator
    twos = fives = 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    if denominator != 1:
        raise ValueError("Money must have a terminating decimal representation.")
    scale = max(twos, fives)
    coefficient = abs(value.numerator) * 2**(scale-twos) * 5**(scale-fives)
    digits = str(coefficient).rjust(scale+1, "0")
    text = digits if not scale else digits[:-scale]+"."+digits[-scale:]
    return money(("-" if value < 0 else "")+text)


def usd(value: Decimal) -> str:
    """Two-place ROUND_HALF_UP display without changing stored precision."""
    amount = Fraction(money(value)) * 100
    whole, remainder = divmod(abs(amount.numerator), amount.denominator)
    whole += 2*remainder >= amount.denominator
    return ("-" if amount < 0 and whole else "")+f"{whole//100}.{whole%100:02d}"


class Balance(FrozenModel):
    cash: Nonnegative
    quantity: Quantity = 0
    cost_basis: Nonnegative = Decimal(0)
    realized: Money = Decimal(0)

    @model_validator(mode="after")
    def empty_basis(self):
        if not self.quantity and self.cost_basis:
            raise ValueError("A flat account cannot retain open cost basis.")
        return self


class Valuation(FrozenModel):
    equity: Money | None
    realized: Money
    unrealized: Money | None
    total_pnl: Money | None


class AccountingError(ValueError):
    """A valid simulation order cannot execute against this balance."""


def execution_price(reference: Decimal, side: Literal["buy", "sell"],
                    slippage_bps: Decimal = Decimal(0)) -> Decimal:
    reference, bps = money(reference), money(slippage_bps)
    if reference <= 0 or not 0 <= bps < 10000 or side not in {"buy", "sell"}:
        raise ValueError("Positive price, supported side and 0 <= slippage < 10000 required.")
    multiplier = Fraction(1)+(1 if side == "buy" else -1)*Fraction(bps)/10000
    return exact(Fraction(reference)*multiplier)


def execute(balance: Balance, side: Literal["buy", "sell"], price: Decimal,
            fee: Decimal = Decimal(0)) -> Balance:
    price, fee = money(price), money(fee)
    if price <= 0 or fee < 0:
        raise ValueError("Execution price must be positive and fee nonnegative.")
    if side == "buy":
        if balance.quantity:
            raise AccountingError("already_long")
        cost = Fraction(price)+Fraction(fee)
        if Fraction(balance.cash) < cost:
            raise AccountingError("insufficient_cash")
        return Balance(cash=exact(Fraction(balance.cash)-cost), quantity=1,
                       cost_basis=exact(cost), realized=balance.realized)
    if side == "sell":
        if not balance.quantity:
            raise AccountingError("no_position")
        proceeds = Fraction(price)-Fraction(fee)
        if Fraction(balance.cash)+proceeds < 0:
            raise AccountingError("insufficient_cash_for_fee")
        return Balance(cash=exact(Fraction(balance.cash)+proceeds),
                       realized=exact(Fraction(balance.realized)+proceeds-Fraction(balance.cost_basis)))
    raise ValueError("Unsupported side.")


def value_account(balance: Balance, mark: Decimal | None = None) -> Valuation:
    if mark is not None:
        mark = money(mark)
        if mark < 0:
            raise ValueError("Mark must be nonnegative.")
    if balance.quantity and mark is None:
        return Valuation(equity=None, realized=balance.realized, unrealized=None, total_pnl=None)
    market_value = Fraction(mark) if balance.quantity else Fraction(0)
    unrealized = exact(market_value-Fraction(balance.cost_basis))
    return Valuation(equity=exact(Fraction(balance.cash)+market_value), realized=balance.realized,
                     unrealized=unrealized, total_pnl=exact(Fraction(balance.realized)+Fraction(unrealized)))
