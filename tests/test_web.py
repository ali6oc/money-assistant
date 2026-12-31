"""Tests the website's server. The AI is scripted, so nothing is sent or charged."""

from collections import Counter
from datetime import date, datetime, timedelta
from threading import BoundedSemaphore
from zoneinfo import ZoneInfo

import httpx2
import pytest
from fake_ai import fake_client, nvidia_client, says, uses
from fastapi.testclient import TestClient

from money_assistant import web

INKLING = "thinkingmachines/inkling-2-small"
TODAY = datetime.now(ZoneInfo("Europe/London")).date()
MAYA = {"example": "maya"}


@pytest.fixture
def site(monkeypatch):
    """The site with a scripted Claude behind it."""
    monkeypatch.setenv("MONEY_ASSISTANT_MODEL", "claude-haiku-5-5")
    replies = [
        uses("check_purchase", items=[{"name": "coat", "price": "80", "quantity": 1}]),
        says("You should have a bit left over."),
    ]
    use_ai(monkeypatch, fake_client(lambda request: replies[len(request["messages"]) > 1]))
    web.asked.clear()
    return TestClient(web.app, raise_server_exceptions=False)


def use_ai(monkeypatch, client):
    monkeypatch.setattr(web, "ai", lambda: client)


def typed_in(**changes):
    numbers = {
        "balance": "640.20",
        "payday": str(TODAY + timedelta(days=12)),
        "weekly_spend": {"groceries": "50", "going_out": "30"},
        "bills": [{"name": "Phone", "amount": "18", "day": (TODAY + timedelta(days=3)).day}],
    }
    return {"typed_in": numbers | changes}


def test_look_ahead_for_an_example(site):
    shown = site.post("/api/look-ahead", json=MAYA).json()
    assert shown["headline"].endswith("about £254.")
    assert "Balance today: £499.41" in shown["working"]
    assert shown["range"]["low_pence"] < shown["range"]["likely_pence"]
    assert (shown["range"]["low"], shown["range"]["verdict"]) == ("£153", "yes")


def test_check_a_price_with_typed_in_numbers(site):
    price = {"who": typed_in(), "price": "£100", "name": "Shoes"}
    shown = site.post("/api/check-price", json=price).json()
    assert "Balance today: £640.20" in shown["working"]
    assert "Minus Shoes: £100.00" in shown["working"]
    assert any(line.startswith("Minus Phone on") for line in shown["working"])


def test_the_range_takes_the_price_off(site):
    before = site.post("/api/look-ahead", json=MAYA).json()["range"]
    after = site.post("/api/check-price", json={"who": MAYA, "price": "80"}).json()["range"]
    for end in ("low_pence", "likely_pence", "high_pence"):
        assert after[end] == before[end] - 80_00


def test_overdrawn_counts_as_below_zero(site):
    shown = site.post("/api/look-ahead", json=typed_in(balance="20", overdrawn=True)).json()
    assert "Balance today: -£20.00" in shown["working"]


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"balance": "loads"}, "Your balance should be an amount"),
        ({"balance": "100001"}, "Your balance should be between"),
        ({"weekly_spend": {"going_out": "-5"}}, "Going out should be between"),
        ({"bills": [{"name": "Rent", "amount": "0", "day": 1}]}, "Rent should be between"),
        ({"payday": str(TODAY)}, "Your next payday should be"),
        ({"payday": str(TODAY + timedelta(days=36))}, "Your next payday should be"),
        ({"weekly_spend": {}}, "I need a rough idea"),
    ],
)
def test_mistakes_say_which_box_to_fix(site, changes, problem):
    reply = site.post("/api/look-ahead", json=typed_in(**changes))
    assert reply.status_code == 400
    assert reply.json()["problem"].startswith(problem)


@pytest.mark.parametrize("extra", ["name", "email", "account_number", "transactions"])
def test_anything_we_do_not_ask_for_is_refused(site, extra):
    assert site.post("/api/look-ahead", json=typed_in(**{extra: "x"})).status_code == 422


def test_only_everyday_spending_can_be_weekly(site):
    reply = site.post("/api/look-ahead", json=typed_in(weekly_spend={"bills": "50"}))
    assert reply.status_code == 422


