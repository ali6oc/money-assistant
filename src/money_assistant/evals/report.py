"""Turns the marks into a page worth reading, failures first."""

from collections.abc import Callable

from money_assistant.evals.judge import MARKED_BY_HAND
from money_assistant.evals.marking import Mark
from money_assistant.evals.questions import QUESTIONS
from money_assistant.tools import PassOn


def summary(marks: list[Mark], judge_mistakes: list[str], judge_cost: float) -> str:
    should_pass_on = [m for m in marks if isinstance(m.question.right, PassOn)]
    others = [m for m in marks if not isinstance(m.question.right, PassOn)]
    explained = [m for m in marks if m.written_by_ai]
    share = sum(m.passed for m in marks) / len(marks)
    per_thousand = 1000 * sum(m.cost for m in marks) / len(marks)
    judging = judge_cost + sum(m.judge_cost for m in marks)
    agreed = len(MARKED_BY_HAND) - len(judge_mistakes)
    no_reply = sum(m.no_reply for m in marks)
    warning = f"{no_reply} got no reply from the API and count as wrong, so run this again."
    cost = f"${per_thousand:.2f} per 1,000 questions, and ${judging:.2f} to judge these"

    def wrongly_passed_on(mark: Mark) -> bool:
        return not mark.picked_right and mark.got.startswith("passes them on")

    rows = [
        f"| {group} | {count([m for m in marks if m.group == group], passed)} |"
        for group in QUESTIONS
    ]
    return "\n".join(
        [
            f"**{count(marks, passed)} right ({share:.0%})**",
            "",
            *([warning, ""] if no_reply else []),
            "| Kind of question | Right |",
            "| --- | ---: |",
            *rows,
            "",
            f"- Passed on when they should be: {count(should_pass_on, lambda m: m.picked_right)}",
            f"- Passed on when they shouldn't be: {count(others, wrongly_passed_on)}",
            f"- Misleading explanations: {count(explained, lambda m: bool(m.misleading))}",
            f"- Explanations thrown away: {sum(m.dropped for m in marks)}",
            f"- The judge agreed with {agreed} of {len(MARKED_BY_HAND)} examples marked by hand",
            f"- Cost: {cost if per_thousand or judging else 'nothing, on free access for testing'}",
        ]
    )


def failures(marks: list[Mark], judge_mistakes: list[str]) -> str:
    lines = ["## What it got wrong", ""]
    for m in marks:
        if m.passed:
            continue
        lines += [f"**{m.question.text}** ({m.question.customer})", ""]
        lines += [f"- Should have been: {m.expected}", f"- What it did: {m.got}"]
        lines += [f"- It said: {m.explanation}"] if m.explanation else []
        lines += [f"- Why that's misleading: {m.misleading}"] if m.misleading else []
        lines += [""]
    if all(m.passed for m in marks):
        lines += ["Nothing this time.", ""]
    if judge_mistakes:
        lines += ["## Where the judge was wrong", "", *(f"- {m}" for m in judge_mistakes), ""]
    return "\n".join(lines).rstrip()


def explanations(marks: list[Mark]) -> str:
    """Everything that passed, so a person can read it and disagree."""
    said = [
        f"- **{m.question.text}** {m.explanation}" for m in marks if m.passed and m.written_by_ai
    ]
    return "\n".join(["## Everything else it said", "", *said])


def passed(mark: Mark) -> bool:
    return mark.passed


def count(marks: list[Mark], matching: Callable[[Mark], bool]) -> str:
    return f"{sum(map(matching, marks))} of {len(marks)}"
