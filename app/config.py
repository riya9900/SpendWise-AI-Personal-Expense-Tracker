"""Settings for the app. Secrets must never be written in this file."""
from datetime import timedelta


class Config:
    CURRENCY_SYMBOL = "₹"
    MAX_CONTENT_LENGTH = 16 * 1024  # refuse request bodies over 16 KB

    # The login cookie (only used when a password is set).
    SESSION_COOKIE_HTTPONLY = True      # JavaScript cannot read it
    SESSION_COOKIE_SAMESITE = "Strict"  # other sites cannot send it
    SESSION_COOKIE_SECURE = True        # HTTPS, or your own computer, only
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)
