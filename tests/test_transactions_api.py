"""Tests that call the API the way a browser would."""
import pytest

URL = "/api/transactions"


@pytest.fixture
def ids(client):
    """Look up category ids by (name, type)."""
    categories = client.get("/api/categories").get_json()["categories"]
    return {(c["name"], c["type"]): c["id"] for c in categories}


@pytest.fixture
def expense(ids):
    return {
        "type": "expense",
        "amount": 250.50,
        "category_id": ids["Food", "expense"],
        "date": "2026-12-31",
        "description": "Dinner",
        "payment_method": "UPI",
    }


def add(client, data, **changes):
    response = client.post(URL, json={**data, **changes})
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def saved(client):
    return client.get(URL).get_json()["transactions"]


def test_categories_are_listed(client):
    assert len(client.get("/api/categories").get_json()["categories"]) == 14


# --- create ---
def test_create_expense(client, expense):
    response = client.post(URL, json=expense)
    body = response.get_json()
    assert response.status_code == 201
    assert response.headers["Location"] == f"{URL}/{body['id']}"
    assert body["amount"] == "250.50"
    assert body["amount_paise"] == 25050
    assert body["category"] == "Food"
    assert body["category_source"] == "user"


def test_create_income_without_optional_fields(client, ids):
    body = add(client, {
        "type": "income",
        "amount": "50000",
        "category_id": ids["Salary", "income"],
        "date": "2026-12-01",
    })
    assert body["amount"] == "50000.00"
    assert body["description"] == ""
    assert body["payment_method"] is None


@pytest.mark.parametrize(
    "field, value",
    [
        ("amount", 0), ("amount", -10), ("amount", "ten"), ("amount", 1.005),
        ("amount", True), ("amount", None),
        ("type", "transfer"), ("type", None), ("type", ["expense"]),
        ("category_id", 9999), ("category_id", "1"), ("category_id", True),
        ("category_id", 10**30), ("category_id", None),
        ("date", "2026-02-30"), ("date", "tomorrow"), ("date", None),
        ("description", "x" * 201), ("description", 5), ("description", "\ud800"),
        ("payment_method", "x" * 31),
        ("id", 7), ("category_source", "model"),
    ],
)
def test_create_rejects_bad_data(client, expense, field, value):
    response = client.post(URL, json={**expense, field: value})
    assert response.status_code == 400
    assert field in response.get_json()["details"]
    assert saved(client) == []  # nothing reached the database


def test_create_rejects_wrong_category_type(client, expense, ids):
    response = client.post(
        URL, json={**expense, "category_id": ids["Salary", "income"]}
    )
    assert response.status_code == 400
    assert "income" in response.get_json()["details"]["category_id"]


def test_all_problems_are_reported_together(client):
    details = client.post(URL, json={}).get_json()["details"]
    assert set(details) == {"type", "amount", "category_id", "date"}


@pytest.mark.parametrize(
    "body", ["not json", "", "[1]", "null", '{"amount": NaN}', b"\xff"]
)
def test_create_rejects_bad_body(client, body):
    response = client.post(URL, data=body, content_type="application/json")
    assert response.status_code == 400
    assert "error" in response.get_json()


def test_create_requires_json_content_type(client):
    response = client.post(URL, data={"amount": "5"})
    assert response.status_code == 415
    assert "error" in response.get_json()


# --- read ---
def test_empty_list(client):
    assert client.get(URL).get_json() == {"transactions": [], "count": 0}


def test_get_one(client, expense):
    created = add(client, expense)
    response = client.get(f"{URL}/{created['id']}")
    assert response.status_code == 200
    assert response.get_json() == created


@pytest.mark.parametrize("bad_id", ["999", "0", "-1", "abc", "9" * 30])
def test_unknown_id_is_404(client, expense, bad_id):
    for response in (
        client.get(f"{URL}/{bad_id}"),
        client.put(f"{URL}/{bad_id}", json=expense),
        client.delete(f"{URL}/{bad_id}"),
    ):
        assert response.status_code == 404
        assert "error" in response.get_json()


# --- search and filters ---
@pytest.fixture
def three(client, ids, expense):
    add(client, expense, date="2026-12-10", description="Pizza 50% off")
    add(client, expense, date="2026-11-05", amount=80, description="Metro",
        category_id=ids["Transport", "expense"])
    add(client, expense, type="income", amount=20000, date="2026-12-01",
        category_id=ids["Salary", "income"], description="December pay")


@pytest.mark.parametrize(
    "query, expected",
    [
        ("", ["Pizza 50% off", "December pay", "Metro"]),  # newest first
        ("type=income", ["December pay"]),
        ("q=pizza", ["Pizza 50% off"]),
        ("q=transport", ["Metro"]),  # matches the category name
        ("q=%25", ["Pizza 50% off"]),  # a real % sign
        ("q=_", []),
        ("q=' OR 1=1 --", []),  # SQL injection attempt finds nothing
        ("start_date=2026-12-01&end_date=2026-12-09", ["December pay"]),
        ("min_amount=100&max_amount=300", ["Pizza 50% off"]),
        ("type=expense&end_date=2026-11-30", ["Metro"]),
    ],
)
def test_search_and_filters(client, three, query, expected):
    body = client.get(f"{URL}?{query}").get_json()
    assert [t["description"] for t in body["transactions"]] == expected
    assert body["count"] == len(expected)


def test_filter_by_category(client, three, ids):
    body = client.get(f"{URL}?category_id={ids['Transport', 'expense']}").get_json()
    assert body["count"] == 1


@pytest.mark.parametrize(
    "query",
    [
        "type=x", "category_id=abc", "start_date=2026-99-99", "min_amount=-1",
        "typ=income", "start_date=2026-12-31&end_date=2026-01-01",
        "min_amount=10&max_amount=5",
    ],
)
def test_bad_filters_are_400(client, query):
    response = client.get(f"{URL}?{query}")
    assert response.status_code == 400
    assert response.get_json()["details"]


# --- update ---
def test_update(client, expense, ids):
    created = add(client, expense)
    response = client.put(f"{URL}/{created['id']}", json={
        "type": "expense",
        "amount": "99.99",
        "category_id": ids["Groceries", "expense"],
        "date": "2026-12-30",
    })
    body = response.get_json()
    assert response.status_code == 200
    assert body["amount_paise"] == 9999
    assert body["category"] == "Groceries"
    assert body["description"] == ""  # PUT replaces the whole record
    assert body["created_at"] == created["created_at"]
    assert saved(client) == [body]


@pytest.mark.parametrize(
    "changes", [{"amount": -1}, {"date": "bad"}, {"type": "income"}]
)
def test_bad_update_changes_nothing(client, expense, changes):
    created = add(client, expense)
    response = client.put(f"{URL}/{created['id']}", json={**expense, **changes})
    assert response.status_code == 400
    assert saved(client) == [created]


# --- delete ---
def test_delete(client, expense):
    first = add(client, expense)
    second = add(client, expense)
    response = client.delete(f"{URL}/{first['id']}")
    assert response.status_code == 200
    assert saved(client) == [second]
    assert client.delete(f"{URL}/{first['id']}").status_code == 404


# --- general errors ---
def test_wrong_method_is_json_405(client):
    response = client.delete(URL)
    assert response.status_code == 405
    assert "error" in response.get_json()
    assert "POST" in response.headers["Allow"]


def test_too_large_body_is_413(client):
    response = client.post(URL, data="x" * 20000, content_type="application/json")
    assert response.status_code == 413
