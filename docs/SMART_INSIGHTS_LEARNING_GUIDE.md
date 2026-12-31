# Smart Financial Insights: a beginner's guide

Code: `app/services/insights.py` (the rules), `app/routes/insights.py` (the API),
`app/static/js/insights.js` (the cards), `tests/test_insights.py` (worked examples).

## What is a financial insight?

A plain sentence worked out from your records, such as "Food spending rose
significantly". A total is a number; an insight compares it with something and
says for which dates.

## How Python analyses the transactions

1. SQL adds up the rows: totals per period, per category and per day.
2. Python applies rules to those totals (`if change > 0: ...`).
3. Each rule returns one card, or nothing when there is not enough data.
4. Flask sends the cards as JSON and JavaScript draws them.

Money is stored as whole paise (integers), so adding it has no rounding errors.
Nothing is written to the database.

## Month-to-month comparisons

A finished month is compared with the whole month before it. A month in progress
is compared with the **same days**: on 10 January, 1-10 January against 1-10
December. Comparing 10 days with 31 would always look like a big saving.

## Percentage change

    percentage change = (new - old) / old * 100

From ₹10,000 to ₹11,800: (11800 - 10000) / 10000 * 100 = **18%**.

If the old value is 0 you cannot divide by it, and "up 100%" would be made up.
The app says there was no earlier spending instead.

## Savings and savings rate

    savings      = income - expenses
    savings rate = savings / income * 100

Income ₹20,000 and expenses ₹11,800 give savings of ₹8,200, a rate of **41%**.
Without income there is no rate. A rate change is measured in **percentage
points**: 50% to 41% is a fall of 9 points.

"Savings" here means recorded income minus recorded expenses. It is not your
bank balance.

## The rules

| Card | Appears when |
| --- | --- |
| Monthly spending | there are expenses this month |
| Increase / decrease | 3 or more expenses in BOTH periods, and records do not start late in the earlier one. Under 5% is "about the same" |
| Highest category | there are expenses (ties are both named) |
| Category rose / fell / new | changed by at least ₹500, and by 25% or more (or was ₹0 before). At most 2 rises and 1 fall |
| Savings | there is income (without it, the card says so) |
| Savings rate change | finished months only, income in both, at least 1 point |
| Per-day average | 7 or more expenses on 5 or more days. Average = total / all days in the period |
| Usual month | 2 or more of the previous 3 months have complete records and expenses |

The numbers (3, 25%, ₹500 and so on) are choices, written as constants at the
top of the service. They are not scientific facts; change them and run the tests.

No category appears twice: if the highest category also changed a lot, both facts
go on one card.

## Rules or machine learning?

| Rule-based insights (this phase) | Machine learning (Phases 5-7) |
| --- | --- |
| A person writes the rule | The model learns a pattern from examples |
| Same data always gives an explainable result | Results depend on training data |
| Good for exact facts: totals, changes | Good for guesses: category, unusual, forecast |

"You spent 18% more" is arithmetic, so a model would add nothing but errors.

## Limitations

- Only what you recorded is counted. A forgotten entry changes the result.
- An increase is not necessarily bad: fees, festivals or travel may explain it.
- Income often arrives on one day, so savings in a half-finished month can mislead.
- A comparison of two months is not a long-term trend.
- The app checks only the start of your records for gaps, not days you skipped later.
- These are observations, not financial advice.
