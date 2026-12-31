import pytest

from money_assistant.money import to_pence, to_pounds


@pytest.mark.parametrize(
    ("typed", "pence"),
    [
        ("45", 4500),
        ("12.50", 1250),
        ("12.5", 1250),
        ("£1,234.50", 123450),
        (" 0.29 ", 29),  # int(0.29 * 100) gives 28 with floats
        ("-£20", -2000),
    ],
)
def test_reads_typed_amounts(typed, pence):
    assert to_pence(typed) == pence


@pytest.mark.parametrize("typed", ["", "lots", "12.345", "12,50", "1,23,456", "£", "5 pounds"])
def test_rejects_unclear_amounts(typed):
    with pytest.raises(ValueError):
        to_pence(typed)


@pytest.mark.parametrize(
    ("pence", "shown"),
    [(123450, "£1,234.50"), (5, "£0.05"), (-2000, "-£20.00"), (-5, "-£0.05"), (0, "£0.00")],
)
def test_shows_pounds(pence, shown):
    assert to_pounds(pence) == shown
