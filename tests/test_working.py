from datetime import date

import pytest

from money_assistant.calculations import spending
from money_assistant.customers import PERSONAS, make_customer
from money_assistant.forecast import forecast
from money_assistant.models import Category
from money_assistant.money import to_pence, to_pounds
from money_assistant.working import (
    Purchase,
    in_words,
    say_chance,
    show_forecast,
    show_purchase,
    show_spending,
)

TODAY = date(2026, 12, 15)
everyone = pytest.mark.parametrize("persona", PERSONAS, ids=lambda p: p.name)


@everyone
def test_the_working_adds_up_by_hand(persona):
    tickets = Purchase(name="ticket", each_pence=12_50, quantity=2)
    ahead = forecast(make_customer(persona, TODAY).profile, tickets.total_pence)
    amounts = {
        label: to_pence(amount)
        for label, amount in (
            line.rsplit(": ", 1)
            for line in show_purchase(ahead, [tickets]).working
            if line.startswith(("Balance today", "Minus", "That leaves"))
        )
    }
    balance, left = amounts.pop("Balance today"), amounts.pop("That leaves")
    assert balance - sum(amounts.values()) == left
    assert amounts["Minus 2 x ticket at £12.50 each"] == 25_00


def test_every_bill_before_payday_is_listed():
    ahead = forecast(make_customer(PERSONAS[0], TODAY).profile)
    assert "Minus Gym on Monday 21 December: £25.00" in show_forecast(ahead).working


def test_says_when_there_are_no_bills():
    ahead = forecast(make_customer(PERSONAS[1], TODAY).profile)
    assert "No bills due before payday" in show_forecast(ahead).working


def test_spending_names_the_category_and_dates():
    maya = make_customer(PERSONAS[0], TODAY).profile
    nights_out = [
        -t.amount_pence
        for t in maya.transactions
        if t.category is Category.GOING_OUT and (t.date.year, t.date.month) == (2026, 11)
    ]
    total = to_pounds(sum(nights_out))

    found = spending(maya, date(2026, 11, 1), date(2026, 11, 30), Category.GOING_OUT)
    result = show_spending(found, Category.GOING_OUT, None)
    dates = "1 November 2026 to 30 November 2026"
    assert result.headline == f"You spent {total} on going out from {dates}."
    assert result.working[-1] == f"Total: {total}, from {len(nights_out)} transactions"


def test_spending_reads_well_for_one_day_or_one_place():
    maya = make_customer(PERSONAS[0], TODAY).profile
    yesterday = date(2026, 12, 14)
    one_day = show_spending(spending(maya, yesterday, yesterday), None, None)
    assert one_day.headline.endswith(" on 14 December 2026.")

    november = date(2026, 11, 1), date(2026, 11, 30)
    rent = show_spending(spending(maya, *november, place="rent"), None, "rent")
    assert rent.headline.startswith('You spent £825.00 on "rent" from 1 November')


@pytest.mark.parametrize(
    ("pence", "words"),
    [(253_49, "£253"), (253_50, "£254"), (-64_72, "£65 overdrawn"), (-20, "£0"), (0, "£0")],
)
def test_minus_amounts_say_overdrawn(pence, words):
    assert in_words(pence) == words


@pytest.mark.parametrize(
    ("chance", "words"), [(1, "over 99%"), (0.98, "98%"), (0.42, "42%"), (0, "under 1%")]
)
def test_never_promises_100_percent(chance, words):
    assert say_chance(chance) == words
