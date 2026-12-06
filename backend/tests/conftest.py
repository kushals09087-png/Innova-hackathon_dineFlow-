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

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.database import engine  # noqa: E402
from app.rate_limit import rate_limiter  # noqa: E402
from app.response_cache import clear_all_caches  # noqa: E402
from app.routers import manager as manager_router  # noqa: E402
from app.routers import public as public_router  # noqa: E402


@pytest.fixture()
def client(tmp_path):
    engine.dispose()
    db_path = Path(DB_FILE)
    if db_path.exists():
        db_path.unlink()
    rate_limiter._events.clear()
    clear_all_caches()
    upload_dir = tmp_path / "uploads" / "menu"
    upload_dir.mkdir(parents=True, exist_ok=True)
    orig_public_upload = public_router.UPLOAD_ROOT
    orig_manager_upload = manager_router.UPLOAD_ROOT
    public_router.UPLOAD_ROOT = upload_dir
    manager_router.UPLOAD_ROOT = upload_dir
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        public_router.UPLOAD_ROOT = orig_public_upload
        manager_router.UPLOAD_ROOT = orig_manager_upload
        engine.dispose()


@pytest.fixture()
def staff_tokens(client):
    tokens = {}
    for role, email in [
        ("MANAGER", "manager@dineflow.local"),
        ("CASHIER", "cashier@dineflow.local"),
        ("WAITER", "waiter@dineflow.local"),
        ("KITCHEN", "kitchen@dineflow.local"),
    ]:
        response = client.post("/api/auth/staff/login", json={"email": email, "password": "Dineflow@123"})
        assert response.status_code == 200, response.text
        tokens[role] = response.json()["access_token"]
    return tokens


@pytest.fixture()
def published_demo_menu(client, staff_tokens):
    """Publishes a few verified all-day items via Manager API for order/kitchen/bill/review tests."""
    headers = {"Authorization": f"Bearer {staff_tokens['MANAGER']}"}
    menu = client.get("/api/manager/menu", headers=headers)
    assert menu.status_code == 200, menu.text
    items_by_name = {item["name"]: item for item in menu.json()["items"]}

    to_publish = [
        ("Paneer Tikka", "VEG", 24900, 3),
        ("Masala Dosa", "VEG", 15900, 2),
        ("Hyderabadi Chicken Dum Biryani", "NON_VEG", 28900, 4),
    ]
    published = {}
    for name, food_type, price_paise, spice in to_publish:
        item = items_by_name[name]
        res = client.patch(
            f"/api/manager/menu/items/{item['id']}",
            headers=headers,
            json={
                "food_type": food_type,
                "dietary_verified": True,
                "price_paise": price_paise,
                "spice_level": spice,
                "availability_status": "AVAILABLE",
                "is_all_day": True,
            },
        )
        assert res.status_code == 200, res.text
        published[name] = res.json()
    return published
