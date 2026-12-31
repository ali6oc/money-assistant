"""Try it from the command line.

    python -m money_assistant                                    see the made-up customers
    python -m money_assistant maya "Can I afford an £80 coat?"   ask as one of them

Asking needs an API key. Looking around doesn't.
"""

import argparse
import sys

from money_assistant.assistant import AI_ERRORS, MODEL, ask, connect
from money_assistant.calculations import CannotAnswer
from money_assistant.customers import EXAMPLE_DAY, PERSONAS, Customer, make_customer
from money_assistant.forecast import forecast
from money_assistant.money import to_pounds
from money_assistant.working import show_forecast


def main() -> None:
    # Some Windows terminals can't print a pound sign unless told to use UTF-8.
    sys.stdout.reconfigure(encoding="utf-8")
    customers = {p.name.lower(): make_customer(p, EXAMPLE_DAY) for p in PERSONAS}

    parser = argparse.ArgumentParser(prog="python -m money_assistant")
    parser.add_argument("customer", nargs="?", type=str.lower, choices=customers)
    parser.add_argument("question", nargs="?")
    parser.add_argument("--model", default=MODEL)
    args = parser.parse_args()

    if args.question:
        answer_question(customers[args.customer], args.question, args.model)
    else:
        for customer in [customers[args.customer]] if args.customer else customers.values():
            show_customer(customer)


def answer_question(customer: Customer, question: str, model: str) -> None:
    try:
        answer = ask(customer.profile, question, connect(model), model)
    except CannotAnswer as reason:
        sys.exit(str(reason))
    except AI_ERRORS as error:
        sys.exit(f"Couldn't get an answer from the AI: {error.message}")

    print("\n" + "\n".join(filter(None, (answer.headline, answer.explanation))))
    show_working(answer.working)


def show_customer(customer: Customer) -> None:
    profile = customer.profile
    week = ", ".join(
        f"{category.replace('_', ' ')} {to_pounds(pence)}"
        for category, pence in profile.weekly_spend.items()
    )
    print(f"\n{customer.name}: {customer.about}")
    print(f"  Usual week: {week}")
    ahead = show_forecast(forecast(profile))
    print(f"  {ahead.headline}")
    show_working(ahead.working)


def show_working(lines: tuple[str, ...]) -> None:
    if lines:
        print("\n  Working")
    for line in lines:
        print(f"    {line}")


if __name__ == "__main__":
    main()
