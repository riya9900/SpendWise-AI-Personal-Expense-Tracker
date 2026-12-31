"""Phase 10: access control, headers, safe errors, backups and secrets."""
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest
from werkzeug.security import generate_password_hash

from app import create_app
from app.db import init_db

ROOT = Path(__file__).resolve().parent.parent
PASSWORD = "correct horse battery"
HASH = generate_password_hash(PASSWORD)
HTTPS = "https://localhost"

READS = ["/api/transactions", "/api/transactions/1", "/api/categories", "/api/export/csv",
         "/api/analytics/summary", "/api/analytics/categories", "/api/analytics/monthly",
         "/api/anomalies", "/api/forecast", "/api/insights", "/api/assistant/status",
         "/api/health"]


def make(tmp_path, **config):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "s.db"), **config})
    with app.app_context():
        init_db()
    return app


@pytest.fixture
def locked(tmp_path):
    return make(tmp_path, PASSWORD_HASH=HASH, SECRET_KEY="k" * 40)


def log_in(client, password=PASSWORD):
    page = client.get("/login", base_url=HTTPS).get_data(as_text=True)
    token = re.search(r'name="token" value="([^"]+)"', page)[1]
    return client.post("/login", base_url=HTTPS,
                       data={"token": token, "password": password})


# --- No password: this computer only ---

@pytest.mark.parametrize("request_options", [
    {"headers": {"Host": "evil.example"}},                      # DNS rebinding
    {"headers": {"Host": "127.0.0.1.evil.example"}},
    {"environ_base": {"REMOTE_ADDR": "192.168.1.20"}},          # another device
    {"headers": {"X-Forwarded-For": "203.0.113.9"}},            # through a proxy
])
def test_local_mode_refuses_everyone_else(client, request_options):
    for url in READS + ["/"]:
        assert client.get(url, **request_options).status_code == 403, url


@pytest.mark.parametrize("host", ["127.0.0.1:5000", "localhost:5001", "[::1]:5000"])
def test_local_mode_allows_this_computer(client, host):
    assert client.get("/api/categories", headers={"Host": host}).status_code == 200


def test_writes_from_another_site_are_refused(client):
    response = client.delete("/api/transactions/1", headers={"Origin": "https://evil.example"})
    assert response.status_code == 403


# --- Password set ---

def test_anonymous_visitors_get_nothing(locked):
    client = locked.test_client()
    for url in READS:
        response = client.get(url, base_url=HTTPS)
        assert response.status_code == 401, url
        assert set(response.get_json()) == {"error"}
    for url in ("/", "/transactions", "/assistant"):
        assert client.get(url, base_url=HTTPS).headers["Location"] == "/login"
    for method, url in (("post", "/api/transactions"), ("put", "/api/transactions/1"),
                        ("delete", "/api/transactions/1"), ("post", "/api/assistant/chat"),
                        ("post", "/api/ml/predict-category")):
        assert getattr(client, method)(url, json={}, base_url=HTTPS).status_code == 401


def test_every_route_is_protected(locked):
    """A route added later is covered too."""
    client = locked.test_client()
    open_to_all = {"auth.login", "static", "pages.healthz"}  # healthz says only "ok"
    for rule in locked.url_map.iter_rules():
        if rule.endpoint not in open_to_all:
            url = rule.rule.replace("<int:transaction_id>", "1")
            method = sorted(rule.methods - {"HEAD", "OPTIONS"})[0].lower()
            status = getattr(client, method)(url, base_url=HTTPS).status_code
            assert status in (302, 400, 401), (url, status)


def test_login_then_logout(locked):
    client = locked.test_client()
    response = log_in(client)
    cookie = response.headers["Set-Cookie"]
    assert response.status_code == 302 and all(
        flag in cookie for flag in ("HttpOnly", "Secure", "SameSite=Strict"))
    page = client.get("/", base_url=HTTPS).get_data(as_text=True)
    assert client.get("/api/transactions", base_url=HTTPS).status_code == 200
    token = re.search(r'name="token" value="([^"]+)"', page)[1]
    assert client.post("/logout", base_url=HTTPS).status_code == 400  # no token
    client.post("/logout", base_url=HTTPS, data={"token": token})
    assert client.get("/api/transactions", base_url=HTTPS).status_code == 401


