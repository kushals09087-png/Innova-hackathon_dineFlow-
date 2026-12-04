from __future__ import annotations

import os
import tempfile
from pathlib import Path

# Set environment before importing the application module (settings are loaded at import time).
DB_FILE = tempfile.NamedTemporaryFile(prefix="dineflow-test-", suffix=".sqlite", delete=False).name
os.environ["ENVIRONMENT"] = "development"
os.environ["SECRET_KEY"] = "test-only-secret-key-that-is-long-enough-for-automated-tests-123456"
os.environ["DATABASE_URL"] = f"sqlite:///{DB_FILE}"
os.environ["FRONTEND_ORIGINS"] = "http://localhost:5173"
os.environ["DEMO_OTP_ENABLED"] = "true"
os.environ["AUTO_CREATE_SCHEMA"] = "true"
os.environ["SEED_DEMO_DATA"] = "true"
os.environ["DOCS_ENABLED"] = "false"

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import Base, engine
from app.rate_limit import rate_limiter


@pytest.fixture()
def client():
    engine.dispose()
    db_path = Path(DB_FILE)
    if db_path.exists():
        db_path.unlink()
    rate_limiter._events.clear()
    with TestClient(app) as test_client:
        yield test_client
    engine.dispose()


@pytest.fixture()
def staff_tokens(client):
    tokens = {}
    for role, email in [
        ("MANAGER", "manager@dineflow.local"),
        ("WAITER", "waiter@dineflow.local"),
        ("KITCHEN", "kitchen@dineflow.local"),
    ]:
        response = client.post("/api/auth/staff/login", json={"email": email, "password": "Dineflow@123"})
        assert response.status_code == 200, response.text
        tokens[role] = response.json()["access_token"]
    return tokens
