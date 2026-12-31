"""Ask a real AI the test questions: python -m money_assistant.evals claude-haiku-5-5

This costs money, as every question goes to the AI. It asks 60 practice questions, which
are fine to look at while improving the assistant. Add --final for the other 40. Those are
for the score we report, so run them once at the end and don't tune anything to them.
"""

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from anthropic import APIError

from money_assistant.assistant import connect
from money_assistant.calculations import CannotAnswer
from money_assistant.evals.judge import JUDGE, check_the_judge
from money_assistant.evals.marking import mark, pick_questions
from money_assistant.evals.recorder import PRICES, Recorder
from money_assistant.evals.report import explanations, failures, summary


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="python -m money_assistant.evals")
    parser.add_argument("model", choices=PRICES)
    parser.add_argument("--final", action="store_true", help="ask the 40 kept-back questions")
    args = parser.parse_args()
    try:
        client = connect()
        judging = Recorder(client)
        judge_mistakes = check_the_judge(judging)
    except CannotAnswer as reason:
        sys.exit(str(reason))
    except APIError as error:
        sys.exit(f"Couldn't reach the AI, so nothing was tested: {error.message}")

    with ThreadPoolExecutor(4) as pool:
        questions = pick_questions(args.final)
        marks = list(pool.map(lambda pair: mark(*pair, client, args.model), questions))

    kind = "final" if args.final else "practice"
    title = f"# {args.model}, {kind} questions"
    results = [title, summary(marks, judge_mistakes, judging.cost(JUDGE))]
    results += [failures(marks, judge_mistakes)]
    print("\n\n".join(results))

    file = Path("results") / f"{args.model}-{kind}.md"
    file.parent.mkdir(exist_ok=True)
    file.write_text("\n\n".join([*results, explanations(marks)]) + "\n", encoding="utf-8")
    print(f"\nSaved to {file}")


if __name__ == "__main__":
    main()
