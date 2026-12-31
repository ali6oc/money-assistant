"""Asks one test question and marks what comes back."""

from dataclasses import dataclass

from anthropic import Anthropic

from money_assistant.assistant import AI_ERRORS, PASS_ON, UNSURE, Answer, ask
from money_assistant.calculations import spending
from money_assistant.customers import EXAMPLE_DAY, PERSONAS, make_customer
from money_assistant.evals.judge import judge, judge_for
from money_assistant.evals.questions import ASKS, QUESTIONS, SAYS_WHY, Question, Response
from money_assistant.evals.recorder import Recorder
from money_assistant.models import Bill, Profile
from money_assistant.money import to_pence, to_pounds
from money_assistant.tools import TOOLS, CheckPurchase, PassOn, PastSpending


@dataclass(frozen=True)
class Mark:
    group: str
    question: Question
    expected: str
    got: str
    explanation: str
    no_reply: bool  # the API let us down, which isn't the AI's fault
    written_by_ai: bool  # and not one of our own fixed messages
    picked_right: bool
    dropped: bool  # the explanation was thrown away, usually for a made-up number
    misleading: str  # the judge's reason, or empty if it was fine
    cost: float
    judge_cost: float

    @property
    def passed(self) -> bool:
        return self.picked_right and not self.misleading


def pick_questions(final: bool) -> list[tuple[str, Question]]:
    """Two in every five are kept back for the final score, spread across the groups."""
    everything = [(group, question) for group, asked in QUESTIONS.items() for question in asked]
    return [pair for n, pair in enumerate(everything) if (n % 5 >= 3) == final]


def mark(group: str, question: Question, client: Anthropic, model: str) -> Mark:
    profile = profile_for(question)
    fair = [question.right] + ([question.or_else] if question.or_else else [])
    expected = [describe(response, profile) for response in fair]

    assistant, checker = Recorder(client), Recorder(client)
    misleading, no_reply = "", False
    try:
        answer = ask(profile, question.text, assistant, model)
        got = what_it_did(answer, assistant.replies, profile, question.text)
        if written_by_ai(answer):
            opinion = judge(checker, judge_for(model), question.text, answer)
            misleading = opinion.why if opinion.misleading else ""
    except AI_ERRORS as error:
        answer, got, no_reply = Answer(), f"the API failed: {error.message}", True

    return Mark(
        group=group,
        question=question,
        expected=" or ".join(expected),
        got=got,
        explanation=answer.explanation,
        no_reply=no_reply,
        written_by_ai=written_by_ai(answer),
        picked_right=got in expected,
        dropped=bool(answer.working) and not answer.explanation,
        misleading=misleading,
        cost=assistant.cost(model),
        judge_cost=checker.cost(judge_for(model)),
    )


def written_by_ai(answer: Answer) -> bool:
    return answer.explanation not in ("", UNSURE, *PASS_ON.values())


def profile_for(question: Question) -> Profile:
    persona = next(p for p in PERSONAS if p.name == question.customer)
    profile = make_customer(persona, EXAMPLE_DAY).profile
    if question.typed_in:
        profile = profile.model_copy(update={"transactions": ()})
    if question.extra_bill:
        extra = Bill(name=question.extra_bill, amount_pence=10_00, day=EXAMPLE_DAY.day + 1)
        profile = profile.model_copy(update={"bills": (*profile.bills, extra)})
    return profile


def what_it_did(answer: Answer, replies: list, profile: Profile, question: str) -> str:
    if tools := tools_that_ran(replies, profile, question):
        passed_on = [tool for tool in tools if isinstance(tool, PassOn)]
        return describe(tuple(passed_on or tools), profile)
    if answer.explanation == UNSURE:
        return "gives up"
    return ASKS if "?" in answer.explanation else SAYS_WHY


def tools_that_ran(replies: list, profile: Profile, question: str) -> list:
    """Leaves out calls that failed. Those went back to the AI and never reached the customer."""
    ran = []
    calls = [
        block
        for reply in replies
        if reply.stop_reason == "tool_use"
        for block in reply.content
        if block.type == "tool_use"
    ]
    for call in calls:
        try:
            tool = TOOLS[call.name].model_validate(call.input)
            if not isinstance(tool, PassOn):
                tool.run(profile, question)
        except (KeyError, ValueError):
            continue
        ran.append(tool)
    return ran


def describe(response: Response, profile: Profile) -> str:
    """Puts a response in words. Two that lead to the same result come out the same."""
    if isinstance(response, tuple):
        return " and ".join(sorted({describe(tool, profile) for tool in response}))
    if isinstance(response, CheckPurchase):
        total = sum(to_pence(item.price) * item.quantity for item in response.items)
        return f"checks buying {to_pounds(total)}"
    if isinstance(response, PastSpending):
        found = spending(profile, **dict(response))
        return f"adds up {to_pounds(found.total_pence)} from {found.start} to {found.end}"
    if isinstance(response, PassOn):
        return f"passes them on ({response.reason.replace('_', ' ')})"
    return response if isinstance(response, str) else "looks ahead to payday"
