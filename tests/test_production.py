"""Production mode, login limits, backups, the public demo and the server."""
import os
import re
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

import pytest
from werkzeug.security import generate_password_hash

from app import auth_store, backups, create_app, demo, security
from app.db import get_db, init_db

ROOT = Path(__file__).resolve().parent.parent
PASSWORD = "correct horse battery"
HASH = generate_password_hash(PASSWORD)
KEY = "Zq3!fP9m#Lx2vB7nRt5kWc8yHd1sJg4a"
HOST = "money.example"
BASE = {"Host": HOST, "X-Forwarded-Proto": "https"}


def settings(tmp_path, **changes):
    folder = tmp_path / "disk"
    folder.mkdir(exist_ok=True)
    return {"TESTING": True, "PRODUCTION": True, "PASSWORD_HASH": HASH, "SECRET_KEY": KEY,
            "ALLOWED_HOSTS": [HOST], "DATA_DIR": str(folder), "TRUSTED_PROXIES": 1, **changes}


def make(tmp_path, **changes):
    app = create_app(settings(tmp_path, **changes))
    with app.app_context():
        init_db()
    return app


@pytest.fixture
def app(tmp_path):
    return make(tmp_path)


def log_in(client, password=PASSWORD, address="203.0.113.5"):
    headers = {**BASE, "X-Forwarded-For": address}
    # A secure cookie is only sent back to an https address.
    where = {"base_url": f"https://{HOST}", "headers": headers}
    page = client.get("/login", **where).get_data(as_text=True)
    token = re.search(r'name="token" value="([^"]+)"', page)[1]
    return client.post("/login", data={"token": token, "password": password}, **where)


# --- Compulsory settings ---

@pytest.mark.parametrize("name,value", [
    ("PASSWORD_HASH", ""), ("PASSWORD_HASH", "my-plain-password"),
    ("SECRET_KEY", None), ("SECRET_KEY", "short"), ("SECRET_KEY", "a" * 64),
    ("ALLOWED_HOSTS", []), ("ALLOWED_HOSTS", ["*"]), ("ALLOWED_HOSTS", ["https://x.com"]),
    ("TRUSTED_PROXIES", 0), ("TRUSTED_PROXIES", -1),
    ("DATA_DIR", ""), ("DATA_DIR", "relative/folder"), ("DATA_DIR", "/no/such/disk"),
    ("DATA_DIR", str(ROOT / "app"))])
def test_unsafe_production_settings_stop_the_app(tmp_path, name, value):
    with pytest.raises(RuntimeError) as error:
        create_app(settings(tmp_path, **{name: value}))
    assert "my-plain-password" not in str(error.value)


def test_environment_variables_switch_production_on(tmp_path, monkeypatch):
    monkeypatch.setattr("app.env_file.load_settings", lambda: {"SPENDWISE_ENV": "production"})
    with pytest.raises(RuntimeError, match="PASSWORD_HASH"):
        create_app({"DATABASE": str(tmp_path / "x.db")})
    monkeypatch.setattr("app.env_file.load_settings", lambda: {"SPENDWISE_ENV": "prodution"})
    with pytest.raises(RuntimeError, match="SPENDWISE_ENV"):
        create_app({"DATABASE": str(tmp_path / "x.db")})


def test_database_is_on_the_persistent_disk(app, tmp_path):
    assert app.config["DATABASE"] == str(tmp_path / "disk" / "spendwise.db")
    assert app.debug is False


# --- HTTPS and cookies ---

def test_plain_http_is_redirected_or_refused(app):
    client = app.test_client()
    reply = client.get("/transactions?q=a", headers={"Host": HOST})
    assert reply.status_code == 308
    assert reply.headers["Location"] == f"https://{HOST}/transactions?q=a"
    assert client.post("/api/transactions", json={}, headers={"Host": HOST}).status_code == 403
    assert client.get("/healthz", headers={"Host": "10.0.0.7"}).data == b"ok"


