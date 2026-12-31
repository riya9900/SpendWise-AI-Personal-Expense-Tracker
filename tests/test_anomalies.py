"""Phase 6: Isolation Forest detection and its API.

The data here is invented inside the tests; the app never shows made-up results.
"""
from datetime import date, timedelta

import pytest

from ml.anomaly import MIN_EXPENSES, detect_unusual, format_inr

START = date(2026, 10, 1)


def expense(number, rupees, category, day, type_="expense"):
    return {"id": number, "type": type_, "amount_paise": round(rupees * 100),
            "category": category, "description": f"item {number}",
            "date": (START + timedelta(days=day)).isoformat()}


def history(days=60):
    """An ordinary life: daily food, travel every other day, monthly rent."""
    rows = []
    for day in range(days):
        rows.append(expense(len(rows) + 1, 120 + (day * 37) % 80, "Food", day))
        if day % 2 == 0:
            rows.append(expense(len(rows) + 1, 50 + (day * 13) % 40, "Transport", day))
        if day % 30 == 0:
            rows.append(expense(len(rows) + 1, 5000, "Rent", day))
    return rows


def flagged(rows):
    return [a["id"] for a in detect_unusual(rows)["anomalies"]]


def test_normal_history_has_no_flags():
    result = detect_unusual(history())
    assert result["status"] == "ok"
    assert result["anomalies"] == []  # includes the monthly rent


def test_very_large_expense_is_flagged_with_a_true_reason():
    rows = history() + [expense(999, 2400, "Food", 45)]
    result = detect_unusual(rows)
    assert [a["id"] for a in result["anomalies"]] == [999]
    found = result["anomalies"][0]
    assert found["score"] > result["threshold"]
    assert "times your usual ₹" in found["reasons"][0] and "Food" in found["reasons"][0]
    assert "fraud" not in str(result).lower()


def test_first_large_expense_in_a_new_category():
    rows = history() + [expense(999, 45000, "Shopping", 20)]
    found = detect_unusual(rows)["anomalies"][0]
    assert found["id"] == 999 and "few Shopping expenses" in found["reasons"][0]


def test_unusually_busy_day():
    extra = [expense(900 + i, 130, "Food", 31) for i in range(10)]
    found = detect_unusual(history() + extra)["anomalies"]
    assert found and all(a["date"] == (START + timedelta(31)).isoformat() for a in found)
    assert "expenses on this date" in found[0]["reasons"][0]


def test_unusually_small_amount_is_not_listed():
    assert flagged(history() + [expense(999, 1, "Food", 45)]) == []


def test_identical_records_are_not_unusual():
    assert flagged([expense(i, 100, "Food", i) for i in range(40)]) == []


def test_income_is_ignored():
    rows = history() + [expense(999, 900000, "Salary", 3, "income")]
    assert flagged(rows) == []
    only_income = [expense(i, 100, "Salary", i, "income") for i in range(50)]
    assert detect_unusual(only_income)["expense_count"] == 0


@pytest.mark.parametrize("rows", [
    [],
    [expense(i, 100, "Food", i) for i in range(MIN_EXPENSES - 1)],
    [expense(i, 100 + i, "Food", i % 5) for i in range(60)],  # only 5 days
])
def test_insufficient_data(rows):
    result = detect_unusual(rows)
    assert result["status"] == "insufficient_data" and result["anomalies"] == []


def test_same_input_same_result_and_input_unchanged():
    rows = history() + [expense(999, 2400, "Food", 45)]
    before = [dict(r) for r in rows]
    assert detect_unusual(rows) == detect_unusual(list(reversed(rows)))
    assert rows == before


@pytest.mark.parametrize("bad", [
    {}, {"id": 1, "type": "expense", "amount_paise": 0, "category": "Food", "date": "2026-01-01"},
    {"id": 1, "type": "expense", "amount_paise": 1.5, "category": "Food", "date": "2026-01-01"},
])
def test_invalid_rows_are_refused(bad):
    with pytest.raises(ValueError):
        detect_unusual([bad])


def test_format_inr():
    assert format_inr(5) == "₹0.05"
    assert format_inr(12345678) == "₹1,23,456.78"
    assert format_inr(1000000000) == "₹1,00,00,000.00"


# --- API ---------------------------------------------------------------------

def fill(client, rows):
    categories = client.get("/api/categories").get_json()["categories"]
    ids = {c["name"]: c["id"] for c in categories if c["type"] == "expense"}
    for row in rows:
        assert client.post("/api/transactions", json={
            "type": "expense", "amount": row["amount_paise"] // 100,
            "category_id": ids[row["category"]], "date": row["date"],
            "description": row["description"]}).status_code == 201


def test_api_empty_database(client):
    data = client.get("/api/anomalies").get_json()
    assert data["status"] == "insufficient_data" and data["count"] == 0


def test_api_returns_details_filters_by_date_and_changes_nothing(client):
    fill(client, history() + [expense(999, 2400, "Food", 45)])
    before = client.get("/api/transactions").get_json()
    data = client.get("/api/anomalies").get_json()
    assert data["status"] == "ok" and data["count"] == 1
    found = data["anomalies"][0]
    assert found["description"] == "item 999" and found["category"] == "Food"
    assert found["amount"] == "2400.00" and found["reasons"] and found["score"] > 0.6

    day = found["date"]
    assert client.get(f"/api/anomalies?start_date={day}&end_date={day}").get_json()["count"] == 1
    later = client.get("/api/anomalies?start_date=2027-01-01&end_date=2027-01-31").get_json()
    assert later["count"] == 0 and later["status"] == "ok"
    assert client.get("/api/transactions").get_json() == before


@pytest.mark.parametrize("query", [
    "start_date=2026-01-01", "start_date=x&end_date=y", "threshold=0.1",
    "start_date=2026-02-01&end_date=2026-01-01",
])
def test_api_invalid_options(client, query):
    response = client.get(f"/api/anomalies?{query}")
    assert response.status_code == 400 and response.get_json()["details"]


def test_api_is_read_only(client):
    assert client.post("/api/anomalies").status_code == 405


def test_api_without_scikit_learn(client, monkeypatch):
    def missing(rows):
        raise ImportError("sklearn")
    monkeypatch.setattr("app.routes.anomalies.detect_unusual", missing)
    response = client.get("/api/anomalies")
    assert response.status_code == 503 and "requirements.txt" in response.get_json()["error"]
    assert client.get("/").status_code == 200
