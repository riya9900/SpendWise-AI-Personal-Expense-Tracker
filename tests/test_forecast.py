"""Phase 7: forecasting. All data is invented here and checked by hand."""
from datetime import date

import pytest

from ml.forecast import (choose_method, forecast, month_number, month_text,
                         walk_forward)

TODAY = date(2026, 12, 15)  # last finished month: November 2026


def expense(month, rupees, category="Food", day=3, type_="expense"):
    return {"type": type_, "amount_paise": rupees * 100, "category": category,
            "date": f"{month}-{day:02d}"}


def months(values, last="2026-11", category="Food"):
    """One expense per month, ending at `last`. None leaves a gap."""
    start = month_number(last) - len(values) + 1
    return [expense(month_text(start + i), v, category)
            for i, v in enumerate(values) if v is not None]


def test_moving_average_and_comparisons():
    result = forecast(months([100, 200, 600]), TODAY)
    assert result["status"] == "ok"
    assert result["target_month"] == "2027-01" and result["data_through"] == "2026-11"
    assert result["forecast"]["predicted"] == "300.00"
    assert result["model"]["key"] == "last3"
    assert result["model"]["evaluation"] == {
        "status": "not_evaluated", "test_months": 0,
        "mae_paise": None, "baseline_mae_paise": None}
    assert (result["forecast"]["low"], result["forecast"]["high"]) == ("100.00", "600.00")
    last = result["comparisons"][0]
    assert last["amount"] == "600.00" and last["difference_paise"] == -30000
    assert last["percent"] == -50.0


@pytest.mark.parametrize("values", [[], [100], [100, 200]])
def test_insufficient_history(values):
    result = forecast(months(values), TODAY)
    assert result["status"] == "insufficient_data"
    assert result["forecast"] is None and result["model"] is None
    assert result["categories"] == []


def test_current_month_is_shown_but_never_learned_from():
    rows = months([100, 100, 100])
    result = forecast(rows + [expense("2026-12", 99999), expense("2027-02", 5)], TODAY)
    assert result["forecast"]["predicted"] == "100.00"
    assert result["current_month"]["expense"] == "99999.00"
    assert [m["month"] for m in result["history"]] == ["2026-09", "2026-10", "2026-11"]


def test_income_is_ignored():
    rows = months([100, 100, 100]) + [expense("2026-10", 50000, "Salary", type_="income")]
    assert forecast(rows, TODAY)["forecast"]["predicted"] == "100.00"


def test_missing_month_is_not_zero():
    result = forecast(months([300, None, 300, 300]), TODAY)
    assert result["forecast"]["predicted"] == "300.00"
    assert [m["recorded"] for m in result["history"]] == [True, False, True, True]
    assert any("2026-09" in note and "not as zero" in note for note in result["notes"])


def test_no_recent_records():
    result = forecast(months([100, 100, 100], last="2026-08"), TODAY)
    assert result["status"] == "insufficient_data"
    assert "nothing recent" in result["message"]


def test_first_month_started_late_is_left_out():
    rows = months([100, 100, 100]) + [expense("2026-08", 5, day=25)]
    result = forecast(rows, TODAY)
    assert result["months_recorded"] == 3
    assert result["forecast"]["predicted"] == "100.00"


def test_zero_current_month_and_empty_database():
    assert forecast(months([100, 100, 100]), TODAY)["current_month"]["expense"] == "0.00"
    empty = forecast([], TODAY)
    assert empty["history"] == [] and empty["current_month"]["expense_paise"] == 0


def test_evaluation_never_sees_the_future():
    """Changing later months must not change earlier predictions."""
    series = [(i, v) for i, v in enumerate([10, 20, 30, 40, 50, 60, 70, 80, 90, 100])]
    changed = series[:-2] + [(8, 999999), (9, 999999)]
    a = walk_forward(series, ["last3", "trend"], 6)
    b = walk_forward(changed, ["last3", "trend"], 6)
    assert [p for _, p in a] == [p for _, p in b]
    # First target is month 7: it may use months 0 to 5 only.
    assert a[0][1]["last3"] == 50


