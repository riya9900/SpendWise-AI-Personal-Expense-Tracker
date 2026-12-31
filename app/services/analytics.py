"""Totals for the dashboard. SQL adds up whole paise, so there is no rounding."""
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from ..db import get_db


def format_rupees(paise):
    """25050 -> "250.50" and -5 -> "-0.05"."""
    rupees, rest = divmod(abs(paise), 100)
    return f"{'-' if paise < 0 else ''}{rupees}.{rest:02d}"


def money(name, paise):
    """Every amount is sent both ways: exact paise and readable rupees."""
    return {f"{name}_paise": paise, name: format_rupees(paise)}


def percent(part, whole):
    """part as a percentage of whole (1 decimal), or None if whole is 0."""
    if whole == 0:
        return None
    value = Decimal(part) * 100 / Decimal(whole)
    return float(value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def last_day(day):
    """The last date of the month that contains day."""
    if day.month == 12:
        return date(day.year, 12, 31)
    return date(day.year, day.month + 1, 1) - timedelta(days=1)


def previous_period(start, end):
    """The period to compare with, or None if there is no earlier date.

    A whole month is compared with the month before it. Any other range is
    compared with the same number of days just before it.
    """
    try:
        previous_end = start - timedelta(days=1)
        if start.day == 1 and end == last_day(start):
            return previous_end.replace(day=1), previous_end
        return previous_end - (end - start), previous_end
    except OverflowError:
        return None


def totals(start, end):
    rows = get_db().execute(
        """SELECT type, SUM(amount_paise) AS total, COUNT(*) AS number
           FROM transactions
           WHERE txn_date BETWEEN ? AND ?
           GROUP BY type""",
        (start.isoformat(), end.isoformat()),
    ).fetchall()
    found = {row["type"]: row for row in rows}
    income = found["income"]["total"] if "income" in found else 0
    expense = found["expense"]["total"] if "expense" in found else 0
    return {
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "count": sum(row["number"] for row in rows),
        **money("income", income),
        **money("expense", expense),
        **money("net", income - expense),
    }


def summary(start, end):
    current = totals(start, end)
    period = previous_period(start, end)
    previous = totals(*period) if period else None

    changes = None
    if previous:
        changes = {}
        for name in ("income", "expense", "net"):
            difference = current[f"{name}_paise"] - previous[f"{name}_paise"]
            changes[name] = money("difference", difference)
            # A percentage of a zero or negative number would mislead.
            base = previous[f"{name}_paise"]
            changes[name]["percent"] = percent(difference, base) if base > 0 else None

    any_row = get_db().execute("SELECT 1 FROM transactions LIMIT 1").fetchone()
    return {
        "current": current,
        "previous": previous,
        "changes": changes,
        # Only meaningful when there was some income.
        "savings_rate": percent(current["net_paise"], current["income_paise"]),
        "has_transactions": any_row is not None,
    }


def expense_by_category(start, end):
    rows = get_db().execute(
        """SELECT c.id, c.name, SUM(t.amount_paise) AS total, COUNT(*) AS number
           FROM transactions AS t
           JOIN categories AS c ON c.id = t.category_id
           WHERE t.type = 'expense' AND t.txn_date BETWEEN ? AND ?
           GROUP BY c.id, c.name
           ORDER BY total DESC, c.name""",
        (start.isoformat(), end.isoformat()),
    ).fetchall()
    whole = sum(row["total"] for row in rows)
    return {
        **money("total", whole),
        "categories": [
            {
                "category_id": row["id"],
                "category": row["name"],
                "count": row["number"],
                "percent": percent(row["total"], whole),
                **money("amount", row["total"]),
            }
            for row in rows
        ],
    }


def monthly(end_month, months):
    """Income and expense for each month, oldest first, including empty months."""
    # Count months from year 0 so that going back across a year is easy.
    last = end_month.year * 12 + end_month.month - 1
    first = max(last - months + 1, 12)  # 12 is January of year 1
    names = [f"{n // 12:04d}-{n % 12 + 1:02d}" for n in range(first, last + 1)]

    rows = get_db().execute(
        """SELECT substr(txn_date, 1, 7) AS month, type,
                  SUM(amount_paise) AS total
           FROM transactions
           WHERE txn_date BETWEEN ? AND ?
           GROUP BY month, type""",
        (f"{names[0]}-01", last_day(end_month).isoformat()),
    )
    found = {(row["month"], row["type"]): row["total"] for row in rows}
    return [
        {
            "month": name,
            **money("income", found.get((name, "income"), 0)),
            **money("expense", found.get((name, "expense"), 0)),
        }
        for name in names
    ]
