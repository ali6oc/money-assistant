"""Ask a real AI the test questions.

    python -m money_assistant.evals thinkingmachines/inkling-2-small   on NVIDIA, free
    python -m money_assistant.evals claude-haiku-5-5                   costs money

It asks 60 practice questions, which are fine to look at while improving the assistant.
Add --final for the other 40. Those are for the score we report, so run them once at the
end and don't tune anything to them.
"""

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from money_assistant.assistant import AI_ERRORS, connect, on_nvidia
from money_assistant.calculations import CannotAnswer
from money_assistant.evals.judge import check_the_judge, judge_for
from money_assistant.evals.marking import mark, pick_questions
from money_assistant.evals.recorder import PRICES, Recorder
from money_assistant.evals.report import explanations, failures, summary


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="python -m money_assistant.evals")
    parser.add_argument("model", help=f"{', '.join(PRICES)}, or any chat model on NVIDIA")
    parser.add_argument("--final", action="store_true", help="ask the 40 kept-back questions")
    args = parser.parse_args()
    if args.model not in PRICES and not on_nvidia(args.model):
        parser.error(f"I don't know {args.model}. Try one of: {', '.join(PRICES)}")
    try:
        client = connect(args.model)
        judging = Recorder(client)
        judge_mistakes = check_the_judge(judging, judge_for(args.model))
    except CannotAnswer as reason:
        sys.exit(str(reason))
    except AI_ERRORS as error:
        sys.exit(f"Couldn't reach the AI, so nothing was tested: {error.message}")

    with ThreadPoolExecutor(4) as pool:
        questions = pick_questions(args.final)
        marks = list(pool.map(lambda pair: mark(*pair, client, args.model), questions))
    for n, unanswered in enumerate(marks):
        if unanswered.no_reply:  # the API was probably busy, so it gets one more go
            marks[n] = mark(*questions[n], client, args.model)
    if all(m.no_reply for m in marks):
        sys.exit(f"None of the questions got a reply, so there's no score: {marks[0].got}")

    kind = "final" if args.final else "practice"
    title = f"# {args.model}, {kind} questions"
    results = [title, summary(marks, judge_mistakes, judging.cost(judge_for(args.model)))]
    results += [failures(marks, judge_mistakes)]
    print("\n\n".join(results))

    file = Path("results") / f"{args.model.split('/')[-1]}-{kind}.md"
    file.parent.mkdir(exist_ok=True)
    file.write_text("\n\n".join([*results, explanations(marks)]) + "\n", encoding="utf-8")
    print(f"\nSaved to {file}")


if __name__ == "__main__":
    main()
