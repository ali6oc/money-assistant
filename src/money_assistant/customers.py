"""Made-up customers with a year of believable transactions.

They do two jobs: an example to click on for anyone who doesn't want to type in
their own numbers, and test data where we know what really happened next.
"""

import random
from dataclasses import dataclass
from datetime import date, timedelta
from math import log

from money_assistant.dates import bill_dates, every_n_days, monthly_paydays
from money_assistant.models import EVERYDAY, Bill, Category, Pay, PayEvery, Profile, Transaction

FRIDAY, SATURDAY = 4, 5
TIGHT = 100_00  # below £100, people start cutting back
ONE_OFFS_A_YEAR = 5
EXAMPLE_DAY = date(2026, 12, 15)  # "today" whenever we show or test the four below
ONE_OFFS = (
    ("Birthday present", 35_00),
    ("Train tickets", 48_00),
    ("Dentist", 27_00),
    ("Phone repair", 75_00),
    ("Vet", 90_00),
)
TREATS = (Category.GOING_OUT, Category.SHOPPING)


@dataclass(frozen=True)
class Habit:
    category: Category
    places: tuple[str, ...]
    times_a_week: float
    usual_pence: int
    weekdays_only: bool = False


@dataclass(frozen=True)
class Persona:
    name: str
    about: str
    start_pence: int  # what was left just before the first payday
    pay_pence: int
    pay_every: PayEvery
    payday: int | date  # day of the month, or one known date if paid by the week
    bills: tuple[Bill, ...]
    habits: tuple[Habit, ...]
    pay_varies: float = 0.0  # 0.15 means most pay lands within about 15% of usual


@dataclass(frozen=True)
class Customer:
    name: str
    about: str
    profile: Profile
    what_happened_next: tuple[Transaction, ...]  # for marking forecasts, never shown to them


def paydays(persona: Persona, start: date, end: date) -> list[date]:
    if isinstance(persona.payday, int):
        return monthly_paydays(persona.payday, start, end)
    step = 7 if persona.pay_every is PayEvery.WEEK else 28
    return every_n_days(persona.payday, step, start, end)


def chance_of_spending(habit: Habit, day: date, balance: int) -> float:
    """How likely someone is to spend on this habit today."""
    if habit.weekdays_only:
        return habit.times_a_week / 5 if day.weekday() < SATURDAY else 0.0
    chance = habit.times_a_week / 7
    if habit.category is Category.GOING_OUT:
        # Friday and Saturday are busier. The two numbers average out to 1 over
        # a week, so times_a_week still means what it says.
        chance *= 1.8 if day.weekday() in (FRIDAY, SATURDAY) else 0.68
    if habit.category in TREATS:
        if day.month == 12:
            chance *= 1.5
        if balance < TIGHT:
            chance *= 0.4
    return min(chance, 1.0)


def simulate(persona: Persona, start: date, end: date, seed: int) -> list[Transaction]:
    """Live through each day in turn, so spending can react to the balance."""
    rng = random.Random(f"{persona.name}-{seed}")
    pay_days = set(paydays(persona, start, end))
    bills = [(set(bill_dates(b.day, start, end)), b) for b in persona.bills]

    balance = persona.start_pence
    history: list[Transaction] = []

    def add(description: str, amount: int, category: Category) -> None:
        nonlocal balance
        balance += amount
        history.append(
            Transaction(date=day, description=description, amount_pence=amount, category=category)
        )

    day = start
    while day <= end:
        if day in pay_days:
            add("Wages", round(persona.pay_pence * rng.gauss(1, persona.pay_varies)), Category.PAY)
        for due, bill in bills:
            if day in due:
                add(bill.name, -bill.amount_pence, Category.BILLS)
        for habit in persona.habits:
            if rng.random() < chance_of_spending(habit, day, balance):
                # Lognormal: mostly near the usual amount, now and then a lot more.
                cost = max(1, round(rng.lognormvariate(log(habit.usual_pence), 0.35)))
                add(rng.choice(habit.places), -cost, habit.category)
        if rng.random() < ONE_OFFS_A_YEAR / 365:
            name, usual = rng.choice(ONE_OFFS)
            add(name, -round(rng.lognormvariate(log(usual), 0.35)), Category.ONE_OFF)
        day += timedelta(days=1)
    return history


def average_week(history: list[Transaction], as_of: date, weeks: int = 12) -> dict[Category, int]:
    """Average weekly spending, the same thing we ask people to estimate."""
    since = as_of - timedelta(weeks=weeks)
    totals = dict.fromkeys(EVERYDAY, 0)
    for t in history:
        if t.category in totals and since < t.date <= as_of:
            totals[t.category] -= t.amount_pence
    return {category: round(total / weeks) for category, total in totals.items()}


