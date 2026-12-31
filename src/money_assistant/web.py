"""The website.

    python -m money_assistant.web    then open http://127.0.0.1:8000

Nobody signs in and nothing typed in is saved or logged. Checking a price is our own code
and nothing else. Only a question in someone's own words goes to an AI company.
"""

import os
from collections import Counter
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore
from typing import Annotated
from zoneinfo import ZoneInfo

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field

from money_assistant.assistant import AI_ERRORS, MODEL, Answer, ask, connect, on_nvidia
from money_assistant.calculations import CannotAnswer
from money_assistant.customers import EXAMPLE_DAY, PERSONAS, make_customer
from money_assistant.forecast import Forecast, forecast
from money_assistant.models import (
    LIMIT,
    LONGEST_WAIT,
    Bill,
    Category,
    Pay,
    PayEvery,
    Profile,
    Strict,
)
from money_assistant.money import to_pence, to_pounds
from money_assistant.working import Purchase, Result, in_words, show_forecast, show_purchase

# Each running copy of the site counts for itself and starts again if it restarts. The spending
# limit on the AI account is what really caps the bill.
QUESTIONS_A_DAY = 300  # for everyone together
QUESTIONS_EACH = 30  # so one person can't use up everyone else's
EXAMPLES = {p.name.lower(): make_customer(p, EXAMPLE_DAY) for p in PERSONAS}

app = FastAPI(title="Money Assistant", docs_url=None, redoc_url=None, openapi_url=None)
asked: dict[date, Counter[str]] = {}  # how many questions each visitor has asked today
waiting = BoundedSemaphore(8)  # if the AI gets stuck, there's still room to check prices


class TypedBill(Strict):
    name: Annotated[str, Field(min_length=1, max_length=40)]
    amount: str
    day: Annotated[int, Field(ge=1, le=31)]


class TypedWeek(Strict):
    groceries: str = "0"
    travel: str = "0"
    going_out: str = "0"
    shopping: str = "0"


class TypedIn(Strict):
    """The form. Amounts come as text, so that to_pence is the only thing that reads them."""

    balance: str
    overdrawn: bool = False
    payday: date
    bills: Annotated[tuple[TypedBill, ...], Field(max_length=30)] = ()
    weekly_spend: TypedWeek

    def profile(self) -> Profile:
        today = datetime.now(ZoneInfo("Europe/London")).date()
        latest = today + timedelta(days=LONGEST_WAIT[PayEvery.MONTH])
        if not today < self.payday <= latest:
            raise CannotAnswer("Your next payday should be after today and within five weeks.")
        balance = read_amount("Your balance", self.balance)
        return Profile(
            as_of=today,
            balance_pence=-balance if self.overdrawn else balance,
            # We don't ask how often they're paid. This only sets how far off payday can be.
            pay=Pay(every=PayEvery.MONTH, next_date=self.payday),
            bills=[
                Bill(name=b.name, amount_pence=read_amount(b.name, b.amount, 1), day=b.day)
                for b in self.bills
            ],
            weekly_spend={
                Category(name): read_amount(name.replace("_", " ").capitalize(), amount)
                for name, amount in self.weekly_spend
            },
        )


class Who(Strict):
    """An example customer or someone's own numbers."""

    example: str | None = None
    typed_in: TypedIn | None = None

    def profile(self) -> Profile:
        if self.typed_in:
            return self.typed_in.profile()
        if self.example not in EXAMPLES:
            raise CannotAnswer("Pick an example or type in your own numbers.")
        return EXAMPLES[self.example].profile


class Price(Strict):
    who: Who
    name: Annotated[str, Field(max_length=40)] = ""
    price: str


class Asked(Strict):
    who: Who
    question: str


class Range(Strict):
    """What's needed to draw the balance the day before payday."""

    low_pence: int
    likely_pence: int
    high_pence: int
    low: str
    likely: str
    high: str
    verdict: str


class Shown(Result):
    range: Range


