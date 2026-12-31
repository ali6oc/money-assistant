import random
from datetime import date

import pytest

from money_assistant.backtest import as_typed_in, run, share_inside
from money_assistant.customers import PERSONAS, make_customer
from money_assistant.forecast import BasedOn, Verdict, forecast


@pytest.fixture(scope="module")
def with_history():
    return run(200, seed=5, typed_in=False)


# The next two are loose checks that catch a broken forecast. The full report
# (python -m money_assistant.backtest) is where the real numbers come from.
def test_range_is_about_as_reliable_as_we_claim(with_history):
    assert 0.7 <= share_inside(with_history) <= 0.92


def test_typed_in_range_is_about_as_reliable_as_we_claim():
    assert 0.7 <= share_inside(run(200, seed=5, typed_in=True)) <= 0.92


def test_yes_is_safer_than_no(with_history):
    def coped(verdict):
        told = [r.coped for r in with_history if r.verdict is verdict]
        return sum(told) / len(told)

    assert coped(Verdict.YES) > 0.9
    assert coped(Verdict.NO) < 0.4


def test_typed_in_version_has_no_transactions_to_peek_at():
    maya = make_customer(PERSONAS[0], date(2026, 12, 15)).profile
    typed = as_typed_in(maya, random.Random(1))
    assert typed.transactions == ()
    assert forecast(typed).based_on is BasedOn.ESTIMATES
