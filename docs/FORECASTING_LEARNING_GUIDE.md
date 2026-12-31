# Forecasting, explained

Code: `ml/forecast.py`.

## What forecasting means

Estimating a future number from past ones. It assumes the future resembles the
past. It is an estimate, never a promise.

## How your history is used

Expenses are added up per month; income is ignored. Only **finished** months are
used, because a half-finished month always looks cheap. So in December the model
learns up to November and forecasts January. December is shown separately as
"so far".

- A month with no records between others is **missing**, not zero. The app cannot
  know whether you spent nothing or forgot to record it.
- If your records start after the 7th of a month, that first month is left out.

The only input to the models is each past month's total and its position in time.

## Moving average (the baseline)

The average of the last 3 recorded months. If they were ₹9,000, ₹10,000 and
₹11,000, the forecast is ₹10,000. A **baseline** is the simple method that
anything cleverer has to beat.

Two other simple choices are the average of up to 12 months and the **median**
(middle value) of the last 6, which one odd month hardly changes.

## Regression

**Linear regression** draws the straight line that best fits (month, spending)
points and extends it forward. If spending rises about ₹100 every month, the line
keeps rising. An average would lag behind. A line is risky when spending has no
steady direction.

Methods for yearly patterns (seasonal models) are not used: they need at least two
years of data.

## Training and testing in time order

Normal machine learning tests often shuffle data randomly. With time that lets the
model learn from the future, which is **data leakage**. Instead we replay history:

```
learn Jan-Mar  -> predict May
learn Jan-Apr  -> predict Jun
learn Jan-May  -> predict Jul
```

The skipped month copies real life: when you forecast January, December has not
finished. This is called **walk-forward** testing.

The older half of these predictions **chooses** the method. The newer half
**checks** the choice on months that played no part in choosing.

## MAE

**Mean Absolute Error**: the average size of the mistakes. Errors of ₹200, ₹400
and ₹300 give an MAE of ₹300. Lower is better, and it is in rupees, so it is easy
to judge. We do not turn it into an "accuracy percentage".

## How much data

| Finished months with records | What you get |
| --- | --- |
| fewer than 3 | no forecast |
| 3 or more | 3-month moving average (untested at first) |
| 6 or more | category forecasts, for categories used in 3 of the last 6 |
| about 10 or more | simple methods compared and tested |
| about 13 or more | linear trend also considered |

A challenger replaces the baseline only if its error is at least 10% smaller.

## Why forecasts can be wrong

- Festivals, travel, illness or a new phone are not in the pattern.
- A change in life (new rent, new college) makes old months misleading.
- A few test months are weak evidence: a good MAE can be luck.
- Forgotten entries make past months look cheaper than they were.

The "typical-error range" is the forecast plus or minus the average past error. It
is **not** a confidence interval, and real spending often falls outside it.
