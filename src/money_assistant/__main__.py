"""Try it from the command line.

    python -m money_assistant                                    see the made-up customers
    python -m money_assistant maya "Can I afford an £80 coat?"   ask as one of them

Asking needs an Anthropic API key. Looking around doesn't.
"""

import argparse
import sys
from datetime import date

from anthropic import Anthropic, APIError

from money_assistant.assistant import ask
from money_assistant.calculations import CannotAnswer
from money_assistant.customers import PERSONAS, Customer, make_customer
from money_assistant.forecast import forecast
from money_assistant.money import to_pounds
from money_assistant.working import show_forecast

EXAMPLE_DAY = date(2026, 12, 15)


def main() -> None:
    # Some Windows terminals can't print a pound sign unless told to use UTF-8.
    sys.stdout.reconfigure(encoding="utf-8")
    customers = {p.name.lower(): make_customer(p, EXAMPLE_DAY) for p in PERSONAS}

    parser = argparse.ArgumentParser(prog="python -m money_assistant")
    parser.add_argument("customer", nargs="?", type=str.lower, choices=customers)
    parser.add_argument("question", nargs="?")
    args = parser.parse_args()

    if args.question:
        answer_question(customers[args.customer], args.question)
    else:
        for customer in [customers[args.customer]] if args.customer else customers.values():
            show_customer(customer)


def answer_question(customer: Customer, question: str) -> None:
    client = Anthropic(timeout=30)
    if not (client.api_key or client.auth_token or client.credentials):
        sys.exit("Set ANTHROPIC_API_KEY to ask questions. The README says how.")
    try:
        answer = ask(customer.profile, question, client)
    except CannotAnswer as reason:
        sys.exit(str(reason))
    except APIError as error:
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
