# Money Assistant

"Can I afford it before payday?" You type in a few numbers, ask a question, and
get an answer that shows its working.

This is early. So far it has the format for someone's finances and a set of
made-up customers to test against. The calculations, the forecast, the assistant
and the website come next.

## Try it

Needs Python 3.12 or newer.

```
pip install -e ".[dev]"
python -m money_assistant
pytest
```

`python -m money_assistant` prints four made-up customers and their latest transactions.

## How it works so far

Everything becomes a `Profile`: today's balance, the next payday, regular bills
and a usual week of spending. Someone typing in their own numbers fills in just
that. The made-up customers also have about a year of transactions behind them.

A few decisions worth knowing about:

- **Money is whole pence, never decimals.** Floats can't store most amounts
  exactly, and small errors add up.
- **There's no field for a name.** A profile sent with a name, email or account
  number is refused. Bill names are free text, so the website will need to ask
  people not to put personal details there.
- **The customers' future is kept apart.** Each one is simulated for 35 days past
  "today", but that part is held separately. A forecast can be marked against
  what really happened without ever seeing it.

## What it doesn't do yet

- Bank holidays. Bills and pay only move for weekends.
- The customers are invented, so good results on them don't prove it works for
  real people.
