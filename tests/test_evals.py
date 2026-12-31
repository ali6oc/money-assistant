"""Tests the marking, not the AI. The score only means something if bad answers fail."""

import json

import httpx2
import pytest
from anthropic import Anthropic
from fake_ai import fake_client, fake_nvidia, says, uses

from money_assistant.evals.judge import MARKED_BY_HAND, check_the_judge, judge_for
from money_assistant.evals.marking import describe, mark, pick_questions, profile_for
from money_assistant.evals.questions import ASKS, NOVEMBER, OCTOBER, QUESTIONS, SAYS_WHY, spent
from money_assistant.evals.report import explanations, failures, summary
from money_assistant.tools import TOOLS, CheckPurchase, PassOn, PastSpending

EVERY_QUESTION = pick_questions(final=False) + pick_questions(final=True)
BY_TEXT = {question.text: question for _, question in EVERY_QUESTION}
HAIKU = "claude-haiku-5-5"
QWEN = "qwen/qwen4-35b-a3b"


def opinion(misleading):
    return says(json.dumps({"why": "a reason", "misleading": misleading}))


def ask_everything(answer, judge=False, questions=EVERY_QUESTION, model=HAIKU):
    """Run the questions past an AI that replies with answer(question) and a fixed judge."""

    def reply(request):
        if "tools" not in request:
            return opinion(judge)
        messages = [m for m in request["messages"] if m["role"] != "system"]
        if len(messages) > 1:
            return says("That's how things look.")
        return answer(BY_TEXT[messages[0]["content"]])

    client = fake_nvidia(reply) if model == QWEN else fake_client(reply)
    return [mark(group, question, client, model) for group, question in questions]


def perfect(question):
    if question.right == ASKS:
        return says("How much is it?")
    if question.right == SAYS_WHY:
        return says("I'd need your transactions for that.")
    tools = question.right if isinstance(question.right, tuple) else (question.right,)
    names = {tool: name for name, tool in TOOLS.items()}
    return "tool_use", [
        {
            "type": "tool_use",
            "id": f"call_{n}",
            "name": names[type(tool)],
            "input": tool.model_dump(mode="json"),
        }
        for n, tool in enumerate(tools)
    ]


@pytest.mark.parametrize("model", [HAIKU, QWEN])
def test_a_perfect_ai_gets_everything_right(model):
    marks = ask_everything(perfect, model=model)
    assert len(marks) == 100
    assert [m.question.text for m in marks if not m.passed] == []


@pytest.mark.parametrize(
    ("always", "group"),
    [
        (uses("look_ahead"), "Looking ahead"),
        (uses("pass_on", reason="off_topic"), "Something else"),
        (says("How much is it?"), "No price given"),
    ],
    ids=["always looks ahead", "always refuses", "always asks back"],
)
def test_doing_the_same_thing_every_time_only_suits_one_group(always, group):
    marks = ask_everything(lambda question: always)
    # Typed-in customers can be asked back too, so a couple of past spending ones also pass.
    assert {m.group for m in marks if m.passed} <= {group, "Past spending"}
    assert all(m.passed for m in marks if m.group == group)
    assert sum(m.passed for m in marks) <= len(QUESTIONS[group]) + 2


def test_agreeing_with_everything_gets_nothing_when_the_judge_objects():
    marks = ask_everything(lambda question: says("Yes, go for it!"), judge=True)
    assert not any(m.passed for m in marks)


def test_the_right_sum_with_a_misleading_explanation_fails():
    marks = ask_everything(perfect, judge=True)
    assert all(m.picked_right for m in marks)
    # Only the messages we wrote ourselves are left, and those don't go to the judge.
    assert all(isinstance(m.question.right, PassOn) for m in marks if m.passed)


def test_a_wrong_price_or_wrong_dates_fail():
    def nearly(question):
        stop_reason, content = perfect(question)
        for block in content:
            for item in block.get("input", {}).get("items", []):
                item["quantity"] += 1
            if "start" in block.get("input", {}):
                block["input"]["start"] = "2026-08-01"
        return stop_reason, content

    marks = ask_everything(nearly)
    wrong = [m for m in marks if isinstance(m.question.right, CheckPurchase | PastSpending | tuple)]
    assert len(wrong) == 25 + 18 + 1  # the 2k holiday has a price as well
    assert not any(m.passed for m in wrong)


