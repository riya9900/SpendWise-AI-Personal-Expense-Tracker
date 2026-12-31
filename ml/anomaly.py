"""Find unusual expenses with an Isolation Forest.

Isolation Forest builds many random trees. Each tree keeps cutting the data on a
random feature at a random value until every record is alone. An unusual record
gets alone after only a few cuts, which gives it a higher anomaly score.

This is unsupervised: there are no "right answers" to learn from, so there is no
accuracy figure. The model is rebuilt from your history each time it is asked,
takes a fraction of a second, and is never out of date. Nothing is saved.

"Unusual" means different from your own history. It does not mean fraud.
"""
import math
from statistics import median

MIN_EXPENSES = 30         # fewer than this: "usual" is not yet meaningful
MIN_DAYS = 14             # expenses must be spread over this many different days
SCORE_THRESHOLD = 0.60    # scores run from 0 to 1; about 0.5 is ordinary
AMOUNT_RATIO = 2.0        # "large" = at least twice the usual amount
MIN_CATEGORY_HISTORY = 3  # other expenses needed to judge within a category
BUSY_DAY_MINIMUM = 4
RANDOM_STATE = 42         # same data gives the same result every time


def format_inr(paise):
    """12345678 paise -> "₹1,23,456.78" (Indian digit grouping)."""
    rupees, rest = divmod(int(paise), 100)
    digits = str(rupees)
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return f"₹{','.join(groups + [tail])}.{rest:02d}"


def _check(item):
    for name in ("id", "type", "amount_paise", "category", "date"):
        if name not in item:
            raise ValueError(f"A transaction has no {name}.")
    amount = item["amount_paise"]
    if type(amount) is not int or amount <= 0:
        raise ValueError("amount_paise must be a whole number above 0.")


def build_features(expenses):
    """Turn each expense into four numbers, plus facts used to explain it.

    log_amount      how big it is. The logarithm stops huge amounts dominating.
    amount_vs_usual how big compared with what you usually pay (0 = usual).
    category_share  how often you use this category (rare = small).
    same_day_count  how many expenses you recorded on that date.
    """
    by_category, by_day = {}, {}
    for position, item in enumerate(expenses):
        by_category.setdefault(item["category"], []).append(position)
        by_day[item["date"]] = by_day.get(item["date"], 0) + 1
    amounts = [item["amount_paise"] for item in expenses]

    features, facts = [], []
    for position, item in enumerate(expenses):
        amount = amounts[position]
        # "Usual" is the median (middle value) of the OTHER expenses, so one
        # large purchase cannot make itself look normal.
        others = [amounts[i] for i in by_category[item["category"]] if i != position]
        repeated = False
        if len(others) >= MIN_CATEGORY_HISTORY:
            usual, basis = median(others), "category"
        else:
            usual, basis = median(amounts[:position] + amounts[position + 1:]), "all"
            # A new category with a repeating amount (rent) is not a surprise.
            repeated = any(abs(amount - other) <= 0.1 * other for other in others)
        ratio = 1.0 if repeated else amount / usual

        features.append([
            math.log(amount),
            math.log(ratio),
            len(by_category[item["category"]]) / len(expenses),
            by_day[item["date"]],
        ])
        facts.append({"usual": round(usual), "basis": basis, "ratio": ratio,
                      "others": len(others), "same_day": by_day[item["date"]]})
    return features, facts, median(by_day.values())


def explain(item, facts, typical_day):
    """Plain reasons that can be checked against the data. May be empty."""
    reasons = []
    if facts["ratio"] >= AMOUNT_RATIO:
        times, usual = f"{facts['ratio']:.1f}", format_inr(facts["usual"])
        if facts["basis"] == "category":
            reasons.append(
                f"{times} times your usual {usual} for {item['category']} "
                f"(middle value of your {facts['others']} other expenses there).")
        else:
            reasons.append(
                f"You have few {item['category']} expenses, so it is compared with "
                f"all your expenses: {times} times the usual {usual}.")
    if facts["same_day"] >= max(BUSY_DAY_MINIMUM, 3 * typical_day):
        reasons.append(
            f"One of {facts['same_day']} expenses on this date; a typical spending "
            f"day of yours has {typical_day:g}.")
    return reasons


def detect_unusual(transactions):
    """Take transaction dictionaries and return the unusual expenses.

    Income is ignored. The input is only read, never changed.
    """
    for item in transactions:
        _check(item)
    expenses = sorted((t for t in transactions if t["type"] == "expense"),
                      key=lambda t: (t["date"], t["id"]))
    days = len({t["date"] for t in expenses})
    result = {
        "status": "ok", "expense_count": len(expenses), "distinct_days": days,
        "required_expenses": MIN_EXPENSES, "required_days": MIN_DAYS,
        "threshold": SCORE_THRESHOLD, "anomalies": [],
    }
    if len(expenses) < MIN_EXPENSES or days < MIN_DAYS:
        result["status"] = "insufficient_data"
        return result

    from sklearn.ensemble import IsolationForest  # imported only when needed

    features, facts, typical_day = build_features(expenses)
    forest = IsolationForest(
        n_estimators=200,                       # number of random trees
        max_samples=min(256, len(expenses)),    # records each tree sees
        random_state=RANDOM_STATE,
    ).fit(features)
    # scikit-learn returns negative numbers; flip them so higher = more unusual.
    scores = -forest.score_samples(features)

    for item, fact, score in zip(expenses, facts, scores):
        if score <= SCORE_THRESHOLD:
            continue
        # The forest also finds unusually SMALL or merely rare records. We list
        # one only if there is a clear reason to show the user.
        reasons = explain(item, fact, typical_day)
        if reasons:
            result["anomalies"].append(
                {**item, "score": round(float(score), 3), "reasons": reasons})
    result["anomalies"].sort(key=lambda a: (-a["score"], a["date"], a["id"]))
    return result