def test_ask_a_question(site):
    asked = {"who": MAYA, "question": "Can I afford an £80 coat?"}
    answer = site.post("/api/ask", json=asked).json()
    assert answer["headline"] == "You should be fine until payday."
    assert answer["explanation"] == "You should have a bit left over."
    assert "Minus coat: £80.00" in answer["working"]
    assert answer["by_ai"]


def test_nvidia_never_sees_a_real_persons_numbers(site, monkeypatch):
    def refuse(request):
        pytest.fail("something was sent to NVIDIA")

    monkeypatch.setenv("MONEY_ASSISTANT_MODEL", INKLING)
    use_ai(monkeypatch, nvidia_client(refuse))
    assert site.get("/api/setup").json()["asking"] == "examples"
    reply = site.post("/api/ask", json={"who": typed_in(), "question": "Can I afford a £5 pie?"})
    assert reply.status_code == 400
    # Checking a price is only our own code, so that still works.
    price = {"who": typed_in(), "price": "5"}
    assert site.post("/api/check-price", json=price).status_code == 200


def test_prices_still_work_without_a_key(site, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setenv("MONEY_ASSISTANT_MODEL", INKLING)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    assert site.get("/api/setup").json()["asking"] == "nobody"
    reply = site.post("/api/ask", json={"who": MAYA, "question": "Hi"})
    assert reply.json()["problem"].startswith("Questions aren't switched on")
    assert site.post("/api/check-price", json={"who": MAYA, "price": "5"}).status_code == 200


def test_there_is_a_daily_limit_on_questions(site, monkeypatch):
    monkeypatch.setattr(web, "QUESTIONS_A_DAY", 2)
    asked = {"who": MAYA, "question": "Can I afford an £80 coat?"}
    statuses = [site.post("/api/ask", json=asked).status_code for _ in range(3)]
    assert statuses == [200, 200, 400]


def test_one_visitor_cannot_use_up_all_the_questions(site, monkeypatch):
    monkeypatch.setattr(web, "QUESTIONS_EACH", 1)
    yesterday = TODAY - timedelta(days=1)
    web.asked[yesterday] = Counter({"203.0.113.1": 1})

    def status(visitor):
        asked = {"who": MAYA, "question": "Can I afford an £80 coat?"}
        return site.post("/api/ask", json=asked, headers={"x-real-ip": visitor}).status_code

    assert [status("203.0.113.1"), status("203.0.113.1"), status("203.0.113.2")] == [200, 400, 200]
    assert yesterday not in web.asked


def test_a_stuck_ai_leaves_room_to_check_prices(site, monkeypatch):
    monkeypatch.setattr(web, "waiting", BoundedSemaphore(1))
    asked = {"who": MAYA, "question": "Can I afford an £80 coat?"}
    with web.waiting:  # someone else's question is taking a while
        assert site.post("/api/ask", json=asked).status_code == 400
        assert site.post("/api/check-price", json={"who": MAYA, "price": "80"}).status_code == 200
    # Each question gives its place back, so asking twice works.
    assert [site.post("/api/ask", json=asked).status_code for _ in range(2)] == [200, 200]


def test_a_broken_ai_gets_a_plain_message(site, monkeypatch):
    use_ai(monkeypatch, nvidia_client(lambda request: httpx2.Response(500, json={})))
    reply = site.post("/api/ask", json={"who": MAYA, "question": "Can I afford an £80 coat?"})
    assert reply.status_code == 503
    assert reply.json()["problem"].startswith("The AI isn't answering")


def test_the_page_loads_and_only_runs_our_own_files(site):
    page = site.get("/")
    assert "Can I afford it before payday?" in page.text
    assert page.headers["content-security-policy"].startswith("default-src 'self'")
    assert "<script src=" in page.text and "http://" not in page.text
    for file in ("style.css", "app.js", "icon.svg"):
        assert site.get(f"/{file}").status_code == 200


def test_answers_are_never_cached(site):
    assert site.post("/api/look-ahead", json=MAYA).headers["cache-control"] == "no-store"


def test_examples_are_from_their_own_day():
    assert web.EXAMPLES["maya"].profile.as_of == date(2026, 12, 15)
