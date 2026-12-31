"""Check the CSV download."""
import csv
import io

import pytest

from app.services.export import HEADERS, safe_cell


def add(client, description, day="2026-12-10", amount="1234.50", method=None):
    categories = client.get("/api/categories").get_json()["categories"]
    food = next(c["id"] for c in categories if c["name"] == "Food")
    response = client.post("/api/transactions", json={
        "type": "expense", "amount": amount, "category_id": food,
        "date": day, "description": description, "payment_method": method,
    })
    assert response.status_code == 201


def download(client, query=""):
    response = client.get(f"/api/export/csv?{query}")
    assert response.status_code == 200
    text = response.data.decode("utf-8-sig")
    return response, list(csv.reader(io.StringIO(text, newline="")))


def test_headers_for_download_and_excel(client):
    response, rows = download(client)
    assert response.content_type == "text/csv; charset=utf-8"
    assert response.headers["Content-Disposition"].startswith(
        'attachment; filename="spendwise-transactions-')
    assert response.headers["Cache-Control"] == "no-store"
    assert response.data.startswith(b"\xef\xbb\xbf")  # UTF-8 marker for Excel
    assert rows == [HEADERS]  # empty database: headings only


def test_rows_keep_commas_quotes_lines_and_hindi(client):
    text = 'Chai, "special"\nचाय ₹'
    add(client, text, method="UPI")
    _, rows = download(client)
    assert rows[1] == ["2026-12-10", "expense", "1234.50", "Food", text, "UPI"]


@pytest.mark.parametrize("text", ["=1+1", "+91", "-5", "@SUM(A1)", "＝1+1"])
def test_formulas_are_neutralised(client, text):
    add(client, text, method=text[:30])
    _, rows = download(client)
    assert rows[1][4] == "'" + text
    assert rows[1][5] == "'" + text


def test_ordinary_text_is_unchanged():
    assert safe_cell("Dinner = fun") == "Dinner = fun"
    assert safe_cell(None) == ""


def test_export_follows_filters(client):
    add(client, "Pizza", "2026-12-10")
    add(client, "Metro", "2026-11-10")
    _, rows = download(client, "start_date=2026-12-01&end_date=2026-12-31")
    assert [r[4] for r in rows[1:]] == ["Pizza"]
    _, rows = download(client, "q=metro&type=expense")
    assert [r[4] for r in rows[1:]] == ["Metro"]


def test_bad_filter_is_json_error_not_a_file(client):
    response = client.get("/api/export/csv?start_date=bad")
    assert response.status_code == 400
    assert response.get_json()["details"]
