from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from starlette.websockets import WebSocketDisconnect

from app.config import Settings
from app.database import SessionLocal
from app.models import OtpChallenge


def customer_login(client, identifier: str | None = None):
    identifier = identifier or f"customer-{uuid4().hex[:8]}@example.com"
    request = client.post("/api/auth/customer/request-otp", json={"name": "Test Diner", "identifier": identifier})
    assert request.status_code == 200, request.text
    otp = request.json().get("debug_otp")
    assert otp and len(otp) == 6
    verify = client.post("/api/auth/customer/verify-otp", json={"identifier": identifier, "code": otp})
    assert verify.status_code == 200, verify.text
    return verify.json()["access_token"]


def auth(token: str):
    return {"Authorization": f"Bearer {token}"}


def test_customer_order_and_idempotency(client, staff_tokens):
    token = customer_login(client)
    headers = auth(token)

    table = client.get("/api/public/restaurants/demo-cafe/tables/01/validate")
    assert table.status_code == 200 and table.json()["valid"] is True

    session = client.post(
        "/api/customer/sessions",
        headers=headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "01"},
    )
    assert session.status_code == 200, session.text
    session_id = session.json()["id"]

    menu = client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG")
    assert menu.status_code == 200
    assert menu.json()["items"]
    assert all(item["food_type"] == "VEG" for item in menu.json()["items"])
    paneer = next(item for item in menu.json()["items"] if item["name"] == "Paneer Tikka")

    key = str(uuid4())
    payload = {
        "session_id": session_id,
        "items": [{"menu_item_id": paneer["id"], "quantity": 2, "note": "Less spicy"}],
    }
    first = client.post("/api/customer/orders", headers={**headers, "Idempotency-Key": key}, json=payload)
    second = client.post("/api/customer/orders", headers={**headers, "Idempotency-Key": key}, json=payload)
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()["id"] == second.json()["id"]
    assert first.json()["total_paise"] == paneer["price_paise"] * 2

    changed_payload = {
        "session_id": session_id,
        "items": [{"menu_item_id": paneer["id"], "quantity": 1, "note": "Different request"}],
    }
    conflicting_retry = client.post(
        "/api/customer/orders",
        headers={**headers, "Idempotency-Key": key},
        json=changed_payload,
    )
    assert conflicting_retry.status_code == 409

    kitchen = client.get("/api/staff/orders?section=VEG", headers=auth(staff_tokens["KITCHEN"]))
    assert kitchen.status_code == 200
    order = next(row for row in kitchen.json() if row["id"] == first.json()["id"])
    assert all(item["food_type"] == "VEG" for item in order["items"])


def test_waiter_call_claim_and_complete(client, staff_tokens):
    customer_token = customer_login(client)
    headers = auth(customer_token)
    session = client.post(
        "/api/customer/sessions",
        headers=headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "02"},
    ).json()

    call = client.post(
        "/api/customer/service-requests",
        headers=headers,
        json={"session_id": session["id"], "request_type": "CALL_WAITER"},
    )
    assert call.status_code == 200, call.text
    request_id = call.json()["id"]

    waiter_headers = auth(staff_tokens["WAITER"])
    pending = client.get("/api/staff/service-requests", headers=waiter_headers)
    assert pending.status_code == 200
    assert any(item["id"] == request_id and item["table_number"] == "02" for item in pending.json())

    claim = client.post(f"/api/staff/service-requests/{request_id}/claim", headers=waiter_headers)
    assert claim.status_code == 200, claim.text
    assert claim.json()["status"] == "ACCEPTED"

    complete = client.post(f"/api/staff/service-requests/{request_id}/complete", headers=waiter_headers)
    assert complete.status_code == 200, complete.text
    status = client.get(f"/api/customer/service-requests/{request_id}", headers=headers)
    assert status.status_code == 200
    assert status.json()["status"] == "COMPLETED"


