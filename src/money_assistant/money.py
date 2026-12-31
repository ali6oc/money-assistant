"""Turning typed amounts into pence and back.

Money is kept as whole pence everywhere. Floats can't hold most decimal
amounts exactly (0.1 + 0.2 isn't 0.3), and those errors add up over a year.
"""

import re
from decimal import Decimal

# Commas are only allowed between groups of three digits. Otherwise "12,50",
# which someone might type for twelve pounds fifty, would be read as £1,250.
AMOUNT = re.compile(r"-?£?([0-9]{1,3}(,[0-9]{3})+|[0-9]+)(\.[0-9]{1,2})?[kK]?")
NUMBER = re.compile(r"([0-9][0-9,]*(?:\.[0-9]+)?)([kK]\b)?")


def to_pence(text: str) -> int:
    """Read an amount someone typed: "£1,234.50" becomes 123450, and "2k" is £2,000."""
    text = text.strip()
    if not AMOUNT.fullmatch(text):
        raise ValueError(f"{text!r} isn't an amount like 45, 12.50 or £1,200")
    thousands = 1000 if text[-1] in "kK" else 1
    return int(Decimal(text.strip("kK").replace("£", "").replace(",", "")) * thousands * 100)


def to_pounds(pence: int) -> str:
    """Show an amount the way a bank would: 123450 becomes "£1,234.50"."""
    sign = "-" if pence < 0 else ""
    pounds, pennies = divmod(abs(pence), 100)
    return f"{sign}£{pounds:,}.{pennies:02d}"


def to_whole_pounds(pence: int) -> str:
    """For guesses, where showing pennies would look more certain than it is."""
    pounds = (abs(pence) + 50) // 100
    sign = "-" if pence < 0 and pounds else ""
    return f"{sign}£{pounds:,}"


def numbers_in(text: str) -> set[Decimal]:
    """Every number written in digits, so "£1,250.00 on the 3rd" gives 1250 and 3."""
    return {
        Decimal(number.replace(",", "")) * (1000 if k else 1) for number, k in NUMBER.findall(text)
    }
