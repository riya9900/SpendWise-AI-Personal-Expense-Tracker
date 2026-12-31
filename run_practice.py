"""Try unusual-spending detection on INVENTED data.   Run:  python run_practice.py

Forecasting:   python run_practice.py forecast
Insights:      python run_practice.py insights
AI assistant:  python run_practice.py assistant   (same data as insights)

Uses its own files in instance/. Your real database is never opened.
"""
import sys
from datetime import date, timedelta

from app import create_app
from app.db import get_db, init_db

FORECAST = "forecast" in sys.argv[1:]
INSIGHTS = "insights" in sys.argv[1:] or "assistant" in sys.argv[1:]
DATABASE = ("instance/practice_forecast.db" if FORECAST else
            "instance/practice_insights.db" if INSIGHTS else "instance/practice.db")
app = create_app({"DATABASE": DATABASE})


def add_monthly_history():
    """14 finished months: rent, food and travel that slowly get dearer."""
    ids = {row["name"]: row["id"] for row in get_db().execute(
        "SELECT id, name FROM categories WHERE type = 'expense'")}
    today = date.today()
    this_month = today.year * 12 + today.month - 1
    rows = []
    for step, month in enumerate(range(this_month - 14, this_month)):
        for category, rupees in (("Rent", 5000), ("Food", 3000 + 120 * step + (step * 7) % 5 * 90),
                                 ("Transport", 800 + (step * 3) % 4 * 110)):
            rows.append((rupees * 100, ids[category], f"Practice: {category.lower()}",
                         date(month // 12, month % 12 + 1, 3).isoformat()))
    with get_db():
        get_db().executemany(
            "INSERT INTO transactions (type, amount_paise, category_id, description, txn_date)"
            " VALUES ('expense', ?, ?, ?, ?)", rows)


def add_two_months():
    """The last two finished months, with income, plus one expense this month."""
    ids = {(row["name"], row["type"]): row["id"] for row in get_db().execute(
        "SELECT id, name, type FROM categories")}
    last = date.today().replace(day=1) - timedelta(days=1)
    before = last.replace(day=1) - timedelta(days=1)
    rows = []

    def add(month, day, name, rupees, type_="expense"):
        rows.append((type_, rupees * 100, ids[name, type_], f"Practice: {name.lower()}",
                     month.replace(day=day).isoformat()))

    # month, food per meal, transport per ride, shopping purchases
    for month, food, ride, shopping in ((before, 400, 400, [1000]),
                                        (last, 650, 200, [700, 700, 700])):
        add(month, 1, "Salary", 20000, "income")
        add(month, 2, "Rent", 5000)
        for day in (3, 7, 11, 15, 19, 23):
            add(month, day, "Food", food)
        for day in (4, 10, 18, 24):
            add(month, day, "Transport", ride)
        for number, rupees in enumerate(shopping):
            add(month, 12 + number, "Shopping", rupees)
    add(date.today(), 1, "Food", 300)
    with get_db():
        get_db().executemany(
            "INSERT INTO transactions (type, amount_paise, category_id, description, txn_date)"
            " VALUES (?, ?, ?, ?, ?)", rows)


def add_sample_expenses():
    ids = {row["name"]: row["id"] for row in get_db().execute(
        "SELECT id, name FROM categories WHERE type = 'expense'")}
    today = date.today()
    rows = []
    for back in range(40):  # ordinary meals, Rs 110 to Rs 190
        rows.append((11000 + (back * 37) % 80 * 100, ids["Food"],
                     "Practice: lunch", today - timedelta(days=back)))
    rows.append((145000, ids["Food"], "Practice: dinner party", today))
    with get_db():
        get_db().executemany(
            "INSERT INTO transactions (type, amount_paise, category_id, description, txn_date)"
            " VALUES ('expense', ?, ?, ?, ?)",
            [(paise, category, text, day.isoformat()) for paise, category, text, day in rows])


with app.app_context():
    init_db()
    if get_db().execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 0:
        if FORECAST:
            add_monthly_history()
        elif INSIGHTS:
            add_two_months()
        else:
            add_sample_expenses()

if __name__ == "__main__":
    print(f"PRACTICE MODE: invented data in {DATABASE}")
    app.run(host="127.0.0.1", port=5001)