def test_role_based_access_is_enforced(client, staff_tokens):
    waiter_headers = auth(staff_tokens["WAITER"])
    kitchen_headers = auth(staff_tokens["KITCHEN"])

    manager_only = client.get("/api/manager/overview", headers=waiter_headers)
    assert manager_only.status_code == 403

    kitchen_missing_section = client.get("/api/staff/orders", headers=kitchen_headers)
    assert kitchen_missing_section.status_code == 422

    kitchen_invalid_section = client.get("/api/staff/orders?section=ALL", headers=kitchen_headers)
    assert kitchen_invalid_section.status_code == 422


def test_one_use_websocket_ticket(client, staff_tokens):
    response = client.post("/api/auth/staff/ws-ticket", headers=auth(staff_tokens["WAITER"]))
    assert response.status_code == 200, response.text
    ticket = response.json()["ticket"]
    assert len(ticket) >= 40

    # The first connection consumes the ticket; re-use must be rejected.
    with client.websocket_connect(f"/ws/staff/1?ticket={ticket}") as websocket:
        websocket.send_text("ping")
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/staff/1?ticket={ticket}"):
            pass


def test_security_headers_and_invalid_token(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"

    invalid = client.get("/api/manager/overview", headers={"Authorization": "Bearer tampered.token.value"})
    assert invalid.status_code == 401


def test_staff_cannot_claim_when_off_duty(client, staff_tokens):
    waiter_headers = auth(staff_tokens["WAITER"])
    set_off_duty = client.put("/api/staff/duty", headers=waiter_headers, json={"is_on_duty": False})
    assert set_off_duty.status_code == 200
    customer_token = customer_login(client)
    customer_headers = auth(customer_token)
    session = client.post(
        "/api/customer/sessions",
        headers=customer_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "03"},
    ).json()
    call = client.post(
        "/api/customer/service-requests",
        headers=customer_headers,
        json={"session_id": session["id"], "request_type": "CALL_WAITER"},
    )
    assert call.status_code == 200
    attempt = client.post(f"/api/staff/service-requests/{call.json()['id']}/claim", headers=waiter_headers)
    assert attempt.status_code == 409
    assert "duty" in attempt.json()["detail"].lower()


def test_customer_cannot_use_another_customers_session(client):
    first_token = customer_login(client)
    first_headers = auth(first_token)
    session = client.post(
        "/api/customer/sessions",
        headers=first_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "04"},
    ).json()

    second_headers = auth(customer_login(client))
    menu = client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG")
    item = menu.json()["items"][0]
    attempt = client.post(
        "/api/customer/orders",
        headers=second_headers,
        json={"session_id": session["id"], "items": [{"menu_item_id": item["id"], "quantity": 1}]},
    )
    assert attempt.status_code == 403


def test_otp_attempt_limit_and_expired_code_state(client):
    identifier = f"otp-{uuid4().hex[:8]}@example.com"
    issued = client.post(
        "/api/auth/customer/request-otp",
        json={"name": "OTP Test", "identifier": identifier},
    )
    assert issued.status_code == 200
    for _ in range(5):
        invalid = client.post(
            "/api/auth/customer/verify-otp",
            json={"identifier": identifier, "code": "000000" if issued.json()["debug_otp"] != "000000" else "111111"},
        )
        assert invalid.status_code == 400
    blocked = client.post(
        "/api/auth/customer/verify-otp",
        json={"identifier": identifier, "code": issued.json()["debug_otp"]},
    )
    assert blocked.status_code == 400 or blocked.status_code == 429


