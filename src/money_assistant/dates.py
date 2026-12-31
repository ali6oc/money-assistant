"""Working out which day money actually moves.

Bank holidays aren't handled yet, only weekends.
"""

from calendar import monthrange
from collections.abc import Callable
from datetime import date, timedelta

SATURDAY = 5


def day_in_month(year: int, month: int, day: int) -> date:
    """The 31st becomes the last day of the month in shorter months."""
    return date(year, month, min(day, monthrange(year, month)[1]))


def next_working_day(day: date) -> date:
    """Bills due at the weekend are taken on Monday."""
    while day.weekday() >= SATURDAY:
        day += timedelta(days=1)
    return day


def last_working_day(day: date) -> date:
    """Pay due at the weekend usually arrives on the Friday before."""
    while day.weekday() >= SATURDAY:
        day -= timedelta(days=1)
    return day


def bill_dates(day: int, start: date, end: date) -> list[date]:
    """Every date a monthly bill is taken, from start to end inclusive."""
    return _monthly(day, start, end, next_working_day)


def monthly_paydays(day: int, start: date, end: date) -> list[date]:
    """Every date monthly pay arrives, from start to end inclusive."""
    return _monthly(day, start, end, last_working_day)


def _monthly(day: int, start: date, end: date, move: Callable[[date], date]) -> list[date]:
    # Look one month either side of the range. A bill due on Saturday 31st is
    # taken in the next month, and pay due on Sunday 1st arrives in the last one.
    first = start.year * 12 + start.month - 2
    last = end.year * 12 + end.month
    moved = [move(day_in_month(m // 12, m % 12 + 1, day)) for m in range(first, last + 1)]
    return [d for d in moved if start <= d <= end]


def every_n_days(first: date, step: int, start: date, end: date) -> list[date]:
    """Weekly or four-weekly dates, counted from a known payday."""
    gap = (start - first).days
    day = first + timedelta(days=max(0, -(-gap // step)) * step)
    dates = []
    while day <= end:
        dates.append(day)
        day += timedelta(days=step)
    return dates
