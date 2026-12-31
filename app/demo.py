"""The public demo: a fresh database of INVENTED records, read-only.

It never reads your settings files, your database or your API key. The database
is built in a new temporary folder every time the demo starts.
"""
import os
import random
import tempfile
from datetime import date

from . import create_app, production
from .db import get_db, init_db

# (category, description, day of month, lowest rupees, highest rupees)
MONTHLY = [
    ("Rent", "Flat rent", 2, 9000, 9000),
    ("Bills and Utilities", "Electricity bill", 5, 650, 1100),
    ("Bills and Utilities", "Mobile and internet", 6, 799, 799),
    ("Education", "Online course", 8, 400, 900),
    ("Entertainment", "Streaming plan", 9, 199, 199),
    *[("Groceries", "Weekly groceries", day, 550, 1100) for day in (3, 10, 17, 24)],
    *[("Food", "Lunch with friends", day, 140, 380) for day in (4, 7, 12, 15, 19, 22, 26, 28)],
    *[("Transport", "Metro card top-up", day, 100, 300) for day in (1, 11, 21)],
    ("Shopping", "Clothes and supplies", 14, 500, 1800),
]


def records(today, months=14, seed=2026):
    """The same invented history every time, ending today."""
    chance = random.Random(seed)
    rows = []
    this_month = today.year * 12 + today.month - 1
    for month in range(this_month - months + 1, this_month + 1):
        year, number = divmod(month, 12)
        planned = [("income", "Salary", "Internship stipend", 1, 25000, 25000)]
        planned += [("expense", *entry) for entry in MONTHLY]
        if month % 3 == 0:
            planned.append(("expense", "Health", "Pharmacy", 16, 250, 700))
        if month == this_month - 1:
            planned.append(("expense", "Shopping", "New headphones", 18, 6500, 6500))
        for kind, category, text, day, low, high in planned:
            when = date(year, number + 1, day)
            if when <= today:
                rows.append((kind, chance.randint(low, high) * 100, category,
                             f"{text} (demo)", when.isoformat()))
    return rows


def create_demo_app(proxies=None):
    if proxies is None:
        proxies = int(os.environ.get("SPENDWISE_TRUSTED_PROXIES", "0"))
    folder = tempfile.mkdtemp(prefix="spendwise-demo-")
    app = create_app({
        "DEMO": True, "PRODUCTION": False, "DATABASE": os.path.join(folder, "demo.db"),
        "DATA_DIR": "", "AI_SETTINGS": {}, "PASSWORD_HASH": "", "ALLOWED_HOSTS": [],
        "TRUSTED_PROXIES": proxies,
    })
    with app.app_context():
        init_db()
        connection = get_db()
        ids = {(row["name"], row["type"]): row["id"] for row in connection.execute(
            "SELECT id, name, type FROM categories")}
        with connection:
            connection.executemany(
                "INSERT INTO transactions (type, amount_paise, category_id, description,"
                " txn_date) VALUES (?, ?, ?, ?, ?)",
                [(kind, paise, ids[category, kind], text, when)
                 for kind, paise, category, text, when in records(date.today())])
    app.config["READ_ONLY"] = True  # from now on SQLite itself refuses writes
    production.trust_proxies(app)
    return app