def test_new_password_ends_old_sessions(locked):
    client = locked.test_client()
    log_in(client)
    locked.config["PASSWORD_HASH"] = generate_password_hash("a different password")
    assert client.get("/api/transactions", base_url=HTTPS).status_code == 401


def test_wrong_passwords_are_limited(locked):
    client = locked.test_client()
    assert [log_in(client, "guess").status_code for _ in range(6)] == [401] * 5 + [429]
    assert log_in(client).status_code == 429  # even the right one must wait


def test_login_needs_the_form_token(locked):
    response = locked.test_client().post("/login", data={"password": PASSWORD}, base_url=HTTPS)
    assert response.status_code == 400


def test_allowed_hosts(tmp_path):
    app = make(tmp_path, PASSWORD_HASH=HASH, SECRET_KEY="k" * 40,
               ALLOWED_HOSTS=["money.example"])
    client = app.test_client()
    assert client.get("/login", base_url="https://money.example").status_code == 200
    assert client.get("/login", base_url="https://other.example").status_code == 403


@pytest.mark.parametrize("config", [
    {"PASSWORD_HASH": HASH}, {"PASSWORD_HASH": HASH, "SECRET_KEY": "short"},
    {"PASSWORD_HASH": "plain-password", "SECRET_KEY": "k" * 40}])
def test_unsafe_login_settings_stop_the_app(tmp_path, config):
    with pytest.raises(RuntimeError):
        make(tmp_path, **config)


# --- Headers, errors, commands, Git ---

def test_security_headers(client):
    for url in ("/", "/api/transactions", "/no-such-page"):
        headers = client.get(url).headers
        assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["X-Frame-Options"] == "DENY"
        assert headers["Cache-Control"] == "no-store"


def test_server_errors_show_nothing_internal(app, client):
    app.config.update(TESTING=False, DATABASE=app.config["DATABASE"] + ".empty")
    response = client.get("/api/transactions")
    assert response.status_code == 500
    assert response.get_json() == {"error": "Something went wrong on the server."}


def test_backup(app, client, tmp_path):
    client.post("/api/transactions", json={"type": "expense", "amount": 5,
                                           "category_id": 1, "date": "2026-12-01"})
    result = app.test_cli_runner().invoke(args=["backup-db"])
    assert result.exit_code == 0, result.output
    (copy,) = (tmp_path / "backups").glob("*.db")
    with sqlite3.connect(copy) as connection:
        assert connection.execute("SELECT amount_paise FROM transactions").fetchall() == [(500,)]


def test_make_login(app):
    runner = app.test_cli_runner()
    short = runner.invoke(args=["make-login"], input="short\nshort\n")
    assert short.exit_code != 0
    result = runner.invoke(args=["make-login"], input=f"{PASSWORD}\n{PASSWORD}\n")
    assert "SPENDWISE_PASSWORD_HASH=scrypt:" in result.output
    assert PASSWORD not in result.output


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is not installed")
def test_private_files_cannot_be_committed(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    shutil.copy(ROOT / ".gitignore", tmp_path)

    def ignored(name):
        return subprocess.run(["git", "check-ignore", "-q", name], cwd=tmp_path).returncode == 0

    for name in (".env", ".spendwise.env", ".env.local", "instance/spendwise.db",
                 "instance/backups/a.db", "copy.sqlite3", "app.log", "venv/x",
                 "spendwise-transactions-2026-12-31.csv", "ml/models/category_model.joblib"):
        assert ignored(name), name
    for name in (".env.example", "ml/data/expense_descriptions.csv", "app/schema.sql"):
        assert not ignored(name), name


def test_no_real_key_in_the_project():
    pattern = re.compile(r"(gsk_|sk-|AIza)[A-Za-z0-9_-]{20,}")
    for folder in ("app", "ml", "tests", "docs"):
        for path in (ROOT / folder).rglob("*"):
            if path.suffix in (".py", ".js", ".html", ".md", ".css"):
                assert not pattern.search(path.read_text(encoding="utf-8", errors="ignore")), path
