"""The web pages and the health check."""
import sqlite3

from flask import Blueprint, jsonify, render_template

from ..db import get_db

bp = Blueprint("pages", __name__)


@bp.get("/")
def home():
    return render_template("index.html")


@bp.get("/transactions")
def transactions_page():
    return render_template("transactions.html")


@bp.get("/assistant")
def assistant_page():
    return render_template("assistant.html")


@bp.get("/healthz")
def healthz():
    """For the host's health check. Says only whether the database answers."""
    try:
        get_db().execute("SELECT 1 FROM transactions LIMIT 1")
    except sqlite3.Error:
        return "error", 503, {"Content-Type": "text/plain"}
    return "ok", 200, {"Content-Type": "text/plain"}


@bp.get("/api/health")
def health():
    """Report whether the app and its database are working."""
    try:
        connection = get_db()
        connection.execute("SELECT 1 FROM categories LIMIT 1")
        connection.execute("SELECT 1 FROM transactions LIMIT 1")
    except sqlite3.Error:
        return jsonify(status="error", database="unavailable"), 503
    return jsonify(status="ok", database="ok")