def test_trend_is_chosen_only_when_it_clearly_wins():
    rising = [(i, 100000 + 10000 * i) for i in range(18)]
    key, candidates, evaluation, _ = choose_method(rising)
    assert key == "trend" and len(candidates) == 4
    assert evaluation["status"] == "tested"
    assert evaluation["mae_paise"] < evaluation["baseline_mae_paise"]

    flat = [(i, 100000) for i in range(18)]
    assert choose_method(flat)[0] == "last3"


def test_mae_is_computed_correctly():
    series = [(i, v) for i, v in enumerate([100, 100, 100, 100, 160, 220])]
    # Targets 4 and 5 are predicted as 100: errors 60 and 120.
    evaluation = choose_method(series)[2]
    assert evaluation == {"status": "limited", "test_months": 2,
                          "mae_paise": 90, "baseline_mae_paise": 90}


def test_falling_trend_is_never_negative():
    values = [1800 - 100 * i for i in range(18)]
    assert forecast(months(values), TODAY)["forecast"]["predicted_paise"] >= 0


def test_unusual_month_is_mentioned():
    result = forecast(months([100, 100, 100, 900, 100]), TODAY)
    assert any("Unusually high" in note and "2026-10" in note for note in result["notes"])


def test_categories_only_with_enough_history():
    assert forecast(months([100] * 5), TODAY)["categories"] == []
    rows = months([100] * 8) + months([50, None, None, None, None, None], category="Health")
    result = forecast(rows, TODAY)
    assert [c["category"] for c in result["categories"]] == ["Food"]
    assert result["categories"][0]["predicted"] == "100.00"
    assert result["categories"][0]["mae_paise"] == 0


def test_end_month_hides_later_data():
    rows = months([100, 100, 100, 900, 900])
    result = forecast(rows, TODAY, end_month="2026-09")
    assert result["forecast"]["predicted"] == "100.00"
    assert result["target_month"] == "2026-11"
    with pytest.raises(ValueError):
        forecast(rows, TODAY, end_month="2026-12")


def test_year_boundary():
    result = forecast(months([1, 2, 3], last="2026-12"), date(2027, 1, 1))
    assert result["target_month"] == "2027-02" and result["data_through"] == "2026-12"


# --- API ---------------------------------------------------------------------

def fill_recent_months(client, count=4):
    food = next(c["id"] for c in client.get("/api/categories").get_json()["categories"]
                if c["name"] == "Food")
    this_month = month_number(date.today())
    for back in range(1, count + 1):
        assert client.post("/api/transactions", json={
            "type": "expense", "amount": 500, "category_id": food,
            "date": f"{month_text(this_month - back)}-02"}).status_code == 201


def test_api_empty(client):
    data = client.get("/api/forecast").get_json()
    assert data["status"] == "insufficient_data" and data["forecast"] is None


def test_api_forecast_is_read_only(client):
    fill_recent_months(client)
    before = client.get("/api/transactions").get_json()
    response = client.get("/api/forecast")
    assert response.status_code == 200
    data = response.get_json()
    assert data["forecast"]["predicted"] == "500.00"
    assert data["model"]["evaluation"]["status"] == "not_evaluated" or \
        data["model"]["evaluation"]["test_months"] > 0
    assert client.get("/api/transactions").get_json() == before
    assert client.post("/api/forecast").status_code == 405


@pytest.mark.parametrize("query", [
    "end_month=2026-13", "end_month=abc", "end_month=2999-01", "end_month=",
    "end_month=0001-01", "end_month=2026-01-01", "start_date=2026-01-01",
    f"end_month={date.today():%Y-%m}",
])
def test_api_invalid_options(client, query):
    response = client.get(f"/api/forecast?{query}")
    assert response.status_code == 400 and response.get_json()["details"]


def test_api_without_scikit_learn(client, monkeypatch):
    def missing(*args):
        raise ImportError("sklearn")
    monkeypatch.setattr("app.routes.forecast.forecast", missing)
    assert client.get("/api/forecast").status_code == 503
    assert client.get("/").status_code == 200
