"""The sums behind the answers. Each one returns its working, not just a total."""

from datetime import date, timedelta
from unicodedata import normalize

from money_assistant.dates import bill_dates
from money_assistant.models import Category, Profile, Strict, Transaction


class CannotAnswer(ValueError):
    """The numbers we have aren't enough. The message is written for the user."""


class DueBill(Strict):
    date: date
    name: str
    amount_pence: int


class Spending(Strict):
    start: date
    end: date
    total_pence: int
    by_category: dict[Category, int]
    transactions: tuple[Transaction, ...]


def bills_before_payday(profile: Profile) -> tuple[DueBill, ...]:
    """Bills still to come out of the current balance, soonest first.

    Counts from tomorrow, as anything taken today is already in the balance.
    Bills due on payday itself are left out because the wages cover them.
    """
    start = profile.as_of + timedelta(days=1)
    end = profile.pay.next_date - timedelta(days=1)
    due = [
        DueBill(date=day, name=bill.name, amount_pence=bill.amount_pence)
        for bill in profile.bills
        for day in bill_dates(bill.day, start, end)
    ]
    return tuple(sorted(due, key=lambda bill: bill.date))


def spending(
    profile: Profile,
    start: date,
    end: date,
    category: Category | None = None,
    place: str | None = None,
) -> Spending:
    """Money that went out between two dates, both included."""
    if not profile.transactions:
        raise CannotAnswer("I can only look at past spending if I have your transactions.")
    if start > end:
        raise CannotAnswer("The start date is after the end date.")

    # Report the dates we can actually see. Asking about a whole year when we
    # only hold six months shouldn't pass the total off as a year's spending.
    start = max(start, min(t.date for t in profile.transactions))
    end = min(end, profile.as_of)
    if start > end:
        raise CannotAnswer("I don't have any transactions for those dates.")

    wanted = plain(place or "").removesuffix("s")
    matches = [
        t
        for t in profile.transactions
        if start <= t.date <= end
        and t.category is not Category.PAY
        and (category is None or t.category is category)
        and wanted in plain(t.description)
    ]
    if place and not (wanted and matches):
        # £0.00 would look like a real answer when we may just have the wrong name.
        raise CannotAnswer(f'Nothing on those dates mentions "{place}". Try another name for it.')
    by_category: dict[Category, int] = {}
    for t in matches:
        # Adding refunds as well as payments means a returned coat costs nothing.
        by_category[t.category] = by_category.get(t.category, 0) - t.amount_pence
    return Spending(
        start=start,
        end=end,
        total_pence=sum(by_category.values()),
        by_category=by_category,
        transactions=tuple(matches),
    )


def plain(text: str) -> str:
    """So that "cafés" finds "Cafe" and "Sainsburys" finds "SAINSBURY'S"."""
    letters = normalize("NFKD", text.casefold())
    return "".join(c for c in letters if c.isalnum() or c == " ").strip()