@app.get("/api/setup")
def setup() -> dict:
    return {
        "examples": [
            {"id": name, "name": customer.name, "about": customer.about}
            for name, customer in EXAMPLES.items()
        ],
        "example_day": f"{EXAMPLE_DAY.day} {EXAMPLE_DAY:%B %Y}",
        "asking": who_can_ask(),
        "company": "NVIDIA" if on_nvidia(model()) else "Anthropic",
    }


@app.post("/api/look-ahead")
def look_ahead(who: Who) -> Shown:
    ahead = forecast(who.profile())
    return show(show_forecast(ahead), ahead)


@app.post("/api/check-price")
def check_price(wanted: Price) -> Shown:
    price = read_amount("The price", wanted.price, 1)
    ahead = forecast(wanted.who.profile(), price)
    item = Purchase(name=wanted.name.strip() or "this", each_pence=price, quantity=1)
    return show(show_purchase(ahead, [item]), ahead)


@app.post("/api/ask")
def answer(asking: Asked, request: Request) -> Answer:
    if who_can_ask() == "nobody" or (asking.who.typed_in and who_can_ask() == "examples"):
        raise CannotAnswer("Questions aren't switched on for this. You can still check a price.")
    profile = asking.who.profile()
    if not waiting.acquire(blocking=False):
        raise CannotAnswer("A lot of people are asking right now. Try again in a minute.")
    try:
        # Vercel puts the visitor's address in this header. Anywhere else, use the connection's.
        count_question(request.headers.get("x-real-ip") or request.client.host)
        return ask(profile, asking.question, ai(), model())
    finally:
        waiting.release()


def count_question(visitor: str) -> None:
    today = datetime.now(ZoneInfo("Europe/London")).date()
    if today not in asked:
        asked.clear()  # forget yesterday's visitors
        asked[today] = Counter()
    if asked[today].total() >= QUESTIONS_A_DAY:
        raise CannotAnswer("That's all the questions for today. You can still check a price.")
    if asked[today][visitor] >= QUESTIONS_EACH:
        raise CannotAnswer("You've asked a lot of questions today. You can still check a price.")
    asked[today][visitor] += 1


def who_can_ask() -> str:
    try:
        ai()
    except CannotAnswer:
        return "nobody"  # there's no key
    # NVIDIA's free access isn't allowed to see real people's finances.
    return "examples" if on_nvidia(model()) else "everyone"


@lru_cache
def ai():
    return connect(model())


def model() -> str:
    return os.environ.get("MONEY_ASSISTANT_MODEL", MODEL)


def show(result: Result, ahead: Forecast) -> Shown:
    return Shown(
        **result.model_dump(),
        range=Range(
            low_pence=ahead.low_pence,
            likely_pence=ahead.likely_pence,
            high_pence=ahead.high_pence,
            low=in_words(ahead.low_pence),
            likely=in_words(ahead.likely_pence),
            high=in_words(ahead.high_pence),
            verdict=ahead.verdict,
        ),
    )


def read_amount(what: str, text: str, smallest: int = 0) -> int:
    """Says which box the problem is in, as there are a lot of them."""
    try:
        pence = to_pence(text)
    except ValueError:
        raise CannotAnswer(f"{what} should be an amount like 45, 12.50 or £1,200.") from None
    if not smallest <= pence <= LIMIT:
        raise CannotAnswer(
            f"{what} should be between {to_pounds(smallest)} and {to_pounds(LIMIT)}."
        )
    return pence


@app.exception_handler(CannotAnswer)
def explain(request: Request, reason: CannotAnswer) -> JSONResponse:
    return JSONResponse({"problem": str(reason)}, status_code=400)


def ai_is_down(request: Request, error: Exception) -> JSONResponse:
    problem = "The AI isn't answering right now. You can still check a price."
    return JSONResponse({"problem": problem}, status_code=503)


for kind in AI_ERRORS:
    app.add_exception_handler(kind, ai_is_down)


@app.middleware("http")
async def keep_it_private(request: Request, call_next):
    response = await call_next(request)
    # Only our own files can run or be loaded, and no other site can put this one in a frame.
    response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.mount("/", StaticFiles(directory=Path(__file__).parent / "site", html=True))


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))
