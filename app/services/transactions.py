"""All the SQL for transactions and categories.

Every value from the user goes in through a "?" or ":name" placeholder,
never by joining strings, so it cannot change the SQL command.
"""
from ..db import get_db

# JOIN fetches the category's name together with each transaction.
SELECT = """
    SELECT t.id, t.type, t.amount_paise, t.category_id, c.name AS category,
           t.description, t.txn_date AS date, t.payment_method,
           t.category_source, t.created_at, t.updated_at
    FROM transactions AS t
    JOIN categories AS c ON c.id = t.category_id
"""

# Each filter is a fixed piece of SQL; only the value comes from the user.
FILTERS = {
    "type": "t.type = :type",
    "category_id": "t.category_id = :category_id",
    "start_date": "t.txn_date >= :start_date",
    "end_date": "t.txn_date <= :end_date",
    "min_amount": "t.amount_paise >= :min_amount",
    "max_amount": "t.amount_paise <= :max_amount",
    "q": r"(t.description LIKE :q ESCAPE '\' OR c.name LIKE :q ESCAPE '\')",
}


def _to_dict(row):
    """Turn a database row into the shape we send as JSON."""
    transaction = dict(row)
    rupees, paise = divmod(transaction["amount_paise"], 100)
    transaction["amount"] = f"{rupees}.{paise:02d}"  # text stays exact
    return transaction


def list_categories():
    rows = get_db().execute(
        "SELECT id, name, type FROM categories ORDER BY type, id"
    )
    return [dict(row) for row in rows]


def category_types():
    return {c["id"]: c["type"] for c in list_categories()}


def list_transactions(filters):
    conditions = []
    values = {}
    for name, value in filters.items():
        if name == "q":
            if not value:
                continue
            # Treat % and _ as ordinary characters, not wildcards.
            for special in ("\\", "%", "_"):
                value = value.replace(special, "\\" + special)
            value = f"%{value}%"
        conditions.append(FILTERS[name])
        values[name] = value

    sql = SELECT
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY t.txn_date DESC, t.id DESC"
    return [_to_dict(row) for row in get_db().execute(sql, values)]


def get_transaction(transaction_id):
    """Return one transaction, or None if there is no such id."""
    row = get_db().execute(SELECT + " WHERE t.id = ?", (transaction_id,)).fetchone()
    return _to_dict(row) if row else None


def create_transaction(data):
    connection = get_db()
    with connection:  # saves (commits) on success, undoes on error
        cursor = connection.execute(
            """INSERT INTO transactions
                   (type, amount_paise, category_id, description,
                    txn_date, payment_method)
               VALUES (:type, :amount_paise, :category_id, :description,
                       :txn_date, :payment_method)""",
            data,
        )
    return get_transaction(cursor.lastrowid)


def update_transaction(transaction_id, data):
    connection = get_db()
    with connection:
        connection.execute(
            """UPDATE transactions
               SET type = :type, amount_paise = :amount_paise,
                   category_id = :category_id, description = :description,
                   txn_date = :txn_date, payment_method = :payment_method,
                   category_source = 'user', updated_at = CURRENT_TIMESTAMP
               WHERE id = :id""",
            {**data, "id": transaction_id},
        )
    return get_transaction(transaction_id)


def delete_transaction(transaction_id):
    """Return True if something was deleted."""
    connection = get_db()
    with connection:
        cursor = connection.execute(
            "DELETE FROM transactions WHERE id = ?", (transaction_id,)
        )
    return cursor.rowcount == 1
