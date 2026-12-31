"""Smart Financial Insights: plain rules applied to your own records.

This is not machine learning and not financial advice. Every number comes from
the database, using the same totals as the dashboard.
"""
from datetime import date, timedelta

from ml.anomaly import format_inr

from ..db import get_db
from . import analytics

ABOUT_SAME = 5            # a change under 5% is "about the same"
BIG_CHANGE = 25           # a category change of at least 25% ...
BIG_CHANGE_PAISE = 50000  # ... and at least Rs 500 is worth mentioning
MIN_TO_COMPARE = 3        # expense records needed in EACH period
MIN_PATTERN_RECORDS = 7   # for daily patterns: records ...
MIN_PATTERN_DAYS = 5      # ... on this many different days
LATE_START_DAYS = 7       # records starting later make the old period partial

DISCLAIMER = "Automatic observations from your records. Not financial advice."


def day_text(day):
    return f"{day.day} {day.strftime('%b %Y')}"


def range_text(start, end):
    return f"{day_text(start)} to {day_text(end)}" if start != end else day_text(start)


def periods(month_start, today):
    """The period to describe and the period to compare it with.

    A finished month is compared with the whole month before it. A month still
    in progress is compared with the SAME DAYS of the month before, so that a
    half month is never compared with a full one.
    """
    end = analytics.last_day(month_start)
    in_progress = month_start <= today < end
    if in_progress:
        end = today
    previous_end = month_start - timedelta(days=1)
    previous_start = previous_end.replace(day=1)
    if in_progress:
        previous_end = previous_start.replace(day=min(end.day, previous_end.day))
    return (month_start, end), (previous_start, previous_end), in_progress


def expense_count(start, end):
    return get_db().execute(
        "SELECT COUNT(*) FROM transactions WHERE type = 'expense' "
        "AND txn_date BETWEEN ? AND ?", (start.isoformat(), end.isoformat())).fetchone()[0]


def daily_spending(start, end):
    rows = get_db().execute(
        """SELECT txn_date, SUM(amount_paise) AS total, COUNT(*) AS number
           FROM transactions
           WHERE type = 'expense' AND txn_date BETWEEN ? AND ?
           GROUP BY txn_date ORDER BY total DESC, txn_date""",
        (start.isoformat(), end.isoformat()))
    return [(date.fromisoformat(r["txn_date"]), r["total"], r["number"]) for r in rows]


def insight(key, kind, severity, title, description, period, compared=None, **values):
    return {
        "id": key, "type": kind, "severity": severity, "title": title,
        "description": description, "values": values,
        "period": {"start_date": period[0].isoformat(), "end_date": period[1].isoformat()},
        "comparison_period": None if compared is None else {
            "start_date": compared[0].isoformat(), "end_date": compared[1].isoformat()},
    }


# --- The rules -----------------------------------------------------------------

def spending_insight(now, before, period, previous, can_compare, so_far):
    spent = now["expense_paise"]
    if not spent:
        return None
    text = f"You recorded {format_inr(spent)} of expenses from {range_text(*period)}."
    if not can_compare:
        return insight("spending", "spending", "info", f"You spent {format_inr(spent)}{so_far}",
                       text + " There is not enough earlier data for a fair comparison.",
                       period, expense_paise=spent)
    old = before["expense_paise"]
    change = analytics.percent(spent - old, old)
    text += f" From {range_text(*previous)} it was {format_inr(old)}."
    if abs(change) < ABOUT_SAME:
        title, severity = "Your spending is about the same", "info"
    elif change > 0:
        title, severity = f"Your spending increased by {change:g}%", "attention"
    else:
        title, severity = f"Your spending decreased by {abs(change):g}%", "positive"
    return insight("spending", "spending", severity, title, text, period, previous,
                   expense_paise=spent, previous_expense_paise=old,
                   difference_paise=spent - old, percent=change)


