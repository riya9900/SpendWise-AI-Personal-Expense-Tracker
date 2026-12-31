"""The ONLY things the AI can do with your data: eight read-only lookups.

The model never sees SQL and cannot write it. It picks a tool by name; this file
checks every argument and runs ordinary application code. While a tool runs,
SQLite itself is told to refuse writes (PRAGMA query_only).
"""
import json
import re
from datetime import date, timedelta

from ml.anomaly import detect_unusual, format_inr
from ml.forecast import forecast

from ..db import get_db
from . import analytics, insights
from . import transactions as transaction_service

MAX_ROWS = 10
MAX_RESULT_CHARS = 6000


class ToolError(Exception):
    pass


# --- Checking arguments --------------------------------------------------------

def month_argument(value, today):
    """"2026-12" -> date(2026, 12, 1). Missing means the current month."""
    if value in (None, ""):
        return today.replace(day=1)
    if not isinstance(value, str) or not re.fullmatch(r"(19|20)\d\d-(0[1-9]|1[0-2])", value):
        raise ToolError("month must be written as YYYY-MM.")
    month = date(int(value[:4]), int(value[5:]), 1)
    if month > today:
        raise ToolError("That month has not started yet.")
    return month


def whole_number(value, default, high):
    if value is None:
        return default
    if type(value) is not int or not 1 <= value <= high:
        raise ToolError(f"Use a whole number from 1 to {high}.")
    return value


def category_argument(value):
    if value in (None, ""):
        return None
    names = [c["name"] for c in transaction_service.list_categories() if c["type"] == "expense"]
    for name in names:
        if isinstance(value, str) and value.strip().lower() == name.lower():
            return name
    raise ToolError("Unknown expense category. The categories are: " + ", ".join(names) + ".")


def clean_text(text):
    """Descriptions are your own free text: keep them short and on one line."""
    return " ".join(str(text or "").split())[:60]