def test_kitchen_cannot_skip_order_status_steps(client, staff_tokens):
    customer_token = customer_login(client)
    customer_headers = auth(customer_token)
    session = client.post(
        "/api/customer/sessions",
        headers=customer_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "05"},
    ).json()
    menu = client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG").json()
    item = menu["items"][0]
    order = client.post(
        "/api/customer/orders",
        headers={**customer_headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": session["id"], "items": [{"menu_item_id": item["id"], "quantity": 1}]},
    ).json()
    kitchen_headers = auth(staff_tokens["KITCHEN"])
    kitchen_orders = client.get("/api/staff/orders?section=VEG", headers=kitchen_headers).json()
    order_row = next(row for row in kitchen_orders if row["id"] == order["id"])
    item_id = order_row["items"][0]["id"]

    skipped = client.patch(
        f"/api/staff/order-items/{item_id}/status",
        headers=kitchen_headers,
        json={"status": "READY"},
    )
    assert skipped.status_code == 409

    started = client.patch(
        f"/api/staff/order-items/{item_id}/status",
        headers=kitchen_headers,
        json={"status": "PREPARING"},
    )
    assert started.status_code == 200
    ready = client.patch(
        f"/api/staff/order-items/{item_id}/status",
        headers=kitchen_headers,
        json={"status": "READY"},
    )
    assert ready.status_code == 200


def test_customer_bill_preview_and_verified_food_review(client):
    token = customer_login(client)
    headers = auth(token)
    session = client.post(
        "/api/customer/sessions",
        headers=headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "06"},
    ).json()
    menu = client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG").json()
    paneer = next(item for item in menu["items"] if item["name"] == "Paneer Tikka")
    order = client.post(
        "/api/customer/orders",
        headers={**headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": session["id"], "items": [{"menu_item_id": paneer["id"], "quantity": 2}]},
    )
    assert order.status_code == 200, order.text

    bill = client.get(f"/api/customer/sessions/{session['id']}/bill", headers=headers)
    assert bill.status_code == 200, bill.text
    payload = bill.json()
    assert payload["subtotal_paise"] == paneer["price_paise"] * 2
    assert payload["cgst_rate_bps"] == 250
    assert payload["sgst_rate_bps"] == 250
    assert payload["total_paise"] == payload["subtotal_paise"] + payload["cgst_paise"] + payload["sgst_paise"]

    review = client.post(
        "/api/customer/reviews",
        headers=headers,
        json={"menu_item_id": paneer["id"], "rating": 5, "spice_feedback": 3, "comment": "Fresh and delicious."},
    )
    assert review.status_code == 200, review.text
    assert review.json()["is_verified"] is True

    public_reviews = client.get(f"/api/public/restaurants/demo-cafe/menu/items/{paneer['id']}/reviews")
    assert public_reviews.status_code == 200
    assert any(row["comment"] == "Fresh and delicious." and row["is_verified"] for row in public_reviews.json())

    duplicate = client.post(
        "/api/customer/reviews",
        headers=headers,
        json={"menu_item_id": paneer["id"], "rating": 4, "comment": "Second review for same order."},
    )
    assert duplicate.status_code == 409


def test_customer_cannot_review_unordered_dish(client):
    token = customer_login(client)
    headers = auth(token)
    menu = client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG").json()
    item = menu["items"][0]
    response = client.post(
        "/api/customer/reviews",
        headers=headers,
        json={"menu_item_id": item["id"], "rating": 5, "comment": "Trying to fake a review."},
    )
    assert response.status_code == 409


def test_manager_can_configure_demo_bill_tax_rates(client, staff_tokens):
    manager_headers = auth(staff_tokens["MANAGER"])
    waiter_headers = auth(staff_tokens["WAITER"])

    forbidden = client.put(
        "/api/manager/tax-config",
        headers=waiter_headers,
        json={"cgst_rate_bps": 300, "sgst_rate_bps": 300, "tax_label": "Restaurant-configured rates"},
    )
    assert forbidden.status_code == 403

    saved = client.put(
        "/api/manager/tax-config",
        headers=manager_headers,
        json={"cgst_rate_bps": 300, "sgst_rate_bps": 300, "tax_label": "Restaurant-configured rates"},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["cgst_rate_bps"] == 300
    assert saved.json()["sgst_rate_bps"] == 300
    assert saved.json()["is_demo"] is False


def test_cancelled_item_recalculates_order_total_bill_and_review_eligibility(client, staff_tokens):
    token = customer_login(client)
    headers = auth(token)
    manager_headers = auth(staff_tokens["MANAGER"])

    session = client.post(
        "/api/customer/sessions",
        headers=headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "07"},
    ).json()
    veg_items = client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG").json()["items"]
    paneer = next(item for item in veg_items if item["name"] == "Paneer Tikka")
    dosa = next(item for item in veg_items if item["name"] == "Masala Dosa")

    order = client.post(
        "/api/customer/orders",
        headers={**headers, "Idempotency-Key": str(uuid4())},
        json={
            "session_id": session["id"],
            "items": [
                {"menu_item_id": paneer["id"], "quantity": 1},
                {"menu_item_id": dosa["id"], "quantity": 1},
            ],
        },
    ).json()

    manager_orders = client.get("/api/staff/orders", headers=manager_headers).json()
    placed = next(row for row in manager_orders if row["id"] == order["id"])
    dosa_line = next(line for line in placed["items"] if line["menu_item_id"] == dosa["id"])

    cancelled = client.patch(
        f"/api/staff/order-items/{dosa_line['id']}/status",
        headers=manager_headers,
        json={"status": "CANCELLED"},
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["order_total_paise"] == paneer["price_paise"]

    bill = client.get(f"/api/customer/sessions/{session['id']}/bill", headers=headers).json()
    assert bill["subtotal_paise"] == paneer["price_paise"]
    assert len(bill["items"]) == 1
    assert bill["items"][0]["item_name"] == "Paneer Tikka"

    cancelled_review = client.post(
        "/api/customer/reviews",
        headers=headers,
        json={"menu_item_id": dosa["id"], "rating": 2, "comment": "Cancelled dish."},
    )
    assert cancelled_review.status_code == 409

    valid_review = client.post(
        "/api/customer/reviews",
        headers=headers,
        json={"menu_item_id": paneer["id"], "rating": 5, "comment": "Great paneer!"},
    )
    assert valid_review.status_code == 200, valid_review.text
    assert valid_review.json()["review_count"] == paneer["review_count"] + 1


def test_partial_ready_order_does_not_regress_to_placed(client, staff_tokens):
    token = customer_login(client)
    headers = auth(token)
    kitchen_headers = auth(staff_tokens["KITCHEN"])

    session = client.post(
        "/api/customer/sessions",
        headers=headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "08"},
    ).json()
    veg_items = client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG").json()["items"]
    first_item, second_item = veg_items[0], veg_items[1]

    order = client.post(
        "/api/customer/orders",
        headers={**headers, "Idempotency-Key": str(uuid4())},
        json={
            "session_id": session["id"],
            "items": [
                {"menu_item_id": first_item["id"], "quantity": 1},
                {"menu_item_id": second_item["id"], "quantity": 1},
            ],
        },
    ).json()

    kitchen_orders = client.get("/api/staff/orders?section=VEG", headers=kitchen_headers).json()
    order_row = next(row for row in kitchen_orders if row["id"] == order["id"])
    line_a_id = order_row["items"][0]["id"]

    start_a = client.patch(f"/api/staff/order-items/{line_a_id}/status", headers=kitchen_headers, json={"status": "PREPARING"})
    assert start_a.status_code == 200
    ready_a = client.patch(f"/api/staff/order-items/{line_a_id}/status", headers=kitchen_headers, json={"status": "READY"})
    assert ready_a.status_code == 200
    assert ready_a.json()["order_status"] == "PREPARING"


def test_customer_order_history_and_utc_timestamps(client):
    token = customer_login(client)
    headers = auth(token)
    other_headers = auth(customer_login(client))

    session = client.post(
        "/api/customer/sessions",
        headers=headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "01"},
    ).json()
    assert session["created_at"].endswith("Z") or session["created_at"].endswith("+00:00")

    menu = client.get("/api/public/restaurants/demo-cafe/menu?food_type=NON_VEG").json()
    biryani = menu["items"][0]
    placed = client.post(
        "/api/customer/orders",
        headers={**headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": session["id"], "customer_note": "No nuts", "items": [{"menu_item_id": biryani["id"], "quantity": 1}]},
    )
    assert placed.status_code == 200

    history = client.get(f"/api/customer/sessions/{session['id']}/orders", headers=headers)
    assert history.status_code == 200
    rows = history.json()
    assert len(rows) == 1
    assert rows[0]["customer_note"] == "No nuts"
    assert rows[0]["created_at"].endswith("Z") or rows[0]["created_at"].endswith("+00:00")

    forbidden = client.get(f"/api/customer/sessions/{session['id']}/orders", headers=other_headers)
    assert forbidden.status_code == 403


def test_manager_fallback_request_resolution_and_session_close(client, staff_tokens):
    waiter_headers = auth(staff_tokens["WAITER"])
    manager_headers = auth(staff_tokens["MANAGER"])

    assert client.put("/api/staff/duty", headers=waiter_headers, json={"is_on_duty": False}).status_code == 200

    customer_headers = auth(customer_login(client))
    session = client.post(
        "/api/customer/sessions",
        headers=customer_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "02"},
    ).json()

    call = client.post(
        "/api/customer/service-requests",
        headers=customer_headers,
        json={"session_id": session["id"], "request_type": "BILL"},
    )
    assert call.status_code == 200
    assert "manager" in call.json()["message"].lower()

    tables = client.get("/api/manager/tables", headers=manager_headers).json()
    table_02 = next(t for t in tables if t["table_number"] == "02")

    blocked_close = client.post(f"/api/manager/tables/{table_02['id']}/close-session", headers=manager_headers)
    assert blocked_close.status_code == 409

    resolved = client.post(f"/api/staff/service-requests/{call.json()['id']}/complete", headers=manager_headers)
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "COMPLETED"

    closed = client.post(f"/api/manager/tables/{table_02['id']}/close-session", headers=manager_headers)
    assert closed.status_code == 200
    assert closed.json()["status"] == "CLOSED"


