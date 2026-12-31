from datetime import date, timedelta

import pytest

from money_assistant.calculations import CannotAnswer
from money_assistant.forecast import BasedOn, Verdict, forecast, judge
from money_assistant.models import Bill, Category, Pay, PayEvery, Profile, Transaction

TODAY = date(2026, 12, 15)
PAYDAY = date(2026, 12, 28)  # twelve full days in between


def profile(balance=600_00, payday=PAYDAY, groceries=70_00, bills=(), transactions=()):
    return Profile(
        as_of=TODAY,
        balance_pence=balance,
        pay=Pay(amount_pence=2000_00, every=PayEvery.MONTH, next_date=payday),
        bills=bills,
        weekly_spend={Category.GROCERIES: groceries},
        transactions=transactions,
    )


def ten_pounds_every(weekdays, weeks):
    days = (TODAY - timedelta(days=n) for n in range(weeks * 7 + 1))
    return tuple(
        Transaction(date=d, description="Shop", amount_pence=-10_00, category=Category.GROCERIES)
        for d in days
        if d.weekday() in weekdays
    )


def test_typed_in_week_is_stretched_to_payday():
    # £70 a week is £10 a day, so twelve days should cost somewhere near £120.
    ahead = forecast(profile())
    assert ahead.based_on is BasedOn.ESTIMATES
    assert ahead.likely_pence == pytest.approx(480_00, abs=10_00)
    assert ahead.low_pence < ahead.likely_pence < ahead.high_pence


def test_history_is_used_over_a_typed_in_week():
    history = ten_pounds_every(range(7), weeks=10)
    ahead = forecast(profile(groceries=500_00, transactions=history))
    assert ahead.based_on is BasedOn.HISTORY
    assert ahead.likely_pence == pytest.approx(480_00, abs=10_00)


def test_a_few_weeks_of_history_is_not_enough():
    ahead = forecast(profile(transactions=ten_pounds_every(range(7), weeks=7)))
    assert ahead.based_on is BasedOn.ESTIMATES


def test_fridays_are_forecast_from_fridays():
    # Spends only on Fridays. There's one before Monday and none before Friday.
    fridays = ten_pounds_every([4], weeks=20)
    monday = forecast(profile(payday=date(2026, 12, 21), transactions=fridays))
    friday = forecast(profile(payday=date(2026, 12, 18), transactions=fridays))
    assert monday.likely_pence == pytest.approx(590_00, abs=1_00)
    assert friday.low_pence == friday.high_pence == 600_00


def test_bills_and_the_purchase_both_come_off():
    rent = Bill(name="Rent", amount_pence=200_00, day=20)
    before, after = forecast(profile()), forecast(profile(bills=(rent,)), buying_pence=50_00)
    assert before.likely_pence - after.likely_pence == 250_00


def test_dearer_things_are_never_more_affordable():
    prices = range(0, 700_00, 50_00)
    chances = [forecast(profile(), price).chance for price in prices]
    assert chances == sorted(chances, reverse=True)
    assert chances[0] == 1 and chances[-1] == 0


def test_nothing_to_guess_when_payday_is_tomorrow():
    ahead = forecast(profile(payday=TODAY + timedelta(days=1)))
    assert ahead.low_pence == ahead.high_pence == 600_00


def test_same_question_gets_the_same_answer():
    assert forecast(profile(), 80_00) == forecast(profile(), 80_00)


def test_admits_when_there_is_nothing_to_go_on():
    with pytest.raises(CannotAnswer):
        forecast(profile(groceries=0))


@pytest.mark.parametrize(
    ("chance", "verdict"),
    [(1, Verdict.YES), (0.9, Verdict.YES), (0.89, Verdict.TIGHT), (0.5, Verdict.TIGHT)]
    + [(0.49, Verdict.NO), (0, Verdict.NO)],
)
def test_verdicts(chance, verdict):
    assert judge(chance) is verdict
