from datetime import date, timedelta

import pytest

from money_assistant.customers import PERSONAS, average_week, make_customer, simulate
from money_assistant.models import Category, Profile, Transaction

TODAY = date(2026, 12, 15)
everyone = pytest.mark.parametrize("persona", PERSONAS, ids=lambda p: p.name)


@everyone
def test_same_seed_gives_the_same_customer(persona):
    assert make_customer(persona, TODAY, seed=7) == make_customer(persona, TODAY, seed=7)


@everyone
def test_different_seed_gives_a_different_year(persona):
    one, two = make_customer(persona, TODAY, seed=1), make_customer(persona, TODAY, seed=2)
    assert one.profile.transactions != two.profile.transactions


@everyone
def test_balance_matches_the_transactions(persona):
    profile = make_customer(persona, TODAY).profile
    moved = sum(t.amount_pence for t in profile.transactions)
    assert profile.balance_pence == persona.start_pence + moved


@everyone
def test_the_answer_is_kept_out_of_the_profile(persona):
    customer = make_customer(persona, TODAY)
    assert max(t.date for t in customer.profile.transactions) <= TODAY
    assert min(t.date for t in customer.what_happened_next) > TODAY


@everyone
def test_next_payday_is_the_day_wages_really_arrive(persona):
    customer = make_customer(persona, TODAY)
    wages = [t.date for t in customer.what_happened_next if t.category is Category.PAY]
    assert customer.profile.pay.next_date == wages[0]


@everyone
def test_every_bill_is_paid_every_month(persona):
    # A full calendar year, with room either side for bills moved by a weekend.
    history = simulate(persona, date(2025, 12, 1), date(2027, 1, 31), seed=1)
    for bill in persona.bills:
        paid = [t for t in history if t.description == bill.name]
        assert len(paid) in (13, 14, 15)
        assert all(t.amount_pence == -bill.amount_pence for t in paid)


@everyone
def test_simulating_further_ahead_does_not_change_the_past(persona):
    start = TODAY - timedelta(days=100)
    short = simulate(persona, start, TODAY, seed=1)
    long = simulate(persona, start, TODAY + timedelta(days=60), seed=1)
    assert long[: len(short)] == short


@everyone
def test_survives_being_sent_as_json(persona):
    profile = make_customer(persona, TODAY).profile
    assert Profile.model_validate_json(profile.model_dump_json()) == profile


@everyone
def test_works_whatever_day_it_is(persona):
    # The website uses today's date, so any day of the month has to work.
    for days in range(35):
        as_of = TODAY + timedelta(days=days)
        customer = make_customer(persona, as_of)
        assert customer.profile.transactions[0].category is Category.PAY
        assert customer.profile.pay.next_date > as_of


def test_average_week_only_counts_recent_everyday_spending():
    def spend(days_ago, pence, category):
        day = TODAY - timedelta(days=days_ago)
        return Transaction(date=day, description="x", amount_pence=pence, category=category)

    history = [
        spend(0, -20_00, Category.GROCERIES),
        spend(13, -40_00, Category.GROCERIES),
        spend(14, -99_00, Category.GROCERIES),  # just too old for a two-week average
        spend(3, -500_00, Category.BILLS),
        spend(3, 900_00, Category.PAY),
    ]
    week = average_week(history, TODAY, weeks=2)
    assert week[Category.GROCERIES] == 30_00
    assert sum(week.values()) == 30_00
