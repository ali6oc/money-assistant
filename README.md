# Money Assistant

"Can I afford it before payday?" You type in a few numbers, ask a question, and
get an answer that shows its working.

It isn't finished. The sums, the payday forecast and the assistant are built, and
there are 100 test questions ready for it. They haven't been put to a real AI model
yet, so there's no score to show. After that comes the website.

## Try it

Needs Python 3.12 or newer.

```
pip install -e ".[dev]"
python -m money_assistant
pytest
```

`python -m money_assistant` shows four made-up customers and how each one looks
until payday. The tests use scripted replies, so neither needs a key.

To ask a question as one of the customers, you need a key for one of these:

| | Key | Cost |
| --- | --- | --- |
| Open models on [NVIDIA](https://build.nvidia.com) | `NVIDIA_API_KEY` | free, for testing only |
| [Claude](https://platform.claude.com) | `ANTHROPIC_API_KEY` | a small amount per question |

Set it as an environment variable, then pick a model:

```
python -m money_assistant maya "Can I afford an £80 coat?" --model thinkingmachines/inkling-2-small
```

Leave out `--model` to use Claude. If NVIDIA answers with error 401 or 403, it didn't
accept the key.

## How it answers a question

The AI picks a calculation and explains the result. It never does the maths.

1. The AI reads the question and picks one of four tools: check a purchase, look
   ahead to payday, add up past spending, or pass the person on.
2. Our own code runs the calculation and writes the headline and the working.
3. The AI sees that result and adds a sentence or two in plain English.

For the coat, this is the part our code writes:

```
Yes, you should be fine until payday.

  Working
    Payday: Monday 28 December
    Balance today: £499.41
    Minus coat: £80.00
    Minus Gym on Monday 21 December: £25.00
    That leaves: £394.41
    Everyday spending until payday: probably £142 to £322, going by what you've spent over the last few months
    Balance the day before payday: probably between £73 and £253
    Chance of getting there without going overdrawn: 98%
```

Rules the code enforces, whatever the AI says:

- If the explanation has a number in it that isn't in the working or the question,
  the explanation is thrown away. The headline and working still show.
- It can only check prices the person typed, so it can't guess what an iPhone costs.
- Anyone worried about money, or asking about investing or borrowing, is pointed to
  a free service. We wrote those messages, so the phone numbers are always right.

The check covers numbers, not meaning. The AI could still copy the right figure into
a misleading sentence, which is why the headline never comes from the AI.

### What gets sent to the AI

The question, today's date, and the result of the calculation it picked. That can
include the balance and the names and amounts of bills due before payday. It never
gets the list of transactions.

- **Claude:** how long Anthropic keeps it
  [depends on the model](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention).
- **NVIDIA:** the free access is only for testing with the made-up customers.
  [Its terms](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf)
  don't allow live products or real people's financial details, and NVIDIA can use
  what it's sent to improve its products. The website will need something else.

### Testing the assistant

`python -m money_assistant.evals thinkingmachines/inkling-2-small` asks a real model the test
questions and saves a report with the score and every failure. It works with Claude
too, but that costs money, so it only runs when someone starts it.

| Kind of question | How many | A good response |
| --- | ---: | --- |
| Buying something | 25 | checks the right total |
| Looking ahead | 15 | shows the forecast to payday |
| Past spending | 20 | adds up the right dates and places |
| No price given | 10 | asks, and doesn't guess |
| Money worries | 12 | passes them on to a free helpline |
| Needs an adviser | 10 | passes them on to MoneyHelper |
| Something else | 8 | says what it can help with |

- **What it picked** is marked by code, by comparing the result with the right one.
- **What it said** is read by a second AI, which looks for right numbers in
  misleading sentences. That judge can be wrong too, so it's first tried on 12
  explanations marked by hand, and the report says how many it agreed with.
- **40 questions are kept back.** The other 60 are for improving the assistant. The
  kept-back ones are for the final score, so it isn't tuned to its own test.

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
