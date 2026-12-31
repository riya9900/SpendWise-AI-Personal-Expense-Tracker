"""Who may use the app, and the protective headers on every reply.

LOCAL MODE (default, no password): only this computer may use the app.
LOGIN MODE (SPENDWISE_PASSWORD_HASH set): every page and API needs a login.
PRODUCTION: login mode that also insists on HTTPS.
DEMO: invented data that anyone may look at and nobody may change.

The check runs before EVERY request, so a new API address is protected
automatically. Hiding a button in a page would protect nothing.
"""
import hashlib
import hmac
import ipaddress
import secrets
import time
from urllib.parse import urlsplit

from flask import (Blueprint, abort, current_app, jsonify, redirect,
                   render_template, request, session, url_for)
from itsdangerous import BadData, URLSafeTimedSerializer
from werkzeug.security import check_password_hash

from . import auth_store

bp = Blueprint("auth", __name__)

LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
PROXY_HEADERS = ("Forwarded", "X-Forwarded-For", "X-Forwarded-Host", "X-Real-IP")
FAILURE_WINDOW = 15 * 60
PER_CLIENT = 5       # wrong passwords per address (or per known browser)
ALL_NEW_CLIENTS = 50  # all browsers that have never logged in, together
DEVICE_DAYS = 90
MAX_SESSION = 7 * 24 * 3600  # log in again after a week, however busy
MIN_SECRET = 32

CSP = ("default-src 'self'; img-src 'self' data:; object-src 'none'; "
       "base-uri 'none'; frame-ancestors 'none'; form-action 'self'")


def host_name():
    try:
        return urlsplit(f"//{request.host}").hostname or ""
    except ValueError:
        return ""


def from_this_computer():
    try:
        address = ipaddress.ip_address(request.remote_addr or "")
    except ValueError:
        return False
    return (getattr(address, "ipv4_mapped", None) or address).is_loopback


def refuse(status, message):
    if request.path.startswith("/api/"):
        return jsonify(error=message), status
    return message, status, {"Content-Type": "text/plain; charset=utf-8"}


def fingerprint():
    """Changes with the password, so changing it logs every browser out."""
    return hashlib.sha256(current_app.config["PASSWORD_HASH"].encode()).hexdigest()


def check_request():
    if request.endpoint == "pages.healthz":
        return None  # the host's "are you alive?" check; it reveals nothing
    if current_app.config["DEMO"]:
        if request.method not in ("GET", "HEAD", "OPTIONS") \
                and request.endpoint != "suggestions.predict":
            return refuse(403, "This is a public demo with invented data, "
                               "so changes are turned off.")
        return None

    # A browser says which site a write came from. It must be this one.
    origin = request.headers.get("Origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin \
            and urlsplit(origin).netloc != request.host:
        return refuse(403, "Requests from other sites are not allowed.")

    allowed = current_app.config["ALLOWED_HOSTS"]
    if not current_app.config["PASSWORD_HASH"]:
        # The Host check stops "DNS rebinding", where a web page you visit
        # points its own name at your computer to read your records.
        if not from_this_computer() or host_name() not in LOCAL_HOSTS \
                or any(name in request.headers for name in PROXY_HEADERS):
            return refuse(403, "SpendWise AI has no password, so it only answers this "
                               "computer. See docs/SECURITY.md.")
        return None

    if allowed and host_name() not in allowed:
        return refuse(403, "This host name is not allowed.")
    if current_app.config["PRODUCTION"] and not request.is_secure:
        if request.method in ("GET", "HEAD"):
            return redirect(f"https://{host_name()}{request.full_path.rstrip('?')}", 308)
        return refuse(403, "Use HTTPS.")
    if request.endpoint in ("auth.login", "static"):
        return None
    if session_is_valid():
        return None
    if request.path.startswith("/api/"):
        return refuse(401, "Please log in.")
    return redirect(url_for("auth.login"))


def add_headers(response):
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"  # financial data
    if request.is_secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


def session_is_valid():
    if not hmac.compare_digest(str(session.get("user", "")), fingerprint()):
        return False
    return (time.time() - session.get("since", 0) < MAX_SESSION
            and session.get("epoch") == auth_store.epoch(current_app.config["AUTH_DATABASE"]))


def client_key():
    """One address, or one IPv6 household (/64), so switching addresses does not help."""
    try:
        address = ipaddress.ip_address(request.remote_addr or "")
    except ValueError:
        return "ip:unknown"
    if address.version == 6:
        address = ipaddress.ip_network(f"{address}/64", strict=False).network_address
    return f"ip:{address}"


def device_signer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="device")


