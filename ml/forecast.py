"""Forecast next month's total expenses.

A forecast is an estimate from past months, never a promise.

The rules that keep it honest:
  * Only FINISHED months are learned from. A half-finished month looks small.
  * A method is tested the way it is used: to predict a month, it sees only
    months that had finished at that time (never later ones).
  * A cleverer method replaces the simple baseline only if it did clearly
    better on past months.
"""
from datetime import date
from statistics import mean, median

MIN_MONTHS = 3            # finished months with records needed for any forecast
POINTS_TO_COMPARE = 6     # past predictions needed before comparing methods
TREND_MONTHS = 6          # months needed to fit a trend line
IMPROVEMENT = 0.90        # a challenger needs at most 90% of the baseline error
LATE_START_DAY = 7        # records starting later than this: skip that month
CATEGORY_MONTHS = 6       # months of records before forecasting categories
CATEGORY_ACTIVE = 3       # of the last 6, months that must include the category

BASELINE = "last3"


# A month is counted as a whole number so that arithmetic is easy.
def month_number(day_or_text):
    if isinstance(day_or_text, str):
        return int(day_or_text[:4]) * 12 + int(day_or_text[5:7]) - 1
    return day_or_text.year * 12 + day_or_text.month - 1


def month_text(number):
    return f"{number // 12:04d}-{number % 12 + 1:02d}"