def make_customer(persona: Persona, as_of: date, seed: int = 1) -> Customer:
    end = as_of + timedelta(days=35)
    # Start on a payday. Starting midway would leave someone living on wages they
    # never got, and they'd be in debt for the rest of the year.
    start = paydays(persona, as_of - timedelta(days=365), end)[0]
    everything = simulate(persona, start, end, seed)
    # Split at today. The profile must only hold what the customer could know now,
    # or a forecast could look good just by peeking at the answer.
    past = [t for t in everything if t.date <= as_of]
    later = [t for t in everything if t.date > as_of]

    profile = Profile(
        as_of=as_of,
        balance_pence=persona.start_pence + sum(t.amount_pence for t in past),
        pay=Pay(
            amount_pence=persona.pay_pence,
            every=persona.pay_every,
            next_date=paydays(persona, as_of + timedelta(days=1), end)[0],
        ),
        bills=persona.bills,
        weekly_spend=average_week(past, as_of),
        transactions=tuple(past),
    )
    return Customer(persona.name, persona.about, profile, tuple(later))


def _bills(*bills: tuple[str, int, int]) -> tuple[Bill, ...]:
    return tuple(Bill(name=name, amount_pence=pence, day=day) for name, pence, day in bills)


FOOD_SHOPS = ("Supermarket", "Corner shop", "Market stall")
NIGHTS_OUT = ("Cafe", "Takeaway", "Pub", "Cinema")
SHOPS = ("Clothes shop", "Online order", "Chemist")

PERSONAS = (
    Persona(
        name="Maya",
        about="Nurse, paid on the 28th",
        start_pence=120_00,
        pay_pence=2150_00,
        pay_every=PayEvery.MONTH,
        payday=28,
        bills=_bills(
            ("Rent", 825_00, 1),
            ("Council tax", 118_00, 5),
            ("Energy", 74_00, 12),
            ("Phone", 18_00, 15),
            ("Gym", 25_00, 20),
            ("Savings", 450_00, 29),
        ),
        habits=(
            Habit(Category.GROCERIES, FOOD_SHOPS, 2.2, 24_00),
            Habit(Category.TRAVEL, ("Bus", "Train"), 4, 5_60, weekdays_only=True),
            Habit(Category.GOING_OUT, NIGHTS_OUT, 2, 16_00),
            Habit(Category.SHOPPING, SHOPS, 0.8, 28_00),
        ),
    ),
    Persona(
        name="Tom",
        about="Student with a part-time job, paid every Friday",
        start_pence=90_00,
        pay_pence=180_00,
        pay_every=PayEvery.WEEK,
        payday=date(2025, 1, 3),
        pay_varies=0.15,
        bills=_bills(("Rent", 390_00, 3), ("Phone", 12_00, 18), ("Music", 6_00, 24)),
        habits=(
            Habit(Category.GROCERIES, FOOD_SHOPS, 2, 14_00),
            Habit(Category.TRAVEL, ("Bus",), 3, 3_50, weekdays_only=True),
            Habit(Category.GOING_OUT, NIGHTS_OUT, 2, 11_00),
            Habit(Category.SHOPPING, SHOPS, 0.5, 20_00),
        ),
    ),
    Persona(
        name="Priya",
        about="Shop supervisor, paid every four weeks",
        start_pence=150_00,
        pay_pence=1640_00,
        pay_every=PayEvery.FOUR_WEEKS,
        payday=date(2025, 1, 10),
        bills=_bills(
            ("Rent", 690_00, 1),
            ("Council tax", 105_00, 3),
            ("Energy", 82_00, 9),
            ("Broadband", 29_00, 14),
            ("Phone", 22_00, 17),
            ("Car insurance", 48_00, 26),
            ("Savings", 170_00, 28),
        ),
        habits=(
            Habit(Category.GROCERIES, FOOD_SHOPS, 2.5, 26_00),
            Habit(Category.TRAVEL, ("Petrol station",), 0.6, 42_00),
            Habit(Category.GOING_OUT, NIGHTS_OUT, 1.5, 18_00),
            Habit(Category.SHOPPING, SHOPS, 0.7, 25_00),
        ),
    ),
    Persona(
        name="Dan",
        about="Warehouse worker, often overdrawn before payday",
        start_pence=-80_00,
        pay_pence=1800_00,
        pay_every=PayEvery.MONTH,
        payday=31,
        bills=_bills(
            ("Rent", 725_00, 1),
            ("Council tax", 121_00, 4),
            ("Loan", 90_00, 6),
            ("Energy", 96_00, 11),
            ("Car finance", 165_00, 16),
            ("Phone", 35_00, 21),
        ),
        habits=(
            Habit(Category.GROCERIES, FOOD_SHOPS, 2.5, 22_00),
            Habit(Category.TRAVEL, ("Petrol station",), 0.8, 38_00),
            Habit(Category.GOING_OUT, NIGHTS_OUT, 1.6, 15_00),
            Habit(Category.SHOPPING, SHOPS, 0.5, 24_00),
        ),
    ),
)
