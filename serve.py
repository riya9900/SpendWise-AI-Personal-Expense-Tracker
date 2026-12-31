"""Run SpendWise AI with a production server (Waitress).

    python serve.py          your private app (login and HTTPS are compulsory)
    python serve.py --demo   public demo with invented data, read-only

HTTPS is provided by the host or a reverse proxy in front of this program.
Settings are listed in docs/DEPLOYMENT.md.
"""
import logging
import os
import sys
import threading
import time

from waitress import serve

from app import backups, create_app
from app.db import init_db
from app.demo import create_demo_app

log = logging.getLogger("spendwise")


def number(name, default):
    value = os.environ.get(name, "").strip() or str(default)
    if not value.isdigit():
        sys.exit(f"{name} must be a whole number.")
    return int(value)


def keep_backups(database, every_hours, keep):
    while True:
        try:
            if target := backups.backup_if_due(database, every_hours, keep):
                log.info("Automatic backup saved: %s", target.name)
        except Exception:  # a failed backup must not stop the website
            log.exception("Automatic backup failed")
        time.sleep(3600)


def build(demo):
    if demo:
        return create_demo_app()
    app = create_app({"PRODUCTION": True})
    database = app.config["DATABASE"]
    if not os.path.exists(database):
        log.warning("Creating a NEW empty database. If you expected records, "
                    "check the persistent disk.")
    with app.app_context():
        init_db()
    hours = number("SPENDWISE_BACKUP_HOURS", 24)
    if hours:
        threading.Thread(target=keep_backups, daemon=True,
                         args=(database, hours, max(1, number("SPENDWISE_BACKUP_KEEP", 14)))).start()
    return app


def main(arguments):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    if set(arguments) - {"--demo"}:
        sys.exit("Usage: python serve.py [--demo]")
    try:
        app = build("--demo" in arguments)
    except RuntimeError as error:
        sys.exit(str(error))
    serve(app,
          host=os.environ.get("SPENDWISE_BIND", "127.0.0.1"),
          port=number("PORT", 8000),
          threads=4,
          ident=None,  # do not advertise the server software
          max_request_body_size=64 * 1024,
          # The app itself decides which proxy headers to believe (ProxyFix).
          clear_untrusted_proxy_headers=False)


if __name__ == "__main__":
    main(sys.argv[1:])