def month_name(number):
    """For sentences shown to the user, such as "Nov 2026"."""
    return date(number // 12, number % 12 + 1, 1).strftime("%b %Y")


# --- The methods -------------------------------------------------------------
# "past" is a list of (month number, paise) in time order. "target" is the
# month to predict.

def predict_last3(past, target):
    """Moving average: the mean of the last 3 recorded months."""
    return mean(value for _, value in past[-3:])


def predict_average(past, target):
    """Historical average over up to 12 months."""
    return mean(value for _, value in past[-12:])


def predict_median(past, target):
    """Middle value of the last 6 months: one odd month hardly moves it."""
    return median(value for _, value in past[-6:])


def predict_trend(past, target):
    """Linear regression: fit a straight line to (month, spending)."""
    from sklearn.linear_model import LinearRegression  # only when needed

    recent = past[-12:]
    first = recent[0][0]
    model = LinearRegression().fit([[m - first] for m, _ in recent],
                                   [value for _, value in recent])
    return max(0.0, float(model.predict([[target - first]])[0]))


# key: (name, months needed, function)
METHODS = {
    "last3": ("3-month moving average", MIN_MONTHS, predict_last3),
    "average": ("Average of up to 12 months", MIN_MONTHS, predict_average),
    "median": ("6-month median", MIN_MONTHS, predict_median),
    "trend": ("Linear trend (regression)", TREND_MONTHS, predict_trend),
}


# --- Chronological evaluation --------------------------------------------------

def walk_forward(recorded, keys, min_train):
    """Replay history. Returns [(actual, {method: prediction})], oldest first.

    To predict month M, a method sees months up to M-2 only, because in real use
    the month before the target is still in progress.
    """
    points = []
    for target, actual in recorded:
        past = [(m, v) for m, v in recorded if m <= target - 2]
        if len(past) >= min_train:
            points.append((actual, {k: METHODS[k][2](past, target) for k in keys}))
    return points


def mae(points, key):
    """Mean Absolute Error: the average size of the mistakes, in paise."""
    return round(mean(abs(actual - predicted[key]) for actual, predicted in points))


def choose_method(recorded):
    """Pick a method using past months only, and report how well it did."""
    keys = ["last3", "average", "median"]
    points = walk_forward(recorded, keys, MIN_MONTHS)
    # With a long history, the trend line can be compared fairly too.
    longer = walk_forward(recorded, keys + ["trend"], TREND_MONTHS)
    if len(longer) >= POINTS_TO_COMPARE:
        keys, points = keys + ["trend"], longer

    best, candidates, check = BASELINE, [], points
    if len(points) >= POINTS_TO_COMPARE:
        # Older half: choose. Newer half: check the choice on unused months.
        older, check = points[:len(points) // 2], points[len(points) // 2:]
        candidates = [{"key": k, "name": METHODS[k][0],
                       "selection_mae_paise": mae(older, k)} for k in keys]
        winner = min(candidates, key=lambda c: c["selection_mae_paise"])
        if winner["selection_mae_paise"] <= IMPROVEMENT * mae(older, BASELINE):
            best = winner["key"]
        status = "tested"
    else:
        status = "limited" if points else "not_evaluated"

    evaluation = {
        "status": status,
        "test_months": len(check),
        "mae_paise": mae(check, best) if check else None,
        "baseline_mae_paise": mae(check, BASELINE) if check else None,
    }
    errors = [abs(actual - predicted[best]) for actual, predicted in points]
    return best, candidates, evaluation, errors


# --- Putting it together -------------------------------------------------------

def rupees(paise):
    return f"{paise // 100}.{paise % 100:02d}"


def money(name, paise):
    return {f"{name}_paise": paise, name: rupees(paise)}


def category_forecasts(expenses, months_used, target):
    """Simple 3-month average per category, only where there is enough history."""
    if len(months_used) < CATEGORY_MONTHS:
        return []
    totals = {}
    for item in expenses:
        key = (item["category"], month_number(item["date"]))
        totals[key] = totals.get(key, 0) + item["amount_paise"]

    results = []
    for name in sorted({category for category, _ in totals}):
        # A recorded month without this category is a real zero for it.
        series = [(m, totals.get((name, m), 0)) for m in months_used]
        if sum(value > 0 for _, value in series[-6:]) < CATEGORY_ACTIVE:
            continue
        points = walk_forward(series, [BASELINE], MIN_MONTHS)
        results.append({
            "category": name,
            **money("predicted", round(predict_last3(series, target))),
            "mae_paise": mae(points, BASELINE) if len(points) >= 3 else None,
        })
    return sorted(results, key=lambda r: -r["predicted_paise"])


def forecast(transactions, today, end_month=None):
    """transactions: dictionaries with type, amount_paise, category and date.

    today      the current date
    end_month  "YYYY-MM": pretend nothing after this finished month is known
    The input is only read, never changed.
    """
    last_finished = month_number(today) - 1
    end = last_finished if end_month is None else month_number(end_month)
    if end > last_finished:
        raise ValueError("That month has not finished yet.")
    target = end + 2  # "next month", seen from the month after `end`

    expenses = [t for t in transactions if t["type"] == "expense"]
    current = sum(t["amount_paise"] for t in expenses
                  if month_number(t["date"]) == month_number(today)
                  and t["date"] <= today.isoformat())
    known = [t for t in expenses if month_number(t["date"]) <= end]

    notes = []
    totals = {}
    for item in known:
        m = month_number(item["date"])
        totals[m] = totals.get(m, 0) + item["amount_paise"]

    if known:
        earliest = min(t["date"] for t in known)
        first = month_number(earliest)
        if int(earliest[8:]) > LATE_START_DAY:
            totals.pop(first, None)
            notes.append(f"{month_text(first)} is left out: your records start part-way "
                         "through it.")
    recorded = sorted(totals.items())

    history = []
    if recorded:
        for m in range(max(recorded[0][0], end - 11), end + 1):
            history.append({"month": month_text(m), "recorded": m in totals,
                            **money("expense", totals.get(m, 0))})

    result = {
        "status": "ok",
        "message": None,
        "target_month": month_text(target),
        "data_through": month_text(end),
        "required_months": MIN_MONTHS,
        "months_recorded": len(recorded),
        "history": history,
        "current_month": {"month": month_text(month_number(today)), **money("expense", current)},
        "forecast": None,
        "comparisons": [],
        "model": None,
        "categories": [],
        "notes": notes,
    }

    if len(recorded) < MIN_MONTHS:
        result["status"] = "insufficient_data"
        result["message"] = (f"A forecast needs at least {MIN_MONTHS} finished months with "
                             f"expenses. You have {len(recorded)}.")
        return result
    if end - recorded[-1][0] >= 2:
        result["status"] = "insufficient_data"
        result["message"] = (f"No expenses are recorded after {month_text(recorded[-1][0])}, "
                             "so there is nothing recent to forecast from.")
        return result

    key, candidates, evaluation, errors = choose_method(recorded)
    name, _, method = METHODS[key]
    predicted = round(method(recorded, target))

    if len(errors) >= 3:
        spread = round(mean(errors))
        low, high = max(0, predicted - spread), predicted + spread
        basis = "Forecast plus or minus the average past error. Actual spending can fall outside."
    else:
        recent = [value for _, value in recorded[-3:]]
        low, high = min(recent), max(recent)
        basis = "Too little history to measure error: this is the range of your last 3 recorded months."

    result["forecast"] = {**money("predicted", predicted), **money("low", low),
                          **money("high", high), "range_basis": basis}

    values = [value for _, value in recorded]
    for label, amount in (
        (f"Last recorded month ({month_name(recorded[-1][0])})", values[-1]),
        ("Average of the last 3 recorded months", round(mean(values[-3:]))),
        ("Average of up to 12 recorded months", round(mean(values[-12:]))),
    ):
        difference = predicted - amount
        result["comparisons"].append({
            "label": label, **money("amount", amount), "difference_paise": difference,
            "percent": round(100 * difference / amount, 1) if amount else None,
        })

    if evaluation["status"] == "tested":
        if key == BASELINE:
            why = "No other method did clearly better on your past months, so the simple baseline is used."
        else:
            why = f"On your older months, {name.lower()} made smaller errors than the moving average."
            if evaluation["mae_paise"] >= evaluation["baseline_mae_paise"]:
                notes.append("On the most recent test months the chosen method did not beat "
                             "the simple moving average.")
    else:
        why = "There is not enough history to compare methods, so the simple baseline is used."
    result["model"] = {"key": key, "name": name, "why": why,
                       "candidates": candidates, "evaluation": evaluation}

    months_used = [m for m, _ in recorded]
    result["categories"] = category_forecasts(known, months_used, target)

    gaps = [month_text(m) for m in range(recorded[0][0], end + 1) if m not in totals]
    if gaps:
        notes.append(f"No expenses recorded in {', '.join(gaps)}. These months are treated as "
                     "missing, not as zero spending.")
    if len(values) >= 4:
        odd = [month_text(m) for m, v in recorded if v > 1.5 * median(values)]
        if odd:
            notes.append(f"Unusually high spending in {', '.join(odd)} is included and may "
                         "affect the result.")
    if len(values) < 12:
        notes.append("With less than a year of history, yearly events such as festivals or "
                     "annual fees cannot be predicted.")
    return result