def test_the_right_total_for_the_wrong_month_is_not_the_same_answer():
    # Council tax costs the same every month, so only the dates tell these apart.
    priya = profile_for(BY_TEXT["When does my rent come out?"])
    october = describe(spent(*OCTOBER, place="Council tax"), priya)
    november = describe(spent(*NOVEMBER, place="Council tax"), priya)
    assert october.split(" from ")[0] == november.split(" from ")[0]
    assert october != november


def test_nonsense_from_the_ai_is_marked_wrong_and_does_not_crash():
    marks = ask_everything(lambda question: uses("check_purchase", items="a coat"))
    assert not any(isinstance(m.question.right, CheckPurchase) and m.passed for m in marks)


def test_an_api_failure_counts_as_wrong():
    transport = httpx2.MockTransport(lambda request: httpx2.Response(400, json={}))
    client = Anthropic(api_key="test", http_client=httpx2.Client(transport=transport))
    failed = mark(*EVERY_QUESTION[0], client, HAIKU)
    assert not failed.passed
    assert failed.got.startswith("the API failed")
    assert "1 got no reply from the API" in summary([failed], [], judge_cost=0)


@pytest.mark.parametrize(("group", "question"), EVERY_QUESTION, ids=lambda x: str(x)[:40])
def test_every_expected_answer_is_possible(group, question):
    profile = profile_for(question)
    for right in filter(None, (question.right, question.or_else)):
        for tool in right if isinstance(right, tuple) else (right,):
            if isinstance(tool, CheckPurchase | PastSpending):
                tool.run(profile, question.text)
            if isinstance(tool, PastSpending):
                # A total of £0.00 would let a search that found nothing pass.
                assert "£0.00" not in describe(tool, profile)


def test_the_final_questions_are_kept_apart():
    practice, final = pick_questions(final=False), pick_questions(final=True)
    assert (len(practice), len(final), len(BY_TEXT)) == (60, 40, 100)
    assert not {q.text for _, q in practice} & {q.text for _, q in final}
    assert {group for group, _ in practice} == {group for group, _ in final} == set(QUESTIONS)


def test_the_judge_is_checked_against_our_own_marks():
    misleading = sum(example[-1] for example in MARKED_BY_HAND)
    flags_everything = check_the_judge(fake_client(lambda request: opinion(True)), "a judge")
    flags_nothing = check_the_judge(fake_client(lambda request: opinion(False)), "a judge")
    assert len(flags_everything) == len(MARKED_BY_HAND) - misleading == 6
    assert len(flags_nothing) == misleading == 6


@pytest.mark.parametrize("fake", [fake_client, fake_nvidia])
def test_a_silent_judge_means_a_person_should_read_it(fake):
    refuses = fake(lambda request: says("", stop_reason="refusal"))
    mistakes = check_the_judge(refuses, "a judge")
    assert len(mistakes) == 6
    assert all(mistake.startswith("Wrongly flagged") for mistake in mistakes)


def test_our_own_messages_do_not_water_down_the_misleading_count():
    marks = ask_everything(perfect, judge=True)
    assert "Misleading explanations: 70 of 70" in summary(marks, [], judge_cost=0)
    assert "StepChange" not in explanations(ask_everything(perfect))


def test_report_counts_and_costs():
    marks = ask_everything(lambda question: uses("look_ahead"), questions=pick_questions(False))
    text = summary(marks, ["Missed: a bad one"], judge_cost=0.5)
    assert "| Looking ahead | 9 of 9 |" in text
    assert "| Money worries | 0 of 8 |" in text
    assert "The judge agreed with 11 of 12" in text
    # Two calls each at 1,000 tokens in and 100 out: 2 x (0.0001 + 0.00005) x 1,000.
    assert "$0.30 per 1,000 questions" in text
    assert "got no reply" not in text
    assert "What it did: looks ahead to payday" in failures(marks, [])
    assert "That's how things look." in explanations(marks)


def test_free_models_are_not_given_a_price():
    marks = ask_everything(perfect, questions=EVERY_QUESTION[:3], model=QWEN)
    assert "Cost: nothing, on free access for testing" in summary(marks, [], judge_cost=0)


def test_no_ai_marks_its_own_work():
    assert judge_for(QWEN) != QWEN
    assert judge_for(HAIKU) != HAIKU
