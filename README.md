# Money Assistant

"Can I afford it before payday?" You type in a few numbers, ask a question, and
get an answer that shows its working.

It isn't finished. The sums and the payday forecast work and are tested. The
assistant that answers questions in plain English and the website come next.

## Try it

Needs Python 3.12 or newer.

```
pip install -e ".[dev]"
python -m money_assistant
pytest
```

`python -m money_assistant` prints four made-up customers and what each is likely
to have left before payday:

```
Maya: Nurse, paid on the 28th
  Balance on 2026-12-15: £499.41
  Next pay: £2,150.00 on 2026-12-28
  Usual week: groceries £55.50, travel £23.23, going out £35.02, shopping £17.49
  Left before payday: about £254.07, probably between £152.86 and £332.86
```

## How the forecast works

Bills are known, so they come straight off the balance. Everyday spending is the
part nobody knows, so the forecast plays out the days until payday 2,000 times
and looks at the spread of results.

- With at least eight weeks of transactions, each coming day is swapped for a
  real past one. Fridays are swapped for Fridays, because people spend more then.
- With typed-in numbers, a usual week is stretched to payday, with a wider range
  because people misjudge their own spending.

The answer is a range that should be right eight times in ten, plus the chance of
reaching payday without going overdrawn. 90% or better is a yes, 50% to 90% is
tight, and anything lower is a no.

## Does it work?

`python -m money_assistant.backtest` makes 1,000 new people, forecasts each one
from a random day, then checks what they really had left.

|                                            | A year of transactions | Typed in |
| ------------------------------------------ | ---------------------: | -------: |
| Real balance landed in the range (aim 80%) |                    83% |      79% |
| Told yes, and would have coped             |                    98% |      97% |
| Told tight, and would have coped           |                    69% |      72% |
| Told no, but would have coped              |                    10% |      12% |
| Typical miss                               |                    £54 |      £67 |
| Typical miss from a plain average          |                    £56 |      £67 |

The last two rows are close. For a single best guess, taking off the bills and an
average week does about as well. The useful part is knowing how sure to be.

The first version held the real balance only 75% of the time when payday was more
than a week away. It assumed the next few weeks would be like the last few months,
and people's habits shift. The amount it now allows for was picked using a
separate set of people from the ones above.

## Decisions worth knowing about

- **Money is whole pence, never decimals.** Floats can't store most amounts
  exactly, and small errors add up.
- **There's no field for a name.** A profile sent with a name, email or account
  number is refused. Bill names are free text, so the website will need to ask
  people not to put personal details there.
- **The customers' future is kept apart.** Each one is simulated for 35 days past
  "today", but that part is held separately, so a forecast can't peek at it.

## What it doesn't do yet

- Look past the next payday. Someone paid weekly won't be warned that their rent
  is due the week after.
- Handle bank holidays. Bills and pay only move for weekends.
- Prove itself on real people. Everyone in the tests is invented, and how badly
  people guess their own spending is an assumption (about 25%).
