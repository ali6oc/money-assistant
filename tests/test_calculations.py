from datetime import date

import pytest

from money_assistant.calculations import CannotAnswer, bills_before_payday, spending
from money_assistant.models import Bill, Category, Pay, PayEvery, Profile, Transaction

TODAY = date(2026, 12, 15)


def bill(name, day):
    return Bill(name=name, amount_pence=10_00, day=day)


def paid(day, place, pence, category):
    return Transaction(date=day, description=place, amount_pence=pence, category=category)


def profile(payday=date(2026, 12, 28), bills=(), transactions=()):
    pay = Pay(amount_pence=2000_00, every=PayEvery.MONTH, next_date=payday)
    return Profile(
        as_of=TODAY, balance_pence=500_00, pay=pay, bills=bills, transactions=transactions
    )


SHOPPED = profile(
    transactions=(
        paid(date(2026, 11, 28), "Wages", 2000_00, Category.PAY),
        paid(date(2026, 12, 1), "Rent", -800_00, Category.BILLS),
        paid(date(2026, 12, 4), "Supermarket", -30_00, Category.GROCERIES),
        paid(date(2026, 12, 5), "Clothes shop", -45_00, Category.SHOPPING),
        paid(date(2026, 12, 9), "Clothes shop", 45_00, Category.SHOPPING),
        paid(date(2026, 12, 11), "Supermarket", -22_50, Category.GROCERIES),
    )
)


def test_only_bills_still_to_come_are_counted():
    bills = (bill("Due today", 15), bill("Tomorrow", 16), bill("Payday", 28), bill("Rent", 1))
    assert [b.name for b in bills_before_payday(profile(bills=bills))] == ["Tomorrow"]


def test_bills_come_back_soonest_first():
    bills = (bill("Later", 22), bill("Sooner", 17))
    assert [b.name for b in bills_before_payday(profile(bills=bills))] == ["Sooner", "Later"]


def test_a_weekend_bill_can_move_past_payday():
    # The 19th is a Saturday, so the bill goes out on Monday 21 December.
    due = bills_before_payday(profile(bills=(bill("Gym", 19),)))
    assert due[0].date == date(2026, 12, 21)
    assert bills_before_payday(profile(date(2026, 12, 21), bills=(bill("Gym", 19),))) == ()


def test_no_bills_fit_in_when_payday_is_tomorrow():
    every_day = tuple(bill(f"Bill {day}", day) for day in range(1, 32))
    assert bills_before_payday(profile(date(2026, 12, 16), bills=every_day)) == ()


def test_spending_leaves_out_wages_and_takes_off_refunds():
    december = spending(SHOPPED, date(2026, 12, 1), TODAY)
    assert december.total_pence == 852_50
    assert december.by_category == {
        Category.BILLS: 800_00,
        Category.GROCERIES: 52_50,
        Category.SHOPPING: 0,
    }


def test_spending_shows_the_transactions_behind_the_total():
    food = spending(SHOPPED, date(2026, 12, 1), TODAY, category=Category.GROCERIES)
    assert food.total_pence == -sum(t.amount_pence for t in food.transactions) == 52_50


def test_places_can_be_searched_in_any_case():
    assert spending(SHOPPED, date(2026, 12, 1), TODAY, place="supermarket").total_pence == 52_50


def test_both_end_dates_count():
    assert spending(SHOPPED, date(2026, 12, 4), date(2026, 12, 11)).total_pence == 52_50


def test_says_which_dates_the_total_really_covers():
    year = spending(SHOPPED, date(2026, 1, 1), date(2026, 12, 31))
    assert (year.start, year.end) == (date(2026, 11, 28), TODAY)


@pytest.mark.parametrize(
    ("who", "start", "end"),
    [
        (profile(), date(2026, 12, 1), TODAY),
        (SHOPPED, date(2026, 12, 10), date(2026, 12, 1)),
        (SHOPPED, date(2025, 1, 1), date(2025, 1, 31)),
        (SHOPPED, date(2027, 1, 1), date(2027, 1, 31)),
    ],
    ids=["no transactions", "dates backwards", "before we have data", "in the future"],
)
def test_says_so_when_it_cannot_answer(who, start, end):
    with pytest.raises(CannotAnswer):
        spending(who, start, end)


@pytest.mark.parametrize(
    ("typed", "statement"),
    [("cafes", "Cafe"), ("Café", "CAFE"), ("Sainsburys", "SAINSBURY'S 1234"), ("m&s", "M&S")],
)
def test_a_place_is_found_however_it_is_typed(typed, statement):
    bought = [paid(date(2026, 12, 3), statement, -4_50, Category.GOING_OUT)]
    found = spending(profile(transactions=bought), date(2026, 12, 1), TODAY, place=typed)
    assert found.total_pence == 4_50


@pytest.mark.parametrize("place", ["Zoo", "???"])
def test_a_place_we_cannot_find_is_not_reported_as_nothing_spent(place):
    with pytest.raises(CannotAnswer, match="Try another name"):
        spending(SHOPPED, date(2026, 12, 1), TODAY, place=place)