def test_https_still_needs_a_login_and_the_right_host(app):
    client = app.test_client()
    assert client.get("/api/transactions", headers=BASE).status_code == 401
    assert client.get("/", headers=BASE).headers["Location"] == "/login"
    assert client.get("/", headers={**BASE, "Host": "evil.example"}).status_code == 403
    page = client.get("/login", headers=BASE)
    assert page.headers["Strict-Transport-Security"] == "max-age=31536000"


def test_production_cookies(app):
    reply = log_in(app.test_client())
    cookies = reply.headers.getlist("Set-Cookie")
    names = sorted(cookie.split("=")[0] for cookie in cookies)
    assert names == ["__Host-spendwise", "__Host-spendwise-device"]
    for cookie in cookies:
        assert all(flag in cookie for flag in ("Secure", "HttpOnly", "SameSite=Strict", "Path=/"))
        assert "Domain=" not in cookie


def session_cookie(client):
    return client.get_cookie("__Host-spendwise", domain=HOST).value


def with_cookie(app, value):
    thief = app.test_client()
    thief.set_cookie("__Host-spendwise", value, domain=HOST)
    return thief.get("/api/transactions", base_url=f"https://{HOST}", headers=BASE).status_code


def test_logout_ends_copies_of_the_cookie(app):
    client = app.test_client()
    log_in(client)
    stolen = session_cookie(client)
    assert with_cookie(app, stolen) == 200
    page = client.get("/", base_url=f"https://{HOST}", headers=BASE).get_data(as_text=True)
    token = re.search(r'name="token" value="([^"]+)"', page)[1]
    client.post("/logout", base_url=f"https://{HOST}", headers=BASE, data={"token": token})
    assert with_cookie(app, stolen) == 401


def test_a_session_ends_after_a_week(app, monkeypatch):
    client = app.test_client()
    log_in(client)
    cookie = session_cookie(client)
    later = time.time() + security.MAX_SESSION + 1
    monkeypatch.setattr(security.time, "time", lambda: later)
    assert with_cookie(app, cookie) == 401


def test_two_proxies_with_one_https_header_still_work(tmp_path):
    client = make(tmp_path, TRUSTED_PROXIES=2).test_client()
    headers = {**BASE, "X-Forwarded-For": "203.0.113.5, 10.0.0.2"}
    assert client.get("/login", headers=headers).status_code == 200


# --- Login limits ---

def guesses(client, address, count):
    return [log_in(client, "guess", address).status_code for _ in range(count)]


def test_one_address_is_limited_but_others_are_not(app):
    attacker = app.test_client()
    assert guesses(attacker, "198.51.100.1", 6) == [401] * 5 + [429]
    assert log_in(app.test_client(), address="198.51.100.2").status_code == 302


def test_faking_the_forwarded_address_does_not_help(app):
    attacker = app.test_client()
    # The proxy appends the true address, so only the last one is believed.
    codes = [log_in(attacker, "guess", f"10.0.0.{n}, 198.51.100.1").status_code for n in range(6)]
    assert codes[-1] == 429


def test_ipv6_addresses_in_one_block_share_a_limit(app):
    attacker = app.test_client()
    codes = [log_in(attacker, "guess", f"2001:db8:1:1::{n}").status_code for n in range(1, 7)]
    assert codes[-1] == 429


def test_the_lock_ends_by_itself_even_if_guessing_continues(app, monkeypatch):
    attacker = app.test_client()
    start = time.time()
    monkeypatch.setattr(auth_store.time, "time", lambda: start)
    guesses(attacker, "198.51.100.1", 8)
    reply = log_in(attacker, "guess", "198.51.100.1")
    assert reply.status_code == 429 and int(reply.headers["Retry-After"]) <= 15 * 60 + 1
    monkeypatch.setattr(auth_store.time, "time", lambda: start + 15 * 60 + 1)
    assert log_in(attacker, address="198.51.100.1").status_code == 302


def test_many_addresses_cannot_lock_out_your_usual_browser(app, monkeypatch):
    monkeypatch.setattr(security, "ALL_NEW_CLIENTS", 8)
    owner = app.test_client()
    log_in(owner)  # this browser is now known
    attacker = app.test_client()
    codes = [log_in(attacker, "guess", f"198.51.{n}.9").status_code for n in range(10)]
    assert codes == [401] * 8 + [429] * 2
    assert log_in(app.test_client(), address="192.0.2.1").status_code == 429  # new browsers wait
    assert log_in(owner).status_code == 302  # yours does not


