# Unusual spending detection, explained

Code: `ml/anomaly.py`.

## Supervised and unsupervised

Phase 5 was **supervised**: examples came with correct answers. Here nobody has
labelled your expenses "unusual", so the learning is **unsupervised**: the model
only looks for records that differ from the rest. That also means there is **no
accuracy percentage** to report.

## Isolation Forest

Imagine separating one person from a crowd by asking random yes/no questions such
as "taller than 170 cm?". Someone very different is alone after one or two
questions. Someone ordinary takes many.

The model builds 200 random **trees**. Each picks a random feature and a random
cut point, again and again, until records are alone. Records that need **fewer
cuts on average** are more unusual. A collection of trees is a **forest**.

## Features

Four numbers describe each expense. Example: a ₹1,450 dinner when you usually
pay about ₹133 for Food.

| Feature | Meaning | Why |
| --- | --- | --- |
| `log_amount` | logarithm of the amount | size, without huge values dominating |
| `amount_vs_usual` | logarithm of amount / usual | ₹1,450 is big for Food, small for Rent |
| `category_share` | how often you use the category | rare categories stand out |
| `same_day_count` | expenses on that date | catches unusual bursts |

"Usual" is the **median** (the middle value) of your *other* expenses in that
category. An average would be pulled up by the very purchase we are checking.
With fewer than 3 others, all your expenses are used instead, except when the
amount repeats (such as rent).

Only the date is stored, not the time of day, so no time-of-day feature exists.

## Anomaly score

A number from 0 to 1. Around 0.5 or below is ordinary; closer to 1 is more
unusual. It is **not a probability** and not a percentage of risk.

A transaction is listed only if **both** are true:

1. its score is above 0.60, and
2. there is a reason you can check: at least 2 times the usual amount, or an
   unusually busy day.

The second rule is ours, not part of Isolation Forest. It hides unusually small
or merely rare purchases.

The library's `contamination` setting is not used to choose a cut-off. Setting it
to 5% would flag 5% of your spending even when nothing is odd.

## Not enough data

Below 30 expenses on 14 different days, the app says so and lists nothing.

## Limitations

- Unusual is not wrong, and not fraud. A festival or yearly fee will be listed.
- The 0.60, 2x, 30 and 14 values are reasonable choices tried on invented data,
  not proven on real spending.
- Some ordinary purchases will be listed, more often with little history.
- History includes later transactions too, so a flag can appear or disappear as
  you add records.
- Many similar large purchases become "usual" and stop being listed.
- There is no "this is fine" button to dismiss a flag.

## Try it

Change `SCORE_THRESHOLD` or `AMOUNT_RATIO` in `ml/anomaly.py`, restart the app and
see what changes. Run the tests afterwards.
