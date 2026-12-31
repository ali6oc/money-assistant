"""The one format every set of finances is turned into.

Typed-in numbers, made-up customers and (later) bank statements all become a
Profile, so the calculations never need to know where the numbers came from.
"""

from datetime import date, timedelta
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

# £100,000. Nobody using this has a weekly shop that big, so it's a typo.
LIMIT = 10_000_000

# strict=True turns away 12.5 and "12" instead of quietly converting them.
Pence = Annotated[int, Field(strict=True, ge=-LIMIT, le=LIMIT)]
Cost = Annotated[int, Field(strict=True, ge=0, le=LIMIT)]


class Category(StrEnum):
    PAY = "pay"
    BILLS = "bills"
    GROCERIES = "groceries"
    TRAVEL = "travel"
    GOING_OUT = "going_out"
    SHOPPING = "shopping"
    ONE_OFF = "one_off"


# The spending people can estimate per week. Bills have their own dates, and
# one-offs like a broken boiler can't be estimated.
EVERYDAY = (Category.GROCERIES, Category.TRAVEL, Category.GOING_OUT, Category.SHOPPING)


class PayEvery(StrEnum):
    WEEK = "week"
    FOUR_WEEKS = "four_weeks"
    MONTH = "month"


# The longest anyone should wait for their next pay, with a few days spare for
# paydays that move. A longer wait means the wrong date was typed.
LONGEST_WAIT = {PayEvery.WEEK: 10, PayEvery.FOUR_WEEKS: 31, PayEvery.MONTH: 35}


class Strict(BaseModel):
    # Unknown fields are an error, so a name or account number can't slip in.
    model_config = ConfigDict(extra="forbid", frozen=True)


class Pay(Strict):
    every: PayEvery
    next_date: date
    # The forecast stops before payday, so it never needs this and the website doesn't ask.
    amount_pence: Annotated[int, Field(strict=True, gt=0, le=LIMIT)] | None = None


class Bill(Strict):
    name: Annotated[str, Field(min_length=1, max_length=40)]
    amount_pence: Annotated[int, Field(strict=True, gt=0, le=LIMIT)]
    day: Annotated[int, Field(ge=1, le=31)]


class Transaction(Strict):
    date: date
    description: str
    amount_pence: Pence  # negative when money leaves the account
    category: Category


class Profile(Strict):
    as_of: date
    balance_pence: Pence  # negative when overdrawn
    pay: Pay
    bills: tuple[Bill, ...] = ()
    weekly_spend: dict[Category, Cost] = {}
    transactions: tuple[Transaction, ...] = ()  # empty when typed in by hand

    @model_validator(mode="after")
    def check(self) -> Self:
        latest = self.as_of + timedelta(days=LONGEST_WAIT[self.pay.every])
        if not self.as_of < self.pay.next_date <= latest:
            raise ValueError(f"next payday should be after {self.as_of} and by {latest}")
        if not_weekly := set(self.weekly_spend) - set(EVERYDAY):
            raise ValueError(f"not weekly spending: {', '.join(sorted(not_weekly))}")
        if any(t.date > self.as_of for t in self.transactions):
            raise ValueError("a transaction is dated in the future")
        return self
