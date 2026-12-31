from app import create_app


def test_homepage_opens(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"SpendWise AI" in response.data


def test_static_files_are_served(client):
    for path in ("/static/css/styles.css", "/static/js/home.js"):
        with client.get(path) as response:
            assert response.status_code == 200


def test_health_is_ok(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "database": "ok"}


def test_health_reports_database_not_set_up(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "empty.db")})
    response = app.test_client().get("/api/health")
    assert response.status_code == 503
    assert response.get_json()["database"] == "unavailable"
