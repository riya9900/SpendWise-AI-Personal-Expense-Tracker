"""Check the dashboard figures against amounts added up by hand."""
from datetime import date

import pytest

from app.services.analytics import format_rupees, last_day, previous_period

DECEMBER = "start_date=2026-12-01&end_date=2026-12-31"


@pytest.fixture
def add(client):
    categories = client.get("/api/categories").get_json()["categories"]
    ids = {(c["name"], c["type"]): c["id"] for c in categories}

    def add(amount, category, day, type_="expense"):
        response = client.post("/api/transactions", json={
            "type": type_, "amount": amount,
            "category_id": ids[category, type_], "date": day,
        })
        assert response.status_code == 201
        return response.get_json()

    return add


@pytest.fixture
def sample(add):
    add("30000", "Salary", "2026-12-01", "income")
    add("0.10", "Food", "2026-12-01")
    add("0.20", "Food", "2026-12-31")
    add("4999.70", "Rent", "2026-12-15")
    add("20000", "Salary", "2026-11-01", "income")
    add("4000", "Food", "2026-11-30")
    add("999", "Food", "2027-01-01")  # outside December


def get(client, name, query=""):
    response = client.get(f"/api/analytics/{name}?{query}")
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def test_month_totals_savings_and_comparison(client, sample):
    data = get(client, "summary", DECEMBER)
    now = data["current"]
    assert (now["income"], now["expense"], now["net"]) == ("30000.00", "5000.00", "25000.00")
    assert now["count"] == 4
    assert data["savings_rate"] == 83.3
    assert data["previous"]["start_date"] == "2026-11-01"
    assert data["previous"]["end_date"] == "2026-11-30"
    assert data["changes"]["income"] == {
        "difference_paise": 1000000, "difference": "10000.00", "percent": 50.0}
    assert data["changes"]["expense"]["percent"] == 25.0
    assert data["has_transactions"] is True


def test_spending_more_than_income(client, add):
    add(100, "Salary", "2026-12-02", "income")
    add(150, "Food", "2026-12-02")
    data = get(client, "summary", DECEMBER)
    assert data["current"]["net"] == "-50.00"
    assert data["savings_rate"] == -50.0


def test_empty_database(client):
    data = get(client, "summary", DECEMBER)
    assert data["current"]["income_paise"] == 0
    assert data["current"]["net"] == "0.00"
    assert data["savings_rate"] is None
    assert data["changes"]["expense"]["percent"] is None
    assert data["has_transactions"] is False
    assert get(client, "categories", DECEMBER)["categories"] == []
    months = get(client, "monthly", "end_month=2026-12&months=3")["months"]
    assert [m["month"] for m in months] == ["2026-10", "2026-11", "2026-12"]
    assert all(m["income_paise"] == 0 and m["expense_paise"] == 0 for m in months)


def test_month_without_transactions(client, sample):
    data = get(client, "summary", "start_date=2026-06-01&end_date=2026-06-30")
    assert data["current"]["count"] == 0
    assert data["has_transactions"] is True


def test_no_dates_means_current_month(client, add):
    today = date.today()
    add(75, "Food", today.isoformat())
    data = get(client, "summary")
    assert data["current"]["start_date"] == today.replace(day=1).isoformat()
    assert data["current"]["end_date"] == last_day(today).isoformat()
    assert data["current"]["expense"] == "75.00"


def test_custom_range_includes_both_ends(client, sample):
    data = get(client, "summary", "start_date=2026-11-30&end_date=2026-12-01")
    assert data["current"]["expense"] == "4000.10"
    assert data["previous"]["start_date"] == "2026-11-28"
    assert data["previous"]["end_date"] == "2026-11-29"


def test_categories(client, sample):
    data = get(client, "categories", DECEMBER)
    assert data["total"] == "5000.00"
    assert [(c["category"], c["amount"], c["percent"]) for c in data["categories"]] == [
        ("Rent", "4999.70", 100.0), ("Food", "0.30", 0.0)]


def test_monthly_series_crosses_the_year(client, sample):
    months = get(client, "monthly", "end_month=2027-01&months=4")["months"]
    assert [(m["month"], m["income"], m["expense"]) for m in months] == [
        ("2026-10", "0.00", "0.00"),
        ("2026-11", "20000.00", "4000.00"),
        ("2026-12", "30000.00", "5000.00"),
        ("2027-01", "0.00", "999.00"),
    ]


def test_figures_follow_edits_and_deletes(client, add):
    item = add(500, "Food", "2026-12-05")
    client.put(f"/api/transactions/{item['id']}", json={
        "type": "expense", "amount": 200,
        "category_id": item["category_id"], "date": "2026-12-05"})
    assert get(client, "summary", DECEMBER)["current"]["expense"] == "200.00"
    client.delete(f"/api/transactions/{item['id']}")
    assert get(client, "summary", DECEMBER)["current"]["expense"] == "0.00"


@pytest.mark.parametrize(
    "path",
    [
        "summary?start_date=2026-12-01",
        "summary?start_date=2026-12-31&end_date=2026-12-01",
        "summary?start_date=2026-02-30&end_date=2026-03-01",
        "summary?month=2026-12",
        "categories?start_date=x&end_date=y",
        "monthly?end_month=2026-13",
        "monthly?months=0",
        "monthly?months=25",
        "monthly?months=abc",
    ],
)
def test_bad_options_are_400(client, path):
    response = client.get(f"/api/analytics/{path}")
    assert response.status_code == 400
    assert response.get_json()["details"]


@pytest.mark.parametrize(
    "path",
    [
        "summary?start_date=0001-01-01&end_date=9999-12-31",
        "monthly?end_month=0001-01&months=24",
        "monthly?end_month=9999-12&months=24",
    ],
)
def test_extreme_dates_do_not_crash(client, path):
    assert client.get(f"/api/analytics/{path}").status_code == 200


def test_previous_period_of_march_is_february():
    assert previous_period(date(2028, 3, 1), date(2028, 3, 31)) == (
        date(2028, 2, 1), date(2028, 2, 29))


@pytest.mark.parametrize(
    "paise, text", [(0, "0.00"), (5, "0.05"), (-5, "-0.05"), (-25050, "-250.50")])
def test_format_rupees(paise, text):
    assert format_rupees(paise) == text
