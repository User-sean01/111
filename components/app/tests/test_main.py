from fastapi.testclient import TestClient
from app.main import create_app, app


def test_create_app_includes_core_routers():
    """
    create_app should successfully create a FastAPI app and include the core routers.
    This is a broad structural test, not tied to low-level implementation details.
    """
    test_app = create_app()
    paths = {route.path for route in test_app.router.routes}

    # Only check a few key prefixes to avoid over-coupling to implementation details
    assert "/auth/login" in paths          # auth module
    assert "/questions" in paths           # question bank (list route)
    assert "/attempts" in paths            # answer submission
    assert "/worksheet/generate" in paths  # standard worksheet generation
    assert "/achievements" in paths        # achievements system
    assert "/health" in paths              # health check
    assert "/health/db" in paths           # database health check


def test_health_ok(client: TestClient):
    """
    GET /health should return 200 and {"ok": True},
    which is the most basic liveness check.
    """
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}


def test_health_db_ok_and_has_users_table(client: TestClient):
    """
    GET /health/db should:
    - Return 200
    - Have ok=True and connected=True
    - Include 'users' in the list of tables
    - Set has_users_table to True

    This acts as a lightweight "backend + DB" integration test.
    """
    resp = client.get("/health/db")
    assert resp.status_code == 200

    body = resp.json()
    assert body["ok"] is True
    assert body["connected"] is True

    # database_url should point to the sqlite test DB configured in conftest
    assert isinstance(body.get("database_url"), str)
    assert "sqlite" in body["database_url"]

    tables = body.get("tables") or []
    assert isinstance(tables, list)
    assert "users" in tables
    assert body.get("has_users_table") is True