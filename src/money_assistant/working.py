"""Turns each calculation into a headline and lines anyone can check by hand."""

from datetime import date

from money_assistant.calculations import Spending
from money_assistant.forecast import BasedOn, Forecast, Verdict
from money_assistant.models import Category, Strict
from money_assistant.money import to_pounds, to_whole_pounds

# No yes or no, because "can I afford it?" and "will it push me overdrawn?" need opposite ones.
HEADLINES = {
    Verdict.YES: "You should be fine until payday.",
    Verdict.TIGHT: "It would be tight before payday.",
    Verdict.NO: "You'd probably be overdrawn before payday.",
}
SOURCES = {
    BasedOn.HISTORY: "what you've spent over the last few months",
    BasedOn.ESTIMATES: "the usual week you typed in",
}


class Result(Strict):
    headline: str
    working: tuple[str, ...]


class Purchase(Strict):
    name: str
    each_pence: int
    quantity: int

    @property
    def total_pence(self) -> int:
        return self.each_pence * self.quantity

    def __str__(self) -> str:
        if self.quantity == 1:
            return self.name
        return f"{self.quantity} x {self.name} at {to_pounds(self.each_pence)} each"


def show_purchase(ahead: Forecast, purchases: list[Purchase]) -> Result:
    bought = [f"Minus {item}: {to_pounds(item.total_pence)}" for item in purchases]
    return Result(headline=HEADLINES[ahead.verdict], working=forecast_lines(ahead, bought))


def show_forecast(ahead: Forecast) -> Result:
    left = in_words(ahead.likely_pence)
    return Result(
        headline=f"The day before payday, your balance is likely to be about {left}.",
        working=forecast_lines(ahead, []),
    )


def forecast_lines(ahead: Forecast, bought: list[str]) -> tuple[str, ...]:
    bills = [
        f"Minus {bill.name} on {say_day(bill.date)}: {to_pounds(bill.amount_pence)}"
        for bill in ahead.bills
    ]
    all_bills = sum(bill.amount_pence for bill in ahead.bills)
    after_bills = ahead.balance_pence - ahead.buying_pence - all_bills
    spend_low, spend_high = after_bills - ahead.high_pence, after_bills - ahead.low_pence
    return (
        f"Payday: {say_day(ahead.payday)}",
        f"Balance today: {to_pounds(ahead.balance_pence)}",
        *bought,
        *(bills or ["No bills due before payday"]),
        f"That leaves: {to_pounds(after_bills)}",
        f"Everyday spending until payday: probably {to_whole_pounds(spend_low)}"
        f" to {to_whole_pounds(spend_high)}, going by {SOURCES[ahead.based_on]}",
        f"Balance the day before payday: probably between"
        f" {in_words(ahead.low_pence)} and {in_words(ahead.high_pence)}",
        f"Chance of getting there without going overdrawn: {say_chance(ahead.chance)}",
    )


def show_spending(found: Spending, category: Category | None, place: str | None) -> Result:
    what = f' on "{place}"' if place else ""
    if category and not place:
        what = f" on {say_category(category)}"
    start, end = say_day(found.start, year=True), say_day(found.end, year=True)
    dates = start if start == end else f"{start} to {end}"
    when = f"on {dates}" if start == end else f"from {dates}"
    by_category = [
        f"{say_category(name).capitalize()}: {to_pounds(pence)}"
        for name, pence in found.by_category.items()
    ]
    count = len(found.transactions)
    payments = "1 transaction" if count == 1 else f"{count} transactions"
    return Result(
        headline=f"You spent {to_pounds(found.total_pence)}{what} {when}.",
        working=(
            f"Dates covered: {dates}",
            *(by_category if len(by_category) > 1 else []),
            f"Total: {to_pounds(found.total_pence)}, from {payments}",
        ),
    )


def in_words(pence: int) -> str:
    """A minus sign is easy to miss, so say "overdrawn" instead."""
    pounds = to_whole_pounds(pence)
    return f"{pounds.removeprefix('-')} overdrawn" if pounds.startswith("-") else pounds


def say_day(day: date, year: bool = False) -> str:
    return f"{day.day} {day:%B %Y}" if year else f"{day:%A} {day.day} {day:%B}"


def say_chance(chance: float) -> str:
    # 2,000 runs without going overdrawn is still not a promise.
    if chance > 0.99:
        return "over 99%"
    return "under 1%" if chance < 0.01 else f"{chance:.0%}"


def say_category(category: Category) -> str:
    return category.replace("_", " ")
