"""Phase 8: every expected figure below is worked out by hand."""
from datetime import date

import pytest

from app.services.insights import build_insights, periods

TODAY = date(2027, 1, 10)
NOV, DEC, JAN = date(2026, 11, 1), date(2026, 12, 1), date(2027, 1, 1)


@pytest.fixture
def add(client):
    ids = {(c["name"], c["type"]): c["id"]
           for c in client.get("/api/categories").get_json()["categories"]}

    def add(day, category, rupees, type_="expense"):
        assert client.post("/api/transactions", json={
            "type": type_, "amount": rupees, "category_id": ids[category, type_],
            "date": day}).status_code == 201

    return add


@pytest.fixture
def two_months(add):
    """November: spent 3000, earned 10000. December: spent 4500, earned 10000."""
    add("2026-11-01", "Salary", 10000, "income")
    for day, category, rupees in [("01", "Food", 1000), ("10", "Transport", 1500), ("20", "Health", 500)]:
        add(f"2026-11-{day}", category, rupees)
    add("2026-12-01", "Salary", 10000, "income")
    for day, category, rupees in [("02", "Food", 3000), ("10", "Transport", 500),
                                  ("20", "Shopping", 1000)]:
        add(f"2026-12-{day}", category, rupees)


def cards(app, month=DEC, today=TODAY):
    with app.app_context():
        result = build_insights(month, today)
    return {c["id"]: c for c in result["insights"]}, result


def test_monthly_comparison(app, two_months):
    found, result = cards(app)
    spending = found["spending"]
    assert spending["title"] == "Your spending increased by 50%"
    assert spending["values"]["difference_paise"] == 150000
    assert spending["comparison_period"] == {"start_date": "2026-11-01", "end_date": "2026-11-30"}
    assert "1 Nov 2026 to 30 Nov 2026" in spending["description"]
    assert result["disclaimer"].endswith("Not financial advice.")


def test_highest_category_and_changes(app, two_months):
    found, _ = cards(app)
    top = found["top-category"]
    assert top["title"] == "Food is your highest expense category"
    assert top["values"]["share_percent"] == 66.7 and "200%" in top["description"]
    assert found["category-Shopping"]["title"] == "New Shopping spending"
    assert found["category-Shopping"]["values"]["percent"] is None  # no % from zero
    assert found["category-Transport"]["title"] == "Your Transport expenses decreased"


def test_no_duplicate_insights(app, two_months):
    found, result = cards(app)
    assert len(found) == result["count"]  # ids are unique
    assert len({c["title"] for c in found.values()}) == result["count"]
    assert "category-Food" not in found  # already said in the top-category card


def test_savings_and_rate_change(app, two_months):
    savings = cards(app)[0]["savings"]
    assert savings["title"] == "Your savings rate fell to 55%"
    assert savings["values"]["net_paise"] == 550000
    assert savings["values"]["previous_savings_rate"] == 70.0


def test_overspending_and_no_income(app, add):
    add("2026-12-01", "Salary", 100, "income")
    add("2026-12-02", "Food", 150)
    assert "₹50.00 more than income" in cards(app)[0]["savings"]["title"]
    add("2026-11-02", "Food", 150)
    november = cards(app, NOV)[0]["savings"]
    assert november["title"] == "No income recorded"
    assert "savings_rate" not in november["values"]


def test_zero_previous_month_has_no_percentage(app, add):
    for day in ("02", "03", "04"):
        add(f"2026-12-{day}", "Food", 100)
    found, result = cards(app)
    assert found["spending"]["comparison_period"] is None
    assert "increased" not in found["spending"]["title"]
    assert any("at least 3" in note for note in result["notes"])


def test_records_starting_late_are_not_compared(app, add):
    for day in ("25", "26", "27"):
        add(f"2026-11-{day}", "Food", 100)
        add(f"2026-12-{day}", "Food", 900)
    found, result = cards(app)
    assert found["spending"]["comparison_period"] is None
    assert any("part-way" in note for note in result["notes"])


def test_empty(app):
    result = cards(app)[1]
    assert result["status"] == "no_data" and result["insights"] == []


def test_month_in_progress_compares_the_same_days(app, add):
    for day in ("01", "02", "03"):
        add(f"2026-12-{day}", "Food", 100)
        add(f"2027-01-{day}", "Food", 200)
    add("2026-12-25", "Food", 5000)  # after day 10: not part of the comparison
    add("2027-01-28", "Food", 9999)  # dated in the future: not counted yet
    found, result = cards(app, JAN)
    assert result["period"]["in_progress"] is True
    assert found["spending"]["values"]["expense_paise"] == 60000
    assert found["spending"]["values"]["previous_expense_paise"] == 30000
    assert found["spending"]["comparison_period"]["end_date"] == "2026-12-10"


@pytest.mark.parametrize("today, previous_end", [
    (date(2027, 3, 30), date(2027, 2, 28)), (date(2027, 3, 5), date(2027, 2, 5))])
def test_periods_around_short_months(today, previous_end):
    assert periods(date(2027, 3, 1), today)[1][1] == previous_end


def test_daily_pattern_needs_enough_data(app, add):
    for day in range(1, 7):
        add(f"2026-12-{day:02d}", "Food", 310)
    assert "daily" not in cards(app)[0]
    add("2026-12-07", "Food", 620)
    daily = cards(app)[0]["daily"]
    assert daily["values"]["average_per_day_paise"] == 8000  # 2480 / 31 days
    assert daily["values"]["highest_day"] == "2026-12-07"
    assert "abnormal" not in str(daily).lower() and "unusual" not in str(daily).lower()


def test_usual_month(app, add):
    add("2026-10-01", "Food", 1000)
    add("2026-11-01", "Food", 3000)
    add("2026-12-05", "Food", 3000)
    usual = cards(app)[0]["usual-month"]
    assert usual["values"]["average_paise"] == 200000 and usual["values"]["percent"] == 150.0


def test_api(client, add):
    assert client.get("/api/insights").get_json()["status"] == "no_data"
    add(date.today().isoformat(), "Food", 50)
    before = client.get("/api/transactions").get_json()
    data = client.get("/api/insights").get_json()
    assert data["status"] == "ok" and data["month"] == f"{date.today():%Y-%m}"
    keys = {"id", "type", "severity", "title", "description", "values",
            "period", "comparison_period"}
    assert all(keys == set(c) for c in data["insights"])
    assert client.get("/api/transactions").get_json() == before
    assert client.post("/api/insights").status_code == 405


@pytest.mark.parametrize("query", [
    "month=2026-13", "month=abc", "month=2999-01", "month=", "month=0001-01",
    "start_date=2026-01-01"])
def test_api_invalid(client, query):
    response = client.get(f"/api/insights?{query}")
    assert response.status_code == 400 and response.get_json()["details"]


def test_no_rate_change_without_enough_earlier_expenses(app, add):
    add("2026-11-01", "Salary", 1000, "income")  # no November expenses
    add("2026-12-01", "Salary", 1000, "income")
    add("2026-12-02", "Food", 500)
    savings = cards(app)[0]["savings"]
    assert savings["comparison_period"] is None
    assert savings["title"] == "You saved ₹500.00 (50% of income)"