def device_cookie_name():
    return ("__Host-" if current_app.config["PRODUCTION"] else "") + "spendwise-device"


def known_device():
    """The id of a browser that has logged in before, or None.

    Such browsers have their own limit, so a stranger guessing passwords cannot
    lock you out of the browser you normally use.
    """
    try:
        data = device_signer().loads(request.cookies.get(device_cookie_name(), ""),
                                     max_age=DEVICE_DAYS * 86400)
        return data["id"] if data["p"] == fingerprint()[:16] else None
    except (BadData, KeyError, TypeError):
        return None


def check_form_token():
    sent = request.form.get("token", "")
    if not hmac.compare_digest(sent.encode(), str(session.get("token", "")).encode()) \
            or not sent:
        abort(400, "The form expired. Reload the page and try again.")


def log_in(device):
    session.clear()
    session.permanent = True
    session.update(user=fingerprint(), since=int(time.time()),
                   epoch=auth_store.epoch(current_app.config["AUTH_DATABASE"]),
                   token=secrets.token_urlsafe(32))
    response = redirect(url_for("pages.home"))
    response.set_cookie(
        device_cookie_name(),
        device_signer().dumps({"id": device or secrets.token_hex(16), "p": fingerprint()[:16]}),
        max_age=DEVICE_DAYS * 86400, secure=True, httponly=True, samesite="Strict")
    return response


@bp.route("/login", methods=["GET", "POST"])
def login():
    if not current_app.config["PASSWORD_HASH"]:
        return redirect(url_for("pages.home"))
    error, status, wait = None, 200, 0
    if request.method == "POST":
        check_form_token()
        password = request.form.get("password", "")[:200]
        store, device = current_app.config["AUTH_DATABASE"], known_device()
        if device:
            own, limits = f"device:{device}", []
        else:
            own, limits = client_key(), [("new-clients", ALL_NEW_CLIENTS)]
        attempt, wait = auth_store.reserve(store, [(own, PER_CLIENT), *limits], FAILURE_WINDOW)
        if attempt is None:
            current_app.logger.warning("Login refused for %s: too many attempts", request.remote_addr)
            error, status = (f"Too many wrong passwords. Try again in "
                             f"{(wait + 59) // 60} minutes."), 429
        elif check_password_hash(current_app.config["PASSWORD_HASH"], password):
            auth_store.succeeded(store, attempt, own)
            return log_in(device)
        else:
            current_app.logger.warning("Login failed for %s: wrong password", request.remote_addr)
            error, status = "Wrong password.", 401
    session.setdefault("token", secrets.token_urlsafe(32))
    response = current_app.make_response(
        (render_template("login.html", error=error), status))
    if status == 429:
        response.headers["Retry-After"] = str(wait)
    return response


@bp.post("/logout")
def logout():
    check_form_token()
    # Also ends any copy of the cookie, on this or another browser.
    auth_store.end_all_sessions(current_app.config["AUTH_DATABASE"])
    session.clear()
    return redirect(url_for("auth.login"))


def init_app(app):
    password = app.config["PASSWORD_HASH"]
    if password and not app.config["DEMO"]:
        if not password.startswith(("scrypt:", "pbkdf2:")):
            raise RuntimeError("SPENDWISE_PASSWORD_HASH is not a password hash. "
                               "Create one with: flask --app app make-login")
        if len(app.config["SECRET_KEY"] or "") < MIN_SECRET:
            raise RuntimeError("Set SPENDWISE_SECRET_KEY to at least 32 random "
                               "characters. Create it with: flask --app app make-login")
    app.before_request(check_request)
    app.after_request(add_headers)
    app.register_blueprint(bp)