def test_manager_staff_and_menu_management(client, staff_tokens):
    manager_headers = auth(staff_tokens["MANAGER"])
    waiter_headers = auth(staff_tokens["WAITER"])

    forbidden = client.post(
        "/api/manager/staff",
        headers=waiter_headers,
        json={"name": "Nope", "email": "nope@dineflow.local", "password": "Password@1234", "role": "WAITER"},
    )
    assert forbidden.status_code == 403

    created_staff = client.post(
        "/api/manager/staff",
        headers=manager_headers,
        json={"name": "Chef Mira", "email": "mira@dineflow.local", "password": "ChefPassword@123", "role": "KITCHEN"},
    )
    assert created_staff.status_code == 200, created_staff.text
    staff_id = created_staff.json()["id"]

    login_new = client.post("/api/auth/staff/login", json={"email": "mira@dineflow.local", "password": "ChefPassword@123"})
    assert login_new.status_code == 200

    me = client.get("/api/staff/me", headers=manager_headers).json()
    self_disable = client.patch(f"/api/manager/staff/{me['id']}/active", headers=manager_headers, json={"is_active": False})
    assert self_disable.status_code == 409

    disable_new = client.patch(f"/api/manager/staff/{staff_id}/active", headers=manager_headers, json={"is_active": False})
    assert disable_new.status_code == 200
    login_disabled = client.post("/api/auth/staff/login", json={"email": "mira@dineflow.local", "password": "ChefPassword@123"})
    assert login_disabled.status_code == 401

    veg_cat = client.post(
        "/api/manager/menu/categories",
        headers=manager_headers,
        json={"name": "Desserts", "food_type": "VEG", "display_order": 5},
    )
    assert veg_cat.status_code == 200
    cat_id = veg_cat.json()["id"]

    mismatch = client.post(
        "/api/manager/menu/items",
        headers=manager_headers,
        json={"category_id": cat_id, "name": "Bad Combo", "food_type": "NON_VEG", "price_paise": 10000, "spice_level": 1},
    )
    assert mismatch.status_code == 422

    dish = client.post(
        "/api/manager/menu/items",
        headers=manager_headers,
        json={
            "category_id": cat_id,
            "name": "Gulab Jamun",
            "food_type": "VEG",
            "price_paise": 9900,
            "spice_level": 0,
            "image_url": "/food/gulab-jamun.webp",
        },
    )
    assert dish.status_code == 200, dish.text


