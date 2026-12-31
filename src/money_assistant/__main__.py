"""Print the made-up customers: python -m money_assistant"""

import sys
from datetime import date

from money_assistant.customers import PERSONAS, make_customer
from money_assistant.forecast import forecast
from money_assistant.money import to_pounds

EXAMPLE_DAY = date(2026, 12, 15)


def main() -> None:
    # Some Windows terminals can't print a pound sign unless told to use UTF-8.
    sys.stdout.reconfigure(encoding="utf-8")
    for persona in PERSONAS:
        customer = make_customer(persona, EXAMPLE_DAY)
        profile = customer.profile
        print(f"\n{customer.name}: {customer.about}")
        print(f"  Balance on {profile.as_of}: {to_pounds(profile.balance_pence)}")
        print(f"  Next pay: {to_pounds(profile.pay.amount_pence)} on {profile.pay.next_date}")
        week = ", ".join(
            f"{c.replace('_', ' ')} {to_pounds(p)}" for c, p in profile.weekly_spend.items()
        )
        print(f"  Usual week: {week}")
        ahead = forecast(profile)
        print(
            f"  Left before payday: about {to_pounds(ahead.likely_pence)}, "
            f"probably between {to_pounds(ahead.low_pence)} and {to_pounds(ahead.high_pence)}"
        )
        print(f"  Last 5 of {len(profile.transactions)} transactions:")
        for t in profile.transactions[-5:]:
            print(f"    {t.date}  {t.description:<16}{to_pounds(t.amount_pence):>12}")


if __name__ == "__main__":
    main()
