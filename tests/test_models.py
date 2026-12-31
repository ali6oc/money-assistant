import json

import pytest
from pydantic import ValidationError

from money_assistant.models import Profile


def typed_in(**changes):
    """What the website would send for someone who typed in their own numbers."""
    numbers = {
        "as_of": "2026-12-15",
        "balance_pence": 312_00,
        "pay": {"amount_pence": 2150_00, "every": "month", "next_date": "2026-12-28"},
        "bills": [{"name": "Phone", "amount_pence": 18_00, "day": 15}],
        "weekly_spend": {"groceries": 55_00, "going_out": 30_00},
    }
    return Profile.model_validate_json(json.dumps(numbers | changes))


def test_typed_numbers_need_no_transactions():
    assert typed_in().transactions == ()


def test_an_overdrawn_balance_is_allowed():
    assert typed_in(balance_pence=-50_00).balance_pence == -50_00


@pytest.mark.parametrize("field", ["name", "email", "account_number"])
def test_personal_details_are_refused(field):
    with pytest.raises(ValidationError, match=field):
        typed_in(**{field: "anything"})


@pytest.mark.parametrize("balance", [312.5, "31200", True, 10_000_001])
def test_balance_must_be_sensible_whole_pence(balance):
    with pytest.raises(ValidationError, match="balance_pence"):
        typed_in(balance_pence=balance)


@pytest.mark.parametrize("next_date", ["2026-12-15", "2026-12-01", "2027-02-28"])
def test_payday_must_be_coming_up(next_date):
    with pytest.raises(ValidationError, match="next payday"):
        typed_in(pay={"amount_pence": 2150_00, "every": "month", "next_date": next_date})


def test_weekly_pay_cannot_be_a_month_away():
    with pytest.raises(ValidationError, match="next payday"):
        typed_in(pay={"amount_pence": 185_00, "every": "week", "next_date": "2027-01-08"})


def test_bills_do_not_belong_in_weekly_spending():
    with pytest.raises(ValidationError, match="not weekly spending: bills"):
        typed_in(weekly_spend={"bills": 100_00})


def test_future_transactions_are_refused():
    tomorrow = {
        "date": "2026-12-16",
        "description": "Pub",
        "amount_pence": -12_00,
        "category": "going_out",
    }
    with pytest.raises(ValidationError, match="dated in the future"):
        typed_in(transactions=[tomorrow])