def test_blank_idempotency_key_and_expired_otp_rejected(client):
    headers = auth(customer_login(client))
    session = client.post(
        "/api/customer/sessions",
        headers=headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "03"},
    ).json()
    item = client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG").json()["items"][0]

    blank_key = client.post(
        "/api/customer/orders",
        headers={**headers, "Idempotency-Key": "   "},
        json={"session_id": session["id"], "items": [{"menu_item_id": item["id"], "quantity": 1}]},
    )
    assert blank_key.status_code == 422

    identifier = f"expired-{uuid4().hex[:8]}@example.com"
    issued = client.post("/api/auth/customer/request-otp", json={"name": "Expired", "identifier": identifier})
    assert issued.status_code == 200
    otp = issued.json()["debug_otp"]

    db = SessionLocal()
    try:
        challenge = db.query(OtpChallenge).filter_by(identifier=identifier).first()
        challenge.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    finally:
        db.close()

    expired = client.post("/api/auth/customer/verify-otp", json={"identifier": identifier, "code": otp})
    assert expired.status_code == 400
    assert "expired" in expired.json()["detail"].lower()


def test_websocket_origin_and_missing_ticket_and_cache_headers(client, staff_tokens):
    me_res = client.get("/api/staff/me", headers=auth(staff_tokens["MANAGER"]))
    assert me_res.status_code == 200
    assert me_res.headers.get("cache-control") == "no-store"

    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/staff/1"):
            pass

    ticket_res = client.post("/api/auth/staff/ws-ticket", headers=auth(staff_tokens["WAITER"]))
    assert ticket_res.status_code == 200
    ticket = ticket_res.json()["ticket"]

    # Disallowed Origin must be rejected without consuming the ticket.
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/staff/1?ticket={ticket}", headers={"Origin": "https://evil.example"}):
            pass

    # Allowed Origin succeeds with the same unused ticket.
    with client.websocket_connect(f"/ws/staff/1?ticket={ticket}", headers={"Origin": "http://localhost:5173"}) as ws:
        ws.send_text("ping")