def savings_insight(now, before, period, previous, in_progress):
    income, expense, net = now["income_paise"], now["expense_paise"], now["net_paise"]
    if not income:
        if not expense:
            return None
        return insight("savings", "savings", "info", "No income recorded",
                       f"No income is recorded from {range_text(*period)}, so savings and "
                       "a savings rate cannot be worked out.", period, expense_paise=expense)
    rate = analytics.percent(net, income)
    text = (f"Income {format_inr(income)}, expenses {format_inr(expense)}, "
            f"from {range_text(*period)}.")
    values = {"income_paise": income, "expense_paise": expense,
              "net_paise": net, "savings_rate": rate}
    if net == 0:
        title, severity = "Your expenses equal your income", "info"
    elif net < 0:
        title, severity = f"Expenses are {format_inr(-net)} more than income", "attention"
    else:
        title, severity = f"You saved {format_inr(net)} ({rate:g}% of income)", "positive"
    compared = None
    # Income often arrives on one day, so part-month rates are not compared.
    if not in_progress and before and before["income_paise"]:
        old_rate = analytics.percent(before["net_paise"], before["income_paise"])
        points = round(rate - old_rate, 1)
        text += f" The savings rate was {old_rate:g}% from {range_text(*previous)}."
        values["previous_savings_rate"] = old_rate
        compared = previous
        if points >= 1:
            title = f"Your savings rate improved to {rate:g}%"
            severity = "positive" if net >= 0 else "attention"
        elif points <= -1:
            title, severity = f"Your savings rate fell to {rate:g}%", "attention"
    if in_progress:
        text += " The month is not over, so this will change."
        title += " so far"
    return insight("savings", "savings", severity, title, text, period, compared, **values)


def category_insights(now, before, period, previous, can_compare, so_far):
    """Highest category, plus big changes. One card per category at most."""
    current = {c["category"]: c["amount_paise"] for c in now["categories"]}
    old = {c["category"]: c["amount_paise"] for c in before["categories"]}
    if not current:
        return []

    changes = {}
    if can_compare:
        for name in set(current) | set(old):
            difference = current.get(name, 0) - old.get(name, 0)
            percent = analytics.percent(difference, old.get(name, 0))  # None if it was 0
            if abs(difference) >= BIG_CHANGE_PAISE and (
                    percent is None or abs(percent) >= BIG_CHANGE):
                changes[name] = (difference, percent)

    def change_sentence(name):
        difference, percent = changes[name]
        if percent is None:
            return (f" There was no {name} spending from {range_text(*previous)}.")
        direction = "up" if difference > 0 else "down"
        return (f" That is {direction} {format_inr(abs(difference))} ({abs(percent):g}%) "
                f"compared with {format_inr(old[name])} from {range_text(*previous)}.")

    cards = []
    top_amount = max(current.values())
    top = sorted(name for name, amount in current.items() if amount == top_amount)
    name = " and ".join(top)
    share = analytics.percent(top_amount, sum(current.values()))
    text = (f"{format_inr(top_amount)}{' each' if len(top) > 1 else ''}, {share:g}% of "
            f"expenses from {range_text(*period)}.")
    severity, compared = "info", None
    if len(top) == 1 and name in changes:
        text += change_sentence(name)
        compared = previous
        severity = "attention" if changes[name][0] > 0 else "positive"
    verb = "are your highest expense categories" if len(top) > 1 else "is your highest expense category"
    cards.append(insight("top-category", "category", severity, f"{name} {verb}{so_far}",
                         text, period, compared, categories=top,
                         amount_paise=top_amount, share_percent=share))

    others = [n for n in changes if not (len(top) == 1 and n == name)]
    others.sort(key=lambda n: (-abs(changes[n][0]), n))
    rises = [n for n in others if changes[n][0] > 0][:2]
    falls = [n for n in others if changes[n][0] < 0][:1]
    for other in rises + falls:
        difference, percent = changes[other]
        if percent is None:
            title = f"New {other} spending"
        elif difference > 0:
            title = f"{other} spending rose significantly"
        else:
            title = f"Your {other} expenses decreased"
        cards.append(insight(
            f"category-{other}", "category", "attention" if difference > 0 else "positive",
            title, f"{format_inr(current.get(other, 0))} from {range_text(*period)}."
            + change_sentence(other), period, previous, categories=[other],
            amount_paise=current.get(other, 0), previous_amount_paise=old.get(other, 0),
            difference_paise=difference, percent=percent))
    return cards


