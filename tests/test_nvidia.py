"""Checks the translation between Anthropic's format and the one NVIDIA uses."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import httpx2
import openai
import pytest
from fake_ai import completion, nvidia_client

from money_assistant import nvidia
from money_assistant.assistant import UNSURE, ask, connect
from money_assistant.calculations import CannotAnswer
from money_assistant.customers import PERSONAS, make_customer
from money_assistant.models import Strict

MAYA = make_customer(PERSONAS[0], date(2026, 12, 15)).profile
COAT = "Can I afford an £80 coat?"
QWEN = "qwen/qwen4-35b-a3b"
BUY_COAT = json.dumps({"items": [{"name": "coat", "price": "80", "quantity": 1}]})


def call(arguments, name="check_purchase"):
    return {"id": "a1", "type": "function", "function": {"name": name, "arguments": arguments}}


def talk(*replies, question=COAT):
    """Ask a question, get these replies, and return the answer and what was sent."""
    waiting, sent = list(replies), []

    def handle(request):
        sent.append(json.loads(request.content))
        return waiting.pop(0)

    return ask(MAYA, question, nvidia_client(handle), QWEN), sent


@pytest.mark.parametrize("finish_reason", ["tool_calls", "stop"])
def test_a_whole_conversation(finish_reason):
    explanation = "You'd still have between £73 and £253 left."
    answer, sent = talk(
        completion("", [call(BUY_COAT)], finish_reason=finish_reason), completion(explanation)
    )
    assert answer.headline == "Yes, you should be fine until payday."
    assert answer.explanation == explanation
    assert "That leaves: £394.41" in answer.working

    system, asked, picked, result = sent[1]["messages"]
    assert system["role"] == "system" and "Never work out a number yourself" in system["content"]
    assert asked == {"role": "user", "content": COAT}
    assert picked["role"] == "assistant"
    assert picked["tool_calls"][0]["id"] == result["tool_call_id"] == "a1"
    assert json.loads(picked["tool_calls"][0]["function"]["arguments"]) == json.loads(BUY_COAT)
    assert result["role"] == "tool" and "£394.41" in result["content"]


def test_only_settings_every_model_accepts_are_sent():
    # Kimi turns down a request that has anything extra in it, tools included.
    _, sent = talk(completion("How much is it?"))
    assert set(sent[0]) == {"model", "max_tokens", "messages", "stream", "tools"}
    assert sent[0]["stream"] is False
    for tool in sent[0]["tools"]:
        assert set(tool) == {"type", "function"}
        assert set(tool["function"]) == {"name", "description", "parameters"}


@pytest.mark.parametrize("arguments", ["{not json", "[]", "null", "80"])
def test_unreadable_arguments_are_sent_back_to_fix(arguments):
    answer, sent = talk(
        completion("", [call(arguments)]), completion("", [call(BUY_COAT)]), completion("Looks ok.")
    )
    assert "validation error" in sent[1]["messages"][-1]["content"]
    assert answer.headline == "Yes, you should be fine until payday."


@pytest.mark.parametrize("empty", [None, "None", "null"])
def test_the_word_none_means_empty(empty):
    # Nemotron does this, and we'd have looked for a shop called None.
    november = {"start": "2026-11-01", "end": "2026-11-30", "category": "groceries"}
    arguments = json.dumps(november | {"place": empty})
    answer, _ = talk(
        completion("", [call(arguments, name="past_spending")]),
        completion("Looks ok."),
        question="How much did I spend on food shopping last month?",
    )
    assert "on groceries from 1 November 2026" in answer.headline
    assert "£0.00" not in answer.headline


def test_no_arguments_is_fine_for_a_tool_that_needs_none():
    answer, _ = talk(completion("", [call("", name="look_ahead")]), completion("Looks ok."))
    assert answer.headline and answer.working


def test_a_reply_that_was_cut_off_is_not_used():
    answer, _ = talk(completion("", [call(BUY_COAT)], finish_reason="length"))
    assert answer.explanation == UNSURE


@pytest.mark.parametrize(
    "response",
    [
        httpx2.Response(401, json={"detail": "bad key"}),
        httpx2.Response(429, json={"detail": "slow down"}),
        httpx2.Response(202, json={}),
    ],
    ids=["bad key", "too many requests", "accepted but no answer"],
)
def test_no_answer_is_an_error_and_not_a_wrong_answer(response):
    with pytest.raises(openai.APIError):
        talk(response)


class Fruit(Strict):
    name: str


@pytest.mark.parametrize("text", ['{"name": "fig"}', 'Sure!\n```json\n{"name": "fig"}\n```'])
def test_json_is_found_and_checked(text):
    request = {"model": QWEN, "max_tokens": 10, "system": "Pick a fruit.", "messages": []}
    client = nvidia_client(lambda _: completion(text))
    assert client.parse(output_format=Fruit, **request).parsed_output == Fruit(name="fig")

    for wrong in ("", "fig", '{"name": 3}'):
        client = nvidia_client(lambda _, wrong=wrong: completion(wrong))
        with pytest.raises(ValueError):
            client.parse(output_format=Fruit, **request)


def test_requests_are_spaced_out():
    client = nvidia_client(lambda _: completion("Hi"), seconds_apart=0.1)
    request = {"model": QWEN, "max_tokens": 10, "system": "", "messages": []}
    start = time.monotonic()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: client.create(**request), range(4)))
    assert time.monotonic() - start >= 0.3


def test_the_model_name_decides_which_key_is_needed(monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    with pytest.raises(CannotAnswer, match="NVIDIA_API_KEY"):
        connect(QWEN)
    monkeypatch.setenv("NVIDIA_API_KEY", "pretend")
    assert isinstance(connect(QWEN), nvidia.Nvidia)