def test_a_forged_device_cookie_is_ignored(app, monkeypatch):
    monkeypatch.setattr(security, "ALL_NEW_CLIENTS", 1)
    guesses(app.test_client(), "198.51.100.1", 1)
    forger = app.test_client()
    forger.set_cookie("__Host-spendwise-device", "made-up", domain=HOST)
    assert log_in(forger, "guess", "198.51.100.2").status_code == 429


def test_limits_survive_a_restart_and_can_be_cleared(tmp_path):
    first = make(tmp_path)
    guesses(first.test_client(), "198.51.100.1", 5)
    second = make(tmp_path)
    assert guesses(second.test_client(), "198.51.100.1", 1) == [429]
    assert second.test_cli_runner().invoke(args=["clear-login-limits"]).exit_code == 0
    assert guesses(second.test_client(), "198.51.100.1", 1) == [401]


def test_parallel_guesses_cannot_slip_past(tmp_path):
    path, allowed = str(tmp_path / "auth.db"), []

    def guess():
        allowed.append(auth_store.reserve(path, [("ip:x", 5)], 900)[0] is not None)

    threads = [threading.Thread(target=guess) for _ in range(25)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(allowed) == 25 and sum(allowed) == 5


# --- Backups ---

def add(database, paise):
    with sqlite3.connect(database) as connection:
        connection.execute("INSERT INTO transactions (type, amount_paise, category_id, txn_date)"
                           " VALUES ('expense', ?, 1, '2026-12-01')", (paise,))


def amounts(database):
    with sqlite3.connect(database) as connection:
        return [row[0] for row in connection.execute("SELECT amount_paise FROM transactions")]


def test_restore_puts_records_back_and_keeps_the_current_ones(app):
    database = app.config["DATABASE"]
    add(database, 100)
    old = backups.make_backup(database, "manual")
    add(database, 200)
    result = app.test_cli_runner().invoke(args=["restore-db", str(old), "--yes"])
    assert result.exit_code == 0, result.output
    assert amounts(database) == [100]
    (saved,) = Path(database).parent.glob("backups/*before-restore*.db")
    assert amounts(saved) == [100, 200]


def test_a_damaged_file_is_not_restored(app, tmp_path):
    database = app.config["DATABASE"]
    add(database, 100)
    junk = tmp_path / "junk.db"
    junk.write_text("not a database")
    result = app.test_cli_runner().invoke(args=["restore-db", str(junk), "--yes"])
    assert result.exit_code != 0 and "not a healthy" in result.output
    assert amounts(database) == [100]


def test_automatic_backups_are_pruned_but_manual_ones_stay(app):
    database = Path(app.config["DATABASE"])
    manual = backups.make_backup(database, "manual")
    for day in range(1, 5):
        (manual.parent / f"spendwise-auto-2026010{day}-000000.db").write_bytes(b"old")
        os.utime(manual.parent / f"spendwise-auto-2026010{day}-000000.db", (0, 0))
    newest = backups.backup_if_due(database, every_hours=24, keep=3)
    kept = backups.automatic_backups(database)
    assert len(kept) == 3 and kept[-1] == newest and manual.exists()
    assert backups.backup_if_due(database, every_hours=24, keep=3) is None  # not due yet


# --- Public demo ---

@pytest.fixture
def show():
    return demo.create_demo_app(proxies=0)


def test_demo_is_open_to_read(show):
    client = show.test_client()
    for url in ("/", "/transactions", "/assistant", "/api/forecast", "/api/insights",
                "/api/anomalies", "/api/export/csv"):
        assert client.get(url).status_code == 200, url
    items = client.get("/api/transactions").get_json()["transactions"]
    assert items and all(item["description"].endswith("(demo)") for item in items)
    assert "Public demo with invented data" in client.get("/").get_data(as_text=True)


def test_demo_cannot_be_changed(show):
    client = show.test_client()
    for method, url in (("post", "/api/transactions"), ("put", "/api/transactions/1"),
                        ("delete", "/api/transactions/1"), ("post", "/api/assistant/chat"),
                        ("post", "/login"), ("post", "/logout")):
        assert getattr(client, method)(url, json={}).status_code == 403, url
    with show.app_context(), pytest.raises(sqlite3.OperationalError):
        get_db().execute("DELETE FROM transactions")


def test_demo_never_reads_your_settings_or_database(monkeypatch, tmp_path):
    def forbidden():
        raise AssertionError("the demo read the settings files")
    monkeypatch.setattr("app.env_file.load_settings", forbidden)
    monkeypatch.setenv("SPENDWISE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SPENDWISE_ENV", "production")
    monkeypatch.setenv("AI_API_KEY", "not-to-be-used")
    show = demo.create_demo_app(proxies=0)
    assert show.config["AI_SETTINGS"] == {}
    assert "spendwise-demo-" in show.config["DATABASE"]
    assert list(tmp_path.iterdir()) == []
    reply = show.test_client().get("/api/assistant/status").get_json()
    assert reply["ready"] is False and "public demo" in reply["message"]


def test_demo_records_are_repeatable_and_not_in_the_future():
    day = date(2027, 3, 9)
    rows = demo.records(day)
    assert rows == demo.records(day)
    assert max(row[4] for row in rows) <= "2027-03-09" and min(row[4] for row in rows) >= "2026-02"


# --- Pinned versions and the real server ---

def test_every_dependency_is_pinned():
    for name in ("requirements.txt", "requirements-dev.txt"):
        text = (ROOT / name).read_text()
        packages = [line for line in text.splitlines() if re.match(r"[A-Za-z0-9]", line)]
        assert packages and all("==" in line for line in packages), name
        assert "--hash=sha256:" in text
    assert "waitress==" in (ROOT / "requirements.txt").read_text()


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *arguments):
        return None


