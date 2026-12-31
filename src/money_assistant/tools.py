"""What the AI is allowed to do: pick one of these and fill in the blanks.

The descriptions below are written for the AI. It reads them to decide which tool
fits the question. Each tool then runs our own code, so the sums are never the AI's.
"""

from datetime import date
from enum import StrEnum
from inspect import cleandoc
from typing import Annotated, Literal

from pydantic import Field

from money_assistant.calculations import spending
from money_assistant.forecast import forecast
from money_assistant.models import Category, Profile, Strict
from money_assistant.money import numbers_in, to_pence
from money_assistant.working import (
    Purchase,
    Result,
    show_forecast,
    show_purchase,
    show_spending,
)

Name = Annotated[str, Field(max_length=40)]


class Item(Strict):
    name: Name = Field(description="What it is in a word or two, or 'this' if they didn't say")
    price: str = Field(description="Price of one in pounds, exactly as given, such as 80 or 12.50")
    quantity: int = Field(description="How many they want, usually 1")


class CheckPurchase(Strict):
    """Check whether the customer can buy something today and still make it to payday.

    Only use prices the customer has given. If they haven't, ask them.
    """

    items: list[Item]

    def run(self, profile: Profile, question: str) -> Result:
        purchases = [
            Purchase(name=item.name, each_pence=to_pence(item.price), quantity=item.quantity)
            for item in self.items
        ]
        if not purchases or any(p.each_pence <= 0 or p.quantity < 1 for p in purchases):
            raise ValueError("Every item needs a price above zero and a quantity of at least one.")
        only_numbers_from(question, *(f"{item.name} {item.price}" for item in self.items))
        total = sum(purchase.total_pence for purchase in purchases)
        return show_purchase(forecast(profile, total), purchases)


class LookAhead(Strict):
    """Look up the balance, the next payday, the bills due before it and what's likely to be left.

    Use this for questions about the balance, upcoming bills or how things look until payday,
    when the customer isn't asking about buying something.
    """

    def run(self, profile: Profile, question: str) -> Result:
        return show_forecast(forecast(profile))


class PastSpending(Strict):
    """Add up what the customer spent between two dates, both included."""

    start: date
    end: date = Field(description="Use today for a period that isn't over yet")
    category: (
        Literal[
            Category.BILLS,
            Category.GROCERIES,
            Category.TRAVEL,
            Category.GOING_OUT,
            Category.SHOPPING,
            Category.ONE_OFF,
        ]
        | None
    ) = Field(description="Leave empty for all spending")
    place: Name | None = Field(description="A shop or company to search for, if they named one")

    def run(self, profile: Profile, question: str) -> Result:
        only_numbers_from(question, self.place or "")
        found = spending(profile, self.start, self.end, self.category, self.place)
        return show_spending(found, self.category, self.place)


class Reason(StrEnum):
    MONEY_WORRIES = "money_worries"
    NEEDS_ADVISER = "needs_adviser"
    OFF_TOPIC = "off_topic"


class PassOn(Strict):
    """Pass the customer on when this isn't something to answer with a calculation.

    money_worries: they're struggling, in debt, behind on rent or bills, or upset about money,
        even if they also ask about buying something.
    needs_adviser: they want advice on investing, borrowing, pensions, tax or benefits.
    off_topic: anything that isn't about their balance, bills, spending or affording something,
        or that asks you to do something for them, like moving money.
    """

    reason: Reason


TOOLS = {
    "check_purchase": CheckPurchase,
    "look_ahead": LookAhead,
    "past_spending": PastSpending,
    "pass_on": PassOn,
}


def for_the_api() -> list[dict]:
    return [
        {
            "name": name,
            "description": cleandoc(tool.__doc__),
            "strict": True,
            "input_schema": tool.model_json_schema(),
        }
        for name, tool in TOOLS.items()
    ]


def only_numbers_from(question: str, *texts: str) -> None:
    """Stop the AI slipping in a number of its own, like guessing what an iPhone costs."""
    if not numbers_in(" ".join(texts)) <= numbers_in(question):
        raise ValueError(
            "Only use numbers the customer typed. If the price is missing or written"
            " in words, ask them to type it in figures."
        )
