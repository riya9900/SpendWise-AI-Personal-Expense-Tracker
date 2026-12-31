"""The application factory: one function that builds the Flask app."""
import os

from flask import Flask

from ml.predict import DEFAULT_MODEL_PATH

from . import commands, db, env_file, errors, production, security
from .config import Config
from .routes import (analytics, anomalies, assistant, forecast, insights, pages,
                     suggestions, transactions)


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)

    # The database lives in the "instance" folder next to "app".
    app.config["DATABASE"] = os.path.join(app.instance_path, "spendwise.db")

    app.config["ML_MODEL_PATH"] = str(DEFAULT_MODEL_PATH)

    # Tests pass their own settings, so they never touch your real data.
    if test_config:
        app.config.update(test_config)
    demo = app.config.get("DEMO", False)

    # Keys and passwords come from outside the code. Tests never read yours, and
    # the public demo must not even load them.
    settings = {} if app.config["TESTING"] or demo else env_file.load_settings()
    mode = settings.get("SPENDWISE_ENV", "").strip().lower()
    if mode not in ("", "development", "production"):
        raise RuntimeError("SPENDWISE_ENV must be production, development or unset.")
    app.config.setdefault("DEMO", False)
    app.config.setdefault("PRODUCTION", mode == "production")
    app.config.setdefault("AI_SETTINGS", {
        name: value for name, value in settings.items() if name.startswith("AI_")})
    app.config.setdefault("PASSWORD_HASH", settings.get("SPENDWISE_PASSWORD_HASH", ""))
    app.config.setdefault("ALLOWED_HOSTS", [
        host.strip().lower()
        for host in settings.get("SPENDWISE_ALLOWED_HOSTS", "").split(",") if host.strip()])
    app.config.setdefault("DATA_DIR", settings.get("SPENDWISE_DATA_DIR", "").strip())
    proxies = settings.get("SPENDWISE_TRUSTED_PROXIES", "1").strip()
    app.config.setdefault("TRUSTED_PROXIES", int(proxies) if proxies.isdigit() else -1)
    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = settings.get("SPENDWISE_SECRET_KEY") or None

    # SPENDWISE_DATA_DIR moves the database, for example to a persistent disk.
    if app.config["DATA_DIR"] and not (test_config and "DATABASE" in test_config):
        app.config["DATABASE"] = os.path.join(app.config["DATA_DIR"], "spendwise.db")
    app.config.setdefault("AUTH_DATABASE", os.path.join(
        os.path.dirname(app.config["DATABASE"]), "auth.db"))

    if app.config["PRODUCTION"]:
        production.apply(app)  # stops here if anything is unsafe
    os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)

    db.init_app(app)
    errors.init_app(app)
    security.init_app(app)
    commands.init_app(app)
    app.register_blueprint(pages.bp)
    app.register_blueprint(transactions.bp)
    app.register_blueprint(analytics.bp)
    app.register_blueprint(suggestions.bp)
    app.register_blueprint(anomalies.bp)
    app.register_blueprint(forecast.bp)
    app.register_blueprint(insights.bp)
    app.register_blueprint(assistant.bp)
    return app
