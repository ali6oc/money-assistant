from decimal import Decimal

import pytest

from money_assistant.money import numbers_in, to_pence, to_pounds, to_whole_pounds


@pytest.mark.parametrize(
    ("typed", "pence"),
    [
        ("45", 4500),
        ("12.50", 1250),
        ("12.5", 1250),
        ("£1,234.50", 123450),
        (" 0.29 ", 29),  # int(0.29 * 100) gives 28 with floats
        ("-£20", -2000),
        ("2k", 200000),
        ("£1.5K", 150000),
    ],
)
def test_reads_typed_amounts(typed, pence):
    assert to_pence(typed) == pence


@pytest.mark.parametrize(
    "typed", ["", "lots", "12.345", "12,50", "1,23,456", "£", "k", "2kk", "5 pounds"]
)
def test_rejects_unclear_amounts(typed):
    with pytest.raises(ValueError):
        to_pence(typed)


@pytest.mark.parametrize(
    ("pence", "shown"),
    [(123450, "£1,234.50"), (5, "£0.05"), (-2000, "-£20.00"), (-5, "-£0.05"), (0, "£0.00")],
)
def test_shows_pounds(pence, shown):
    assert to_pounds(pence) == shown


@pytest.mark.parametrize(
    ("pence", "text"), [(253_49, "£253"), (253_50, "£254"), (-1234_00, "-£1,234"), (-20, "£0")]
)
def test_guesses_are_shown_in_whole_pounds(pence, text):
    assert to_whole_pounds(pence) == text


def test_finds_every_number_in_a_sentence():
    assert numbers_in("£1,250.50 on the 3rd, then 98%.") == {Decimal("1250.5"), 3, 98}
    assert numbers_in("80.00") == numbers_in("£80, please") == {80}
    assert numbers_in("no numbers here") == set()
    assert numbers_in("a 2k holiday") == numbers_in("£2,000.00") == {2000}
    assert numbers_in("a 5km run") == {5}
