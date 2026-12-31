"""Shared test setup. Each test gets its own temporary database."""
import pytest

from app import create_app
from app.db import get_db, init_db


@pytest.fixture
def app(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.db")})
    with app.app_context():
        init_db()
    return app


@pytest.fixture
def client(app):
    """A pretend browser for calling the app."""
    return app.test_client()


@pytest.fixture
def db(app):
    with app.app_context():
        yield get_db()
