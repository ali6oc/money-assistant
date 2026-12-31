"""How much will be left the day before payday?

Bills are known, so the only guesswork is everyday spending. We play out the
days until payday a couple of thousand times and see where the balance lands.
No wages arrive before then, so the last day is also the lowest point.
"""

import random
from collections import defaultdict
from datetime import date, timedelta
from enum import StrEnum
from math import sqrt

from money_assistant.calculations import CannotAnswer, DueBill, bills_before_payday
from money_assistant.models import EVERYDAY, Category, Profile, Strict

RUNS = 2000
LOOK_BACK = timedelta(weeks=26)
ENOUGH_HISTORY = timedelta(weeks=8)

# How far spending can drift from what we'd expect, where 0.25 is roughly 25%.
HABITS_SHIFT = 0.15  # the next few weeks may not be like the last few months
GUESS_ERROR = 0.25  # people misjudge their own spending (an assumption, not measured)
WEEK_TO_WEEK = 0.45  # some weeks just cost more (measured on made-up customers)


class Verdict(StrEnum):
    YES = "yes"
    TIGHT = "tight"
    NO = "no"


class BasedOn(StrEnum):
    HISTORY = "history"
    ESTIMATES = "estimates"


class Forecast(Strict):
    payday: date
    balance_pence: int
    buying_pence: int
    bills: tuple[DueBill, ...]
    # What's left the day before payday. Eight times in ten it should land
    # between low and high.
    low_pence: int
    likely_pence: int
    high_pence: int
    chance: float  # of getting to payday without going below zero
    verdict: Verdict
    based_on: BasedOn


def forecast(profile: Profile, buying_pence: int = 0) -> Forecast:
    """Look ahead to payday, optionally after buying something today."""
    first, payday = profile.as_of + timedelta(days=1), profile.pay.next_date
    days = [first + timedelta(days=n) for n in range((payday - first).days)]

    # The same question should always get the same answer.
    rng = random.Random(0)
    if has_enough_history(profile):
        based_on, spends = BasedOn.HISTORY, replay_past_days(profile, days, rng)
    elif any(profile.weekly_spend.values()):
        based_on, spends = BasedOn.ESTIMATES, vary_usual_week(profile, days, rng)
    else:
        raise CannotAnswer("I need a rough idea of what you spend in a normal week.")

    bills = bills_before_payday(profile)
    before_spending = profile.balance_pence - buying_pence - sum(b.amount_pence for b in bills)
    left = sorted(before_spending - spend for spend in spends)
    chance = sum(amount >= 0 for amount in left) / RUNS
    return Forecast(
        payday=payday,
        balance_pence=profile.balance_pence,
        buying_pence=buying_pence,
        bills=bills,
        low_pence=left[RUNS // 10],
        likely_pence=left[RUNS // 2],
        high_pence=left[RUNS * 9 // 10],
        chance=chance,
        verdict=judge(chance),
        based_on=based_on,
    )


def judge(chance: float) -> Verdict:
    if chance >= 0.9:
        return Verdict.YES
    return Verdict.TIGHT if chance >= 0.5 else Verdict.NO


def has_enough_history(profile: Profile) -> bool:
    if not profile.transactions:
        return False
    return profile.as_of - min(t.date for t in profile.transactions) >= ENOUGH_HISTORY


def replay_past_days(profile: Profile, days: list[date], rng: random.Random) -> list[int]:
    """Swap each coming day for a real past one: Fridays for Fridays, and so on."""
    oldest = min(t.date for t in profile.transactions)
    start = max(oldest, profile.as_of - LOOK_BACK)

    spent: dict[date, int] = defaultdict(int)
    for t in profile.transactions:
        if t.category in EVERYDAY or t.category is Category.ONE_OFF:
            spent[t.date] -= t.amount_pence

    # Days with no spending count too, or every day would look expensive.
    by_weekday: list[list[int]] = [[] for _ in range(7)]
    for n in range((profile.as_of - start).days + 1):
        day = start + timedelta(days=n)
        by_weekday[day.weekday()].append(spent[day])

    choices = [by_weekday[day.weekday()] for day in days]
    return [
        round(sum(rng.choice(past) for past in choices) * rng.lognormvariate(0, HABITS_SHIFT))
        for _ in range(RUNS)
    ]


def vary_usual_week(profile: Profile, days: list[date], rng: random.Random) -> list[int]:
    """Stretch a typed-in week to payday, allowing for bad guesses and odd weeks."""
    weeks = len(days) / 7
    expected = sum(profile.weekly_spend.values()) * weeks
    # Odd weeks cancel out over a longer wait. A bad guess or a change of habits won't.
    spread = sqrt(GUESS_ERROR**2 + HABITS_SHIFT**2 + WEEK_TO_WEEK**2 / weeks) if weeks else 0
    return [round(expected * rng.lognormvariate(0, spread)) for _ in range(RUNS)]
