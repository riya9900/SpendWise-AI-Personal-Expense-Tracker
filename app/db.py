"""Everything about connecting to and setting up the SQLite database."""
import sqlite3

import click
from flask import current_app, g
from flask.cli import with_appcontext

# (name, type) pairs added when the database is set up.
DEFAULT_CATEGORIES = [
    ("Food", "expense"),
    ("Groceries", "expense"),
    ("Transport", "expense"),
    ("Shopping", "expense"),
    ("Bills and Utilities", "expense"),
    ("Rent", "expense"),
    ("Health", "expense"),
    ("Education", "expense"),
    ("Entertainment", "expense"),
    ("Other", "expense"),
    ("Salary", "income"),
    ("Allowance", "income"),
    ("Freelance", "income"),
    ("Other", "income"),
]


def get_db():
    """Return the database connection for the current request."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row  # lets us write row["name"]
        g.db.execute("PRAGMA foreign_keys = ON")  # off by default in SQLite
        if current_app.config.get("READ_ONLY"):  # the public demo
            g.db.execute("PRAGMA query_only = ON")
    return g.db


def close_db(error=None):
    """Close the connection when the request is finished."""
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_db():
    """Create missing tables and categories. Safe to run many times."""
    connection = get_db()
    with current_app.open_resource("schema.sql") as file:
        connection.executescript(file.read().decode("utf-8"))

    # "?" placeholders keep values separate from the SQL text.
    connection.executemany(
        "INSERT OR IGNORE INTO categories (name, type) VALUES (?, ?)",
        DEFAULT_CATEGORIES,
    )
    connection.commit()


@click.command("init-db")
@with_appcontext
def init_db_command():
    """Terminal command: flask --app app init-db"""
    init_db()
    click.echo("Database is ready.")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