def readable(value):
    """Replace every *_paise number with a rupee string, so the model never
    has to divide by 100. Internal ids are dropped."""
    if isinstance(value, list):
        return [readable(item) for item in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if key in ("id", "category_id"):
            continue
        if key.endswith("_paise"):
            result[key[:-6]] = (item if item is None else
                                ("-" if item < 0 else "") + format_inr(abs(item)))
        elif f"{key}_paise" not in value:
            result[key] = readable(item)
    return result


def month_facts(month, today):
    end = analytics.last_day(month)
    return {"month": month.strftime("%Y-%m"), "still_in_progress": month <= today <= end,
            **analytics.totals(month, end)}


# --- The tools -----------------------------------------------------------------

def month_summary(today, month=None):
    month = month_argument(month, today)
    facts = month_facts(month, today)
    facts["savings_rate_percent"] = analytics.percent(facts["net_paise"], facts["income_paise"])
    return facts


def spending_by_category(today, month=None, category=None):
    month = month_argument(month, today)
    name = category_argument(category)
    result = analytics.expense_by_category(month, analytics.last_day(month))
    if name:
        found = [c for c in result["categories"] if c["category"] == name]
        result["categories"] = found or [{"category": name, "amount_paise": 0, "count": 0}]
    return {"month": month.strftime("%Y-%m"),
            "still_in_progress": month <= today <= analytics.last_day(month), **result}


def compare_months(today, month_a=None, month_b=None):
    if not month_a or not month_b:
        raise ToolError("Give both month_a and month_b.")
    first, second = sorted((month_argument(month_a, today), month_argument(month_b, today)))
    one, two = month_facts(first, today), month_facts(second, today)
    difference = two["expense_paise"] - one["expense_paise"]
    result = {"earlier": one, "later": two, "expense_difference_paise": difference,
              "expense_change_percent": analytics.percent(difference, one["expense_paise"])}
    if two["still_in_progress"] and first != second:
        days = min(today.day, analytics.last_day(first).day)
        same = analytics.totals(first, first + timedelta(days=days - 1))
        result["earlier_same_days_only"] = same
        result["note"] = ("The later month is not finished. For a fair comparison use "
                          "earlier_same_days_only.")
    return result


def recent_transactions(today, limit=None, month=None, category=None, sort=None):
    limit = whole_number(limit, 5, MAX_ROWS)
    name = category_argument(category)
    if sort not in (None, "newest", "largest"):
        raise ToolError("sort must be newest or largest.")
    rows = transaction_service.list_transactions({})
    if month:
        prefix = month_argument(month, today).strftime("%Y-%m")
        rows = [r for r in rows if r["date"].startswith(prefix)]
    if name:
        rows = [r for r in rows if r["category"] == name and r["type"] == "expense"]
    if sort == "largest":
        rows = sorted((r for r in rows if r["type"] == "expense"),
                      key=lambda r: -r["amount_paise"])
    return {"matching_records": len(rows), "shown": min(limit, len(rows)),
            "transactions": [{"date": r["date"], "type": r["type"], "category": r["category"],
                              "amount_paise": r["amount_paise"],
                              "description": clean_text(r["description"])}
                             for r in rows[:limit]]}


def monthly_history(today, months=None):
    months = whole_number(months, 3, 12)
    rows = analytics.monthly(today, months)
    for row in rows:
        row["still_in_progress"] = row["month"] == today.strftime("%Y-%m")
    return {"months": rows, "note": "A month showing zero may simply have no records."}


def expense_forecast(today):
    history = transaction_service.list_transactions({"type": "expense"})
    result = forecast(history, today)
    keep = ("status", "message", "target_month", "data_through", "months_recorded",
            "forecast", "categories", "notes")
    return {"this_is_an_estimate": True, **{k: result[k] for k in keep}}


def unusual_spending(today, month=None):
    result = detect_unusual(transaction_service.list_transactions({"type": "expense"}))
    found = result["anomalies"]
    if month:
        prefix = month_argument(month, today).strftime("%Y-%m")
        found = [a for a in found if a["date"].startswith(prefix)]
    return {"status": result["status"], "expense_count": result["expense_count"],
            "required_expenses": result["required_expenses"],
            "required_days": result["required_days"], "flagged_count": len(found),
            "meaning": "Flagged means different from the usual pattern, not fraud.",
            "flagged": [{"date": a["date"], "category": a["category"],
                         "amount_paise": a["amount_paise"],
                         "description": clean_text(a["description"]),
                         "reasons": a["reasons"]} for a in found[:MAX_ROWS]]}


def financial_insights(today, month=None):
    result = insights.build_insights(month_argument(month, today), today)
    return {"month": result["month"], "period": result["period"]["text"],
            "insights": [{"title": c["title"], "description": c["description"]}
                         for c in result["insights"]],
            "notes": result["notes"]}


MONTH = {"type": "string", "description": "YYYY-MM. Leave out for the current month."}
CATEGORY = {"type": "string", "description": "Expense category name, for example Food."}

# name: (function, label shown to you, description for the model, parameters, required)
TOOLS = {
    "get_month_summary": (month_summary, "Monthly summary",
        "Income, expenses, net and savings rate of one month.", {"month": MONTH}, []),
    "get_spending_by_category": (spending_by_category, "Spending by category",
        "Expenses of one month by category, largest first.",
        {"month": MONTH, "category": CATEGORY}, []),
    "compare_months": (compare_months, "Month comparison", "Compare two months.",
        {"month_a": MONTH, "month_b": MONTH}, ["month_a", "month_b"]),
    "get_recent_transactions": (recent_transactions, "Transactions",
        "Up to 10 individual transactions.",
        {"limit": {"type": "integer"}, "month": {"type": "string", "description": "YYYY-MM"},
         "category": CATEGORY, "sort": {"type": "string", "enum": ["newest", "largest"]}}, []),
    "get_monthly_history": (monthly_history, "Monthly history",
        "Income and expense of the last 1-12 months, including the current one.",
        {"months": {"type": "integer"}}, []),
    "get_expense_forecast": (expense_forecast, "Forecast",
        "The app's estimate of next month's expenses.", {}, []),
    "get_unusual_spending": (unusual_spending, "Unusual spending",
        "Expenses flagged as unusual.", {"month": {"type": "string",
        "description": "YYYY-MM. Leave out for all time."}}, []),
    "get_financial_insights": (financial_insights, "Insights",
        "The app's rule-based observations about one month.", {"month": MONTH}, []),
}


def definitions():
    """The list of tools in the format the provider expects."""
    return [{"type": "function", "function": {
        "name": name, "description": text,
        "parameters": {"type": "object", "properties": parameters, "required": required,
                       "additionalProperties": False}}}
        for name, (_, _, text, parameters, required) in TOOLS.items()]


def run_tool(name, arguments_text, today):
    """Run one approved tool. Always returns a dictionary, never raises."""
    if name not in TOOLS:
        return {"error": "There is no such tool."}
    function, _, _, parameters, _ = TOOLS[name]
    try:
        arguments = json.loads(arguments_text or "{}")
        if not isinstance(arguments, dict) or set(arguments) - set(parameters):
            raise ToolError("Unknown arguments.")
    except (ValueError, TypeError, RecursionError):
        return {"error": "The arguments were not valid JSON."}
    except ToolError as error:
        return {"error": str(error)}

    connection = get_db()
    connection.execute("PRAGMA query_only = ON")  # SQLite now refuses any write
    try:
        result = readable(function(today, **arguments))
    except ToolError as error:
        return {"error": str(error)}
    except Exception as error:  # a broken tool must not become a made-up answer
        from flask import current_app
        current_app.logger.warning("Assistant tool %s failed: %s", name, type(error).__name__)
        return {"error": "This lookup failed."}
    finally:
        connection.execute("PRAGMA query_only = OFF")
    if len(json.dumps(result, ensure_ascii=False)) > MAX_RESULT_CHARS:
        return {"error": "Too much data. Ask about a shorter period."}
    return result