def test_review_allowed_after_item_marked_unavailable(client, staff_tokens):
    headers = auth(customer_login(client))
    manager_headers = auth(staff_tokens["MANAGER"])
    session = client.post(
        "/api/customer/sessions",
        headers=headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "04"},
    ).json()
    paneer = next(
        i for i in client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG").json()["items"]
        if i["name"] == "Paneer Tikka"
    )
    order = client.post(
        "/api/customer/orders",
        headers={**headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": session["id"], "items": [{"menu_item_id": paneer["id"], "quantity": 1}]},
    )
    assert order.status_code == 200

    sold_out = client.patch(
        f"/api/manager/menu/items/{paneer['id']}/availability",
        headers=manager_headers,
        json={"is_available": False},
    )
    assert sold_out.status_code == 200

    review = client.post(
        "/api/customer/reviews",
        headers=headers,
        json={"menu_item_id": paneer["id"], "rating": 5, "comment": "Ordered right before it sold out."},
    )
    assert review.status_code == 200, review.text


def test_production_settings_validation():
    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(
            environment="production",
            secret_key="development-only-too-short",
            demo_otp_enabled=False,
            auto_create_schema=False,
            seed_demo_data=False,
            frontend_origins="https://app.dineflow.example",
            allowed_hosts="api.dineflow.example",
        )

    with pytest.raises(ValueError, match="DEMO_OTP_ENABLED"):
        Settings(
            environment="production",
            secret_key="x" * 64,
            demo_otp_enabled=True,
            auto_create_schema=False,
            seed_demo_data=False,
            frontend_origins="https://app.dineflow.example",
            allowed_hosts="api.dineflow.example",
        )

    valid = Settings(
        environment="production",
        secret_key="x" * 64,
        demo_otp_enabled=False,
        auto_create_schema=False,
        seed_demo_data=False,
        frontend_origins="https://app.dineflow.example/",
        allowed_hosts="api.dineflow.example",
    )
    assert valid.cors_origins == ["https://app.dineflow.example"]