def daily_insight(period):
    days = daily_spending(*period)
    if sum(d[2] for d in days) < MIN_PATTERN_RECORDS or len(days) < MIN_PATTERN_DAYS:
        return None
    total = sum(d[1] for d in days)
    length = (period[1] - period[0]).days + 1
    average = round(total / length)
    biggest_day, biggest, _ = days[0]
    return insight(
        "daily", "pattern", "info", f"About {format_inr(average)} a day",
        f"You recorded expenses on {len(days)} of {length} days. The highest day was "
        f"{day_text(biggest_day)}, with {format_inr(biggest)}.", period,
        average_per_day_paise=average, spending_days=len(days), days=length,
        highest_day=biggest_day.isoformat(), highest_day_paise=biggest)


def usual_month_insight(month_start, first_record, period, spent, so_far):
    """Compare with the average of up to 3 finished months before this one."""
    totals, start = [], month_start
    for _ in range(3):
        end = start - timedelta(days=1)
        start = end.replace(day=1)
        if first_record is None or first_record > start + timedelta(days=LATE_START_DAYS - 1):
            break  # records began part-way through this month, or later
        total = analytics.totals(start, end)["expense_paise"]
        if total:
            totals.append((start, end, total))
    # With one month this would repeat the month-to-month card.
    if len(totals) < 2 or not spent:
        return None
    average = round(sum(t[2] for t in totals) / len(totals))
    share = analytics.percent(spent, average)
    compared = (totals[-1][0], totals[0][1])
    return insight(
        "usual-month", "pattern", "info", f"{share:g}% of your usual month{so_far}",
        f"You have recorded {format_inr(spent)}. A whole month averaged {format_inr(average)} "
        f"over {len(totals)} months with expenses between {range_text(*compared)}.",
        period, compared, expense_paise=spent, average_paise=average, percent=share)


# --- Putting it together -------------------------------------------------------

def build_insights(month_start, today):
    period, previous, in_progress = periods(month_start, today)
    now, before = analytics.totals(*period), analytics.totals(*previous)
    first = get_db().execute("SELECT MIN(txn_date) FROM transactions "
                             "WHERE type = 'expense'").fetchone()[0]
    first = date.fromisoformat(first) if first else None
    notes = []

    enough = (expense_count(*period) >= MIN_TO_COMPARE
              and expense_count(*previous) >= MIN_TO_COMPARE)
    started_late = first is not None and first > previous[0] + timedelta(days=LATE_START_DAYS - 1)
    can_compare = enough and not started_late
    if now["expense_paise"] and not can_compare:
        reason = ("your records start part-way through the earlier period" if started_late
                  and enough else f"each period needs at least {MIN_TO_COMPARE} expenses")
        notes.append(f"No comparison with {range_text(*previous)}: {reason}.")
    if in_progress:
        notes.append("This month is still in progress. Comparisons use the same days of "
                     "the previous month.")

    so_far = " so far" if in_progress else ""
    cards = [
        spending_insight(now, before, period, previous, can_compare, so_far),
        savings_insight(now, before if can_compare else None, period, previous, in_progress),
        *category_insights(analytics.expense_by_category(*period),
                           analytics.expense_by_category(*previous),
                           period, previous, can_compare, so_far),
        daily_insight(period),
        usual_month_insight(month_start, first, period, now["expense_paise"], so_far),
    ]
    cards = [card for card in cards if card]
    return {
        "status": "ok" if cards else "no_data",
        "month": month_start.strftime("%Y-%m"),
        "period": {"start_date": period[0].isoformat(), "end_date": period[1].isoformat(),
                   "text": range_text(*period), "in_progress": in_progress},
        "insights": cards,
        "count": len(cards),
        "notes": notes,
        "disclaimer": DISCLAIMER,
    }
