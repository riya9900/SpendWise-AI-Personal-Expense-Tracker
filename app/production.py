"""Settings that must be right before the app may hold records online."""
import os
from pathlib import Path

from werkzeug.middleware.proxy_fix import ProxyFix

PROJECT = Path(__file__).resolve().parent.parent


def data_dir_problem(value):
    if not value:
        return "SPENDWISE_DATA_DIR is not set (a folder on your persistent disk)."
    folder = Path(value)
    if not folder.is_absolute():
        return "SPENDWISE_DATA_DIR must be a full path."
    # It must exist: if the disk is not mounted, creating it would silently
    # store your records somewhere that is wiped at the next deploy.
    if not folder.is_dir():
        return "SPENDWISE_DATA_DIR does not exist. Is the persistent disk mounted?"
    if folder.resolve() == PROJECT or PROJECT in folder.resolve().parents:
        return "SPENDWISE_DATA_DIR must be outside the project folder."
    return None


def problems(config):
    """Return what is unsafe. The messages never contain the values."""
    found = []
    if not str(config["PASSWORD_HASH"]).startswith(("scrypt:", "pbkdf2:")):
        found.append("SPENDWISE_PASSWORD_HASH is missing or is not a password hash.")
    key = config["SECRET_KEY"] or ""
    if len(key) < 32 or len(set(key)) < 10:
        found.append("SPENDWISE_SECRET_KEY must be at least 32 random characters.")
    hosts = config["ALLOWED_HOSTS"]
    if not hosts or any(mark in host for host in hosts for mark in "*/:"):
        found.append("SPENDWISE_ALLOWED_HOSTS must list your exact host names, "
                     "such as money.example.com (no https:// and no *).")
    if config["TRUSTED_PROXIES"] not in (1, 2, 3):
        found.append("SPENDWISE_TRUSTED_PROXIES must be 1, 2 or 3 (HTTPS comes from a proxy).")
    if issue := data_dir_problem(config["DATA_DIR"]):
        found.append(issue)
    return found


def trust_proxies(app):
    """Believe the last N proxies about the visitor's address, and the last one about HTTPS."""
    hops = app.config["TRUSTED_PROXIES"]
    if hops:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=1, x_host=0)


def apply(app):
    found = problems(app.config)
    if found:
        raise RuntimeError("Not starting, production settings are not safe:\n - "
                           + "\n - ".join(found))
    app.config.update(DEBUG=False, SESSION_COOKIE_SECURE=True,
                      # "__Host-" makes browsers insist on HTTPS and this host only.
                      SESSION_COOKIE_NAME="__Host-spendwise")
    trust_proxies(app)
    folder = Path(app.config["DATA_DIR"])
    for path, mode in ((folder, 0o700), (folder / "spendwise.db", 0o600)):
        try:
            os.chmod(path, mode)
        except OSError:
            pass  # not there yet, or the disk does not allow it