def fetch(port, path, headers=None):
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers or {})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
    try:
        with opener.open(request, timeout=5) as reply:
            return reply.status, reply.headers, reply.read()
    except urllib.error.HTTPError as error:
        with error:
            return error.code, error.headers, error.read()


def start(tmp_path, arguments, env):
    port = free_port()
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("SPENDWISE_", "AI_"))}
    home = tmp_path / "home"  # so your real settings file is never read
    home.mkdir(exist_ok=True)
    clean.update({"HOME": str(home), "USERPROFILE": str(home), "PORT": str(port), **env})
    log = open(tmp_path / "server.log", "w")
    server = subprocess.Popen([sys.executable, "serve.py", *arguments], cwd=ROOT, env=clean,
                              stdout=log, stderr=log)
    for _ in range(100):
        try:
            fetch(port, "/healthz")
            return server, port
        except OSError:
            if server.poll() is not None:
                break
            time.sleep(0.2)
    server.kill()
    raise AssertionError((tmp_path / "server.log").read_text())


def stop(server):
    server.terminate()
    server.wait(timeout=10)


def test_real_server_in_production(tmp_path):
    disk = tmp_path / "disk"
    disk.mkdir()
    server, port = start(tmp_path, [], {
        "SPENDWISE_PASSWORD_HASH": HASH, "SPENDWISE_SECRET_KEY": KEY,
        "SPENDWISE_ALLOWED_HOSTS": HOST, "SPENDWISE_DATA_DIR": str(disk)})
    try:
        assert fetch(port, "/", {"Host": HOST})[0] == 308
        assert fetch(port, "/api/transactions", BASE)[0] == 401
        status, headers, _ = fetch(port, "/login", BASE)
        assert status == 200 and "Server" not in headers
        assert "Secure" in headers["Set-Cookie"]
    finally:
        stop(server)
    assert (disk / "spendwise.db").is_file()


def test_real_server_refuses_to_start_without_a_login(tmp_path):
    with pytest.raises(AssertionError, match="production settings are not safe"):
        start(tmp_path, [], {})


def test_real_server_demo(tmp_path):
    server, port = start(tmp_path, ["--demo"], {})
    try:
        status, _, body = fetch(port, "/api/transactions")
        assert status == 200 and b"(demo)" in body
    finally:
        stop(server)
