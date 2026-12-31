"""Mark the forecast against what really happened: python -m money_assistant.backtest

Each test is a new made-up person on a random day. The forecast sees only their
past, then we check it against the days they went on to live.

The typed-in results are less certain. Nobody has measured how well people guess
their own spending here, so the test assumes the same error the forecast does.
"""

import random
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median

from money_assistant.calculations import bills_before_payday
from money_assistant.customers import (
    FOOD_SHOPS,
    NIGHTS_OUT,
    SHOPS,
    Customer,
    Habit,
    Persona,
    make_customer,
)
from money_assistant.forecast import GUESS_ERROR, Verdict, forecast
from money_assistant.models import Bill, Category, PayEvery, Profile
from money_assistant.money import to_pounds

PEOPLE = 1000
PAYS_A_YEAR = {PayEvery.WEEK: 52, PayEvery.FOUR_WEEKS: 13, PayEvery.MONTH: 12}


@dataclass(frozen=True)
class Result:
    days: int  # still to get through before payday
    left: int  # what they really had the day before payday
    low: int
    likely: int
    high: int
    simple: int  # the obvious alternative: balance, minus bills, minus an average week
    verdict: Verdict  # on buying something at a random price
    coped: bool  # whether they'd have stayed above zero after buying it


def random_persona(rng: random.Random) -> Persona:
    """Someone whose spending roughly matches their pay, like most people."""
    every = rng.choice(list(PayEvery))
    yearly = rng.randint(13_000, 38_000) * 100
    weekly = yearly / 52

    rent = weekly * rng.uniform(0.3, 0.42)
    others = weekly * rng.uniform(0.12, 0.25)
    shares = [rng.uniform(1, 3) for _ in range(5)]
    amounts = [rent, *(others * share / sum(shares) for share in shares)]
    bills = tuple(
        Bill(name=f"Bill {n}", amount_pence=round(amount * 52 / 12), day=rng.randint(1, 31))
        for n, amount in enumerate(amounts, start=1)
    )

    budget = (weekly - rent - others) * rng.uniform(0.85, 1.0)
    plans = (
        (Category.GROCERIES, FOOD_SHOPS, rng.uniform(1, 4), 0.4),
        (Category.TRAVEL, ("Bus", "Train"), rng.uniform(1, 5), 0.15),
        (Category.GOING_OUT, NIGHTS_OUT, rng.uniform(0.5, 3), 0.25),
        (Category.SHOPPING, SHOPS, rng.uniform(0.3, 1.5), 0.2),
    )
    return Persona(
        name="Someone",
        about="",
        start_pence=rng.randint(-100_00, 600_00),
        pay_pence=round(yearly / PAYS_A_YEAR[every]),
        pay_every=every,
        payday=(
            rng.randint(1, 31)
            if every is PayEvery.MONTH
            else date(2023, 1, 6) + timedelta(days=rng.randrange(28))
        ),
        pay_varies=rng.choice((0, 0, 0.1)),
        bills=bills,
        habits=tuple(
            Habit(category, places, times, max(1_00, round(budget * share / times)))
            for category, places, times, share in plans
        ),
    )


def as_typed_in(profile: Profile, rng: random.Random) -> Profile:
    """What the same person might type: no transactions, and a rough guess at a week."""
    error = rng.lognormvariate(0, GUESS_ERROR)
    # Rounded to the nearest £5, because nobody types in £43.17.
    guess = {
        category: round(pence * error / 5_00) * 5_00
        for category, pence in profile.weekly_spend.items()
    }
    return profile.model_copy(update={"transactions": (), "weekly_spend": guess})


def days_to_go(profile: Profile) -> int:
    return (profile.pay.next_date - profile.as_of).days - 1


def mark(customer: Customer, profile: Profile, rng: random.Random) -> Result:
    left = profile.balance_pence + sum(
        t.amount_pence for t in customer.what_happened_next if t.date < profile.pay.next_date
    )
    days = days_to_go(profile)
    bills = sum(bill.amount_pence for bill in bills_before_payday(profile))
    simple = profile.balance_pence - bills - round(sum(profile.weekly_spend.values()) * days / 7)

    price = round(max(simple, 20_00) * rng.uniform(0.2, 1.4))
    usual, buying = forecast(profile), forecast(profile, price)
    return Result(
        days=days,
        left=left,
        low=usual.low_pence,
        likely=usual.likely_pence,
        high=usual.high_pence,
        simple=simple,
        verdict=buying.verdict,
        coped=left - price >= 0,
    )


def run(people: int, seed: int, typed_in: bool) -> list[Result]:
    rng = random.Random(seed)
    results = []
    while len(results) < people:
        as_of = date(2025, 1, 1) + timedelta(days=rng.randrange(730))
        customer = make_customer(random_persona(rng), as_of, seed=rng.randrange(10**9))
        profile = customer.profile
        # Skip anyone paid tomorrow. There's nothing left to guess, so they'd only
        # make the score look better than it is.
        if days_to_go(profile) == 0 or not any(profile.weekly_spend.values()):
            continue
        results.append(mark(customer, as_typed_in(profile, rng) if typed_in else profile, rng))
    return results


def share_inside(results: list[Result]) -> float:
    return sum(r.low <= r.left <= r.high for r in results) / len(results)


def report(results: list[Result]) -> None:
    long_waits = [r for r in results if r.days > 7]
    worse = sum(r.left < r.low for r in results) / len(results)
    width = round(median(r.high - r.low for r in results))
    miss = round(median(abs(r.left - r.likely) for r in results))
    simple_miss = round(median(abs(r.left - r.simple) for r in results))

    print(f"  Landed inside the range:   {share_inside(results):.0%} (aiming for 80%)")
    print(f"  With over a week to go:    {share_inside(long_waits):.0%}")
    print(f"  Ended up worse than that:  {worse:.0%}")
    print(f"  Typical width of range:    {to_pounds(width)}")
    print(f"  Typical miss:              {to_pounds(miss)}")
    print(f"  Miss from a plain average: {to_pounds(simple_miss)}")

    told = Counter(r.verdict for r in results)
    coped = Counter(r.verdict for r in results if r.coped)
    for verdict in Verdict:
        if told[verdict]:
            rate = coped[verdict] / told[verdict]
            print(f"  Told {verdict:<5} {told[verdict]:>4} people, {rate:.0%} would have coped")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    for title, typed_in in (("With a year of transactions", False), ("Typed in by hand", True)):
        print(f"\n{title}, {PEOPLE} people")
        report(run(PEOPLE, seed=2027, typed_in=typed_in))


if __name__ == "__main__":
    main()
