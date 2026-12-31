import sqlite3

import pytest

from app.db import DEFAULT_CATEGORIES, init_db


def category_id(db, name, type_):
    row = db.execute(
        "SELECT id FROM categories WHERE name = ? AND type = ?", (name, type_)
    ).fetchone()
    return row["id"]


def valid_transaction(db, **changes):
    """A correct expense; tests change one field to break it."""
    data = {
        "type": "expense",
        "amount_paise": 25000,
        "category_id": category_id(db, "Food", "expense"),
        "description": "Dinner",
        "txn_date": "2026-12-31",
        "category_source": "user",
    }
    data.update(changes)
    return data


def insert(db, data):
    db.execute(
        """INSERT INTO transactions
           (type, amount_paise, category_id, description, txn_date, category_source)
           VALUES (:type, :amount_paise, :category_id, :description,
                   :txn_date, :category_source)""",
        data,
    )


def count(db, table):
    return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_all_categories_are_added(db):
    rows = db.execute("SELECT name, type FROM categories").fetchall()
    assert sorted((r["name"], r["type"]) for r in rows) == sorted(DEFAULT_CATEGORIES)


def test_init_twice_adds_no_duplicates_and_keeps_data(db):
    insert(db, valid_transaction(db))
    db.commit()

    init_db()
    init_db()

    assert count(db, "categories") == len(DEFAULT_CATEGORIES)
    assert count(db, "transactions") == 1


def test_init_db_command(app):
    result = app.test_cli_runner().invoke(args=["init-db"])
    assert result.exit_code == 0
    assert "Database is ready." in result.output


def test_valid_transaction_is_saved(db):
    insert(db, valid_transaction(db))
    assert count(db, "transactions") == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"amount_paise": 0},
        {"amount_paise": -500},
        {"amount_paise": 10.5},
        {"amount_paise": "abc"},
        {"amount_paise": None},
        {"type": "transfer"},
        {"category_id": 9999},
        {"category_id": None},
        {"description": None},
        {"txn_date": "31-12-2026"},
        {"txn_date": "2026-02-30"},
        {"txn_date": "today"},
        {"txn_date": None},
        {"category_source": "guess"},
    ],
)
def test_invalid_transaction_is_rejected(db, changes):
    with pytest.raises(sqlite3.IntegrityError):
        insert(db, valid_transaction(db, **changes))


def test_expense_cannot_use_income_category(db):
    salary = category_id(db, "Salary", "income")
    with pytest.raises(sqlite3.IntegrityError):
        insert(db, valid_transaction(db, category_id=salary))


def test_duplicate_category_is_rejected(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO categories (name, type) VALUES ('Food', 'expense')")


def test_used_category_cannot_be_deleted(db):
    insert(db, valid_transaction(db))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM categories WHERE name = 'Food'")
