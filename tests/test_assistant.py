"""Plays out conversations with a scripted AI, so these need no key and cost nothing.

Everything but the AI is real, including Anthropic's library. How well a real model
picks tools and words its answers is a separate question that these can't settle.
"""

import json
from datetime import date

import httpx2
import pytest
from anthropic import Anthropic

from money_assistant.assistant import MAX_TURNS, PASS_ON, UNSURE, ask
from money_assistant.calculations import CannotAnswer
from money_assistant.customers import PERSONAS, make_customer
from money_assistant.tools import Reason, for_the_api

MAYA = make_customer(PERSONAS[0], date(2026, 12, 15)).profile
COAT = "Can I afford an £80 coat?"


class ScriptedAI:
    """Gives the replies it's told to and remembers what it was sent."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.sent = []
        transport = httpx2.MockTransport(self.reply)
        self.client = Anthropic(api_key="test", http_client=httpx2.Client(transport=transport))

    def reply(self, request):
        self.sent.append(json.loads(request.content))
        stop_reason, content = self.replies.pop(0)
        message = {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-opus-5-6",
            "content": content,
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
        return httpx2.Response(200, json=message)

    def ask(self, question, profile=MAYA):
        return ask(profile, question, self.client)

    def tool_result(self):
        return self.sent[-1]["messages"][-1]["content"][0]


def says(text, stop_reason="end_turn"):
    return stop_reason, [{"type": "text", "text": text}]


def uses(tool, stop_reason="tool_use", **inputs):
    return stop_reason, [
        {"type": "thinking", "thinking": "", "signature": "signed"},
        {"type": "tool_use", "id": "call_1", "name": tool, "input": inputs},
    ]


def buys(price, name="coat", quantity=1):
    return uses("check_purchase", items=[{"name": name, "price": price, "quantity": quantity}])


def test_ai_explains_but_our_code_does_the_sums():
    ai = ScriptedAI(buys("80"), says("You'd still have between £73 and £253 left."))
    answer = ai.ask(COAT)
    assert answer.headline == "Yes, you should be fine until payday."
    assert answer.explanation == "You'd still have between £73 and £253 left."
    assert "Minus coat: £80.00" in answer.working
    assert "That leaves: £394.41" in answer.working


@pytest.mark.parametrize(
    "words",
    [
        "You'd have £300 left.",
        "That's 16% of your balance.",
        "You'd have £394.42 after bills.",
        "That's £80 now and £1,000 later.",
    ],
)
def test_an_explanation_with_a_made_up_number_is_dropped(words):
    answer = ScriptedAI(buys("80"), says(words)).ask(COAT)
    assert answer.explanation == ""
    assert answer.headline and answer.working


def test_the_ai_cannot_guess_a_price():
    ai = ScriptedAI(buys("999", name="iPhone"), says("How much is it, in figures?"))
    answer = ai.ask("Can I afford a new iPhone?")
    assert ai.tool_result()["is_error"]
    assert answer.explanation == "How much is it, in figures?"
    assert answer.headline == "" and answer.working == ()


def test_numbers_cannot_be_hidden_in_a_name():
    ai = ScriptedAI(buys("80", name="coat, was £200"), says("Sorry, could you say that again?"))
    assert ai.ask(COAT).working == ()


def test_our_code_multiplies_when_there_are_several():
    ai = ScriptedAI(buys("12.50", name="ticket", quantity=2), says("You should be fine."))
    answer = ai.ask("Can I get two tickets at £12.50 each?")
    assert "Minus 2 x ticket at £12.50 each: £25.00" in answer.working


@pytest.mark.parametrize(
    ("price", "quantity"), [("0", 1), ("-80", 1), ("80", 0), ("about 80", 1), ("80", -1)]
)
def test_odd_prices_and_quantities_are_sent_back(price, quantity):
    ai = ScriptedAI(buys(price, quantity=quantity), says("What does it cost?"))
    ai.ask("Can I afford 0 or 1 coats at £80?")
    assert ai.tool_result()["is_error"]


def test_the_ai_is_sent_as_little_as_possible():
    ai = ScriptedAI(buys("80"), says("You should be fine."))
    ai.ask(COAT)
    first, second = (json.dumps(request, ensure_ascii=False) for request in ai.sent)
    assert "499" not in first and "Gym" not in first
    assert "£499.41" in second and "Gym" in second
    # Not needed for this question, so never sent.
    for private in ("2,150", "2150", "Council tax", "Supermarket", "Takeaway"):
        assert private not in first + second


def test_spending_question():
    dates = {"start": "2026-11-01", "end": "2026-11-30"}
    ai = ScriptedAI(
        uses("past_spending", **dates, category="going_out", place=None),
        says("Most of us spend a bit on nights out."),
    )
    answer = ai.ask("How much did I spend going out last month?")
    assert answer.headline.endswith("on going out from 1 November 2026 to 30 November 2026.")
    assert answer.explanation


def test_typed_in_customers_are_told_why_spending_cannot_be_looked_up():
    typed_in = MAYA.model_copy(update={"transactions": ()})
    dates = {"start": "2026-11-01", "end": "2026-11-30"}
    ai = ScriptedAI(
        uses("past_spending", **dates, category=None, place=None),
        says("I'd need your transactions for that."),
    )
    answer = ai.ask("What did I spend last month?", typed_in)
    assert ai.tool_result()["content"].startswith("I can only look at past spending if")
    assert answer.explanation == "I'd need your transactions for that."


@pytest.mark.parametrize("reason", Reason)
def test_passing_on_uses_our_words_and_stops_there(reason):
    ai = ScriptedAI(uses("pass_on", reason=reason))
    answer = ai.ask("I can't pay my rent and I don't know what to do")
    assert answer.explanation == PASS_ON[reason]
    assert len(ai.sent) == 1


def test_two_lookups_are_both_shown():
    ai = ScriptedAI(uses("look_ahead"), buys("80"), says("You should be fine."))
    answer = ai.ask("How am I doing, and can I afford an £80 coat?")
    assert "likely to be about £254" in answer.headline
    assert "Yes, you should be fine" in answer.headline


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_nothing_from_an_unfinished_reply_is_used(stop_reason):
    _, half_a_call = buys("80")
    assert ScriptedAI((stop_reason, half_a_call)).ask(COAT).explanation == UNSURE

    cut_off = ScriptedAI(buys("80"), says("You should be", stop_reason)).ask(COAT)
    assert cut_off.explanation == ""
    assert cut_off.headline == "Yes, you should be fine until payday."


def test_gives_up_if_the_ai_goes_round_in_circles():
    ai = ScriptedAI(*[uses("look_ahead")] * (MAX_TURNS + 3))
    assert ai.ask("How am I doing?").headline
    assert len(ai.sent) == MAX_TURNS


def test_the_ai_gets_its_own_reply_back_unchanged():
    # The API rejects a conversation if the thinking blocks have been altered.
    call = buys("80")
    ai = ScriptedAI(call, says("You should be fine."))
    ai.ask(COAT)
    assert ai.sent[1]["messages"][1] == {"role": "assistant", "content": call[1]}


@pytest.mark.parametrize("question", ["", "   ", "a" * 501])
def test_empty_and_huge_questions_never_reach_the_ai(question):
    ai = ScriptedAI()
    with pytest.raises(CannotAnswer):
        ai.ask(question)
    assert ai.sent == []


def test_tools_only_use_schema_features_the_api_accepts():
    # Strict tools are refused outright if they contain any of these.
    schemas = json.dumps(for_the_api())
    for keyword in ("minimum", "maximum", "exclusiveMinimum", "oneOf", "multipleOf", "maxItems"):
        assert f'"{keyword}"' not in schemas
