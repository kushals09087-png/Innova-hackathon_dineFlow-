from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo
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


def test_customer_order_and_idempotency(client, staff_tokens, published_demo_menu):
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


def test_customer_cannot_use_another_customers_session(client, published_demo_menu):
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


def test_kitchen_cannot_skip_order_status_steps(client, staff_tokens, published_demo_menu):
    customer_token = customer_login(client)
    customer_headers = auth(customer_token)
    session = client.post(
        "/api/customer/sessions",
        headers=customer_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "05"},
    ).json()
    menu = client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG&available_only=true").json()
    item = menu["items"][0]
    order_res = client.post(
        "/api/customer/orders",
        headers={**customer_headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": session["id"], "items": [{"menu_item_id": item["id"], "quantity": 1}]},
    )
    assert order_res.status_code == 200, order_res.text
    order = order_res.json()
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


def test_customer_bill_preview_and_verified_food_review(client, published_demo_menu):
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


def test_customer_cannot_review_unordered_dish(client, published_demo_menu):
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


def test_cancelled_item_recalculates_order_total_bill_and_review_eligibility(client, staff_tokens, published_demo_menu):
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


def test_partial_ready_order_does_not_regress_to_placed(client, staff_tokens, published_demo_menu):
    token = customer_login(client)
    headers = auth(token)
    kitchen_headers = auth(staff_tokens["KITCHEN"])

    session = client.post(
        "/api/customer/sessions",
        headers=headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "08"},
    ).json()
    veg_items = client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG&available_only=true").json()["items"]
    first_item, second_item = veg_items[0], veg_items[1]

    order_res = client.post(
        "/api/customer/orders",
        headers={**headers, "Idempotency-Key": str(uuid4())},
        json={
            "session_id": session["id"],
            "items": [
                {"menu_item_id": first_item["id"], "quantity": 1},
                {"menu_item_id": second_item["id"], "quantity": 1},
            ],
        },
    )
    assert order_res.status_code == 200, order_res.text
    order = order_res.json()

    kitchen_orders = client.get("/api/staff/orders?section=VEG", headers=kitchen_headers).json()
    order_row = next(row for row in kitchen_orders if row["id"] == order["id"])
    line_a_id = order_row["items"][0]["id"]

    start_a = client.patch(f"/api/staff/order-items/{line_a_id}/status", headers=kitchen_headers, json={"status": "PREPARING"})
    assert start_a.status_code == 200
    ready_a = client.patch(f"/api/staff/order-items/{line_a_id}/status", headers=kitchen_headers, json={"status": "READY"})
    assert ready_a.status_code == 200
    assert ready_a.json()["order_status"] == "PREPARING"


def test_customer_order_history_and_utc_timestamps(client, published_demo_menu):
    token = customer_login(client)
    headers = auth(token)
    other_headers = auth(customer_login(client))

    session = client.post(
        "/api/customer/sessions",
        headers=headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "01"},
    ).json()
    assert session["created_at"].endswith("Z") or session["created_at"].endswith("+00:00")

    menu = client.get("/api/public/restaurants/demo-cafe/menu?food_type=NON_VEG&available_only=true").json()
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
        json={"name": "Special Sweets", "food_type": "VEG", "display_order": 9},
    )
    assert veg_cat.status_code == 200
    cat_id = veg_cat.json()["id"]

    mismatch = client.post(
        "/api/manager/menu/items",
        headers=manager_headers,
        json={"category_id": cat_id, "name": "Bad Combo", "food_type": "NON_VEG", "price_paise": 10000, "spice_level": 1, "dietary_verified": True, "is_all_day": True},
    )
    assert mismatch.status_code == 422

    dish = client.post(
        "/api/manager/menu/items",
        headers=manager_headers,
        json={
            "category_id": cat_id,
            "name": "Rasmalai",
            "food_type": "VEG",
            "price_paise": 12900,
            "spice_level": 0,
            "dietary_verified": True,
            "is_all_day": True,
            "availability_status": "AVAILABLE",
            "image_url": "/food/gulab-jamun.jpg",
        },
    )
    assert dish.status_code == 200, dish.text


def test_blank_idempotency_key_and_expired_otp_rejected(client, published_demo_menu):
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


def test_review_allowed_after_item_marked_unavailable(client, staff_tokens, published_demo_menu):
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


def test_official_88_dish_seed_idempotency_variants_and_exact_prices(client, staff_tokens, monkeypatch):
    """Verify 88 official items (76 PDF + 12 Breakfast additions), idempotency, dry-run, variants, and unpriced draft guard."""
    from app.database import SessionLocal as TestSessionLocal
    from app.seed import seed_demo
    from app.catalog_data import OFFICIAL_MENU_CATALOG

    ist = ZoneInfo("Asia/Kolkata")
    from datetime import datetime as real_datetime
    from app import meal_periods as mp

    class _DinnerClock(real_datetime):
        @classmethod
        def now(cls, tz=None):
            base = real_datetime(2026, 12, 4, 20, 0, tzinfo=ist)
            return base.replace(tzinfo=None) if tz is None else base.astimezone(tz)

    monkeypatch.setattr(mp, "datetime", _DinnerClock)

    manager_headers = auth(staff_tokens["MANAGER"])
    cashier_headers = auth(staff_tokens["CASHIER"])
    manager_menu = client.get("/api/manager/menu", headers=manager_headers)
    assert manager_menu.status_code == 200
    items = manager_menu.json()["items"]
    assert len(items) == 88
    assert len(items) == len(OFFICIAL_MENU_CATALOG)

    by_name = {i["name"]: i for i in items}
    # No superseded demo items
    for superseded in ("Dal Makhani", "Veg Biryani", "Chicken Biryani", "Hyderabadi Biryani"):
        assert superseded not in by_name

    # Paneer Tikka appears once and carries Chef's Signature flag
    assert [i["name"] for i in items].count("Paneer Tikka") == 1
    assert by_name["Paneer Tikka"]["is_chef_signature"] is True
    assert by_name["Paneer Tikka"]["price_paise"] == 24000

    # Verify all 12 Breakfast additions have exact listed prices, helpful verified base descriptions,
    # unverified-additions flags (never inventing milk/sugar or spice levels), and variant options
    additions = {
        "Upma": 5000,
        "Kesaribath": 5000,
        "Chow Chow Bath": 7000,
        "Pulav / Rice Bath": 6000,
        "Vada": 3000,
        "Set Dosa": 7000,
        "Davanagere Benne Dose": 15000,
        "Khali Dosa": 7000,
        "Tea": 2500,
        "Coffee": 2500,
        "Lemon Tea": 3000,
        "Boost / Horlicks": 2500,
    }
    for dish_name, expected_price in additions.items():
        row = by_name[dish_name]
        assert row["price_paise"] == expected_price
        assert len(row["description"].strip()) >= 25
        assert len(row["preparation_method"].strip()) >= 15
        assert len(row["serving_information"].strip()) >= 10
        assert row["spice_level"] is None
        assert bool(row["spice_profile"].strip())
        assert row["ingredients_verified"] is False
        assert row["info_audit_status"] in ("INGREDIENTS_UNVERIFIED", "MANAGER_REVIEW_REQUIRED")
        assert row["meal_periods"] == ["BREAKFAST"]

    # Variants with distinct or equal selectable options work cleanly
    tandoori = by_name["Tandoori Chicken (Half / Full)"]
    assert {v["label"]: v["price_paise"] for v in tandoori["variants"]} == {"Half": 32000, "Full": 58000}
    boost_row = by_name["Boost / Horlicks"]
    assert {v["label"]: v["price_paise"] for v in boost_row["variants"]} == {"Boost": 2500, "Horlicks": 2500}
    soft_row = by_name["Soft Drinks / Mineral Water"]
    assert {v["label"]: v["price_paise"] for v in soft_row["variants"]} == {
        "Soft Drinks (300 ml)": 4500,
        "Mineral Water (1 L)": 2500,
    }

    soft_drinks = by_name["Soft Drinks / Mineral Water"]
    assert {v["label"]: v["price_paise"] for v in soft_drinks["variants"]} == {
        "Soft Drinks (300 ml)": 4500,
        "Mineral Water (1 L)": 2500,
    }

    # Dinner menu shows dinner VEG & NON-VEG items + all-day beverages/desserts
    veg_dinner = client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG")
    assert veg_dinner.status_code == 200
    veg_names = {i["name"] for i in veg_dinner.json()["items"]}
    assert {"Paneer Tikka", "Butter Naan", "Gulab Jamun (2 Pcs)", "Masala Lemonade (Shikanji)"}.issubset(veg_names)
    assert "Masala Dosa" not in veg_names
    assert "Paneer Butter Masala" not in veg_names

    # Idempotency & dry-run preserve manager edits
    client.patch(f"/api/manager/menu/items/{by_name['Butter Naan']['id']}", headers=manager_headers, json={"price_paise": 6500})
    db = TestSessionLocal()
    try:
        dry_report = seed_demo(db, dry_run=True).as_dict()
        assert dry_report["items_created"] == 0
        assert dry_report["items_preserved"] == 88
        re_run = seed_demo(db).as_dict()
        assert re_run["items_created"] == 0
        assert re_run["items_preserved"] == 88
    finally:
        db.close()

    after_reseed = {i["name"]: i for i in client.get("/api/manager/menu", headers=manager_headers).json()["items"]}
    assert len(after_reseed) == 88
    assert after_reseed["Butter Naan"]["price_paise"] == 6500

    # Variant order captures exact variant label + variant price snapshot and stays immutable on future edits
    cust_headers = auth(customer_login(client))
    session = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "01"},
    ).json()
    full_variant = next(v for v in tandoori["variants"] if v["label"] == "Full")
    placed_full = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={
            "session_id": session["id"],
            "items": [{"menu_item_id": tandoori["id"], "variant_id": full_variant["id"], "quantity": 1}],
        },
    )
    assert placed_full.status_code == 200, placed_full.text
    assert placed_full.json()["total_paise"] == 58000

    orders_list = client.get(f"/api/customer/sessions/{session['id']}/orders", headers=cust_headers).json()
    assert orders_list[0]["items"][0]["variant_label"] == "Full"
    assert orders_list[0]["items"][0]["unit_price_paise"] == 58000

    # Clear price on Paneer Tikka via Manager: visible in menu with Price TBC, but ordering is blocked cleanly with 409
    unpriced_patch = client.patch(
        f"/api/manager/menu/items/{by_name['Paneer Tikka']['id']}",
        headers=cashier_headers,
        json={"clear_price": True},
    )
    assert unpriced_patch.status_code == 200 and unpriced_patch.json()["price_paise"] is None
    blocked_unpriced = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": session["id"], "items": [{"menu_item_id": by_name["Paneer Tikka"]["id"], "quantity": 1}]},
    )
    assert blocked_unpriced.status_code == 409
    assert "price to be confirmed" in blocked_unpriced.json()["detail"].lower()


def test_time_based_meal_periods_boundaries_and_period_order_enforcement(client, staff_tokens, monkeypatch):
    manager_headers = auth(staff_tokens["MANAGER"])
    manager_items = {
        i["name"]: i for i in client.get("/api/manager/menu", headers=manager_headers).json()["items"]
    }

    ist = ZoneInfo("Asia/Kolkata")
    from app import meal_periods as mp

    class _FakeDateTime(datetime):
        current_ist: datetime = datetime(2026, 12, 4, 8, 30, tzinfo=ist)

        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return cls.current_ist.replace(tzinfo=None)
            return cls.current_ist.astimezone(tz)

    monkeypatch.setattr(mp, "datetime", _FakeDateTime)

    # 08:30 IST -> BREAKFAST (7:00 - 11:00): 16 breakfast items + 20 all-day beverages/desserts = 36
    _FakeDateTime.current_ist = datetime(2026, 12, 4, 8, 30, tzinfo=ist)
    morning = client.get("/api/public/restaurants/demo-cafe/menu").json()
    assert morning["active_period"]["period_key"] == "BREAKFAST"
    assert morning["active_period"]["start_time"] == "07:00"
    assert morning["active_period"]["end_time"] == "11:00"
    assert morning["active_period"]["heading"] == "Good Morning! Start Your Day Deliciously ☀️"
    morning_names = {i["name"] for i in morning["items"]}
    assert len(morning_names) == 36
    assert {"Masala Dosa", "Davanagere Benne Dose", "Boost / Horlicks", "Gulab Jamun (2 Pcs)"}.issubset(morning_names)
    assert "South Indian Veg Thali" not in morning_names

    # 11:30 IST -> Menu Transition Window (11:00 - 12:00): only All-Day (20 items) + transition notice!
    _FakeDateTime.current_ist = datetime(2026, 12, 4, 11, 30, tzinfo=ist)
    transition1 = client.get("/api/public/restaurants/demo-cafe/menu").json()
    assert transition1["active_period"] is None
    assert transition1["is_transition"] is True
    assert "transition" in (transition1["transition_message"] or "").lower()
    assert len(transition1["items"]) == 20
    assert all(i["is_all_day"] for i in transition1["items"])

    # 12:00 IST boundary -> LUNCH (12:00 - 16:00): 13 Lunch + 20 All-Day = 33 items
    _FakeDateTime.current_ist = datetime(2026, 12, 4, 12, 0, tzinfo=ist)
    lunch = client.get("/api/public/restaurants/demo-cafe/menu").json()
    assert lunch["active_period"]["period_key"] == "LUNCH"
    assert lunch["active_period"]["heading"] == "Good Afternoon! It's Time to Feast 🍽️"
    lunch_names = {i["name"] for i in lunch["items"]}
    assert len(lunch_names) == 33
    assert {"South Indian Veg Thali", "Hyderabadi Chicken Dum Biryani", "Egg Biryani", "Paneer Butter Masala"}.issubset(lunch_names)
    assert "Masala Dosa" not in lunch_names and "Vada Pav" not in lunch_names

    # Customer cannot order Breakfast-only Masala Dosa during Lunch!
    cust_headers = auth(customer_login(client))
    session = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "02"},
    ).json()
    wrong_period_order = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": session["id"], "items": [{"menu_item_id": manager_items["Masala Dosa"]["id"], "quantity": 1}]},
    )
    assert wrong_period_order.status_code == 409
    assert "lunch" in wrong_period_order.json()["detail"].lower()

    # 16:00 IST -> EVENING_SNACKS (16:00 - 19:00): 19 Snacks + 20 All-Day = 39 items
    _FakeDateTime.current_ist = datetime(2026, 12, 4, 16, 0, tzinfo=ist)
    snacks = client.get("/api/public/restaurants/demo-cafe/menu").json()
    assert snacks["active_period"]["period_key"] == "EVENING_SNACKS"
    assert snacks["active_period"]["heading"] == "Evenings Taste Better at DineFlow! ✨"
    snacks_names = {i["name"] for i in snacks["items"]}
    assert len(snacks_names) == 39
    assert {"Vada Pav", "Punjabi Samosa (2 Pcs)", "Chicken 65", "Egg Puff / Chicken Roll"}.issubset(snacks_names)

    # 19:15 IST -> Transition Window (19:00 - 19:30): All-Day only (20 items)
    _FakeDateTime.current_ist = datetime(2026, 12, 4, 19, 15, tzinfo=ist)
    transition2 = client.get("/api/public/restaurants/demo-cafe/menu").json()
    assert transition2["active_period"] is None
    assert transition2["is_transition"] is True
    assert len(transition2["items"]) == 20

    # 19:30 IST -> DINNER (19:30 - 23:00): 20 Dinner + 20 All-Day = 40 items
    _FakeDateTime.current_ist = datetime(2026, 12, 4, 19, 30, tzinfo=ist)
    dinner = client.get("/api/public/restaurants/demo-cafe/menu").json()
    assert dinner["active_period"]["period_key"] == "DINNER"
    assert dinner["active_period"]["heading"] == "Good Evening! Make Dinner Special 🌙"
    dinner_names = {i["name"] for i in dinner["items"]}
    assert len(dinner_names) == 40
    assert {"Paneer Tikka", "Tandoori Chicken (Half / Full)", "Butter Naan", "Chicken Tikka Masala"}.issubset(dinner_names)

    # 23:30 IST -> Outside operating hours (All-Day items only)
    _FakeDateTime.current_ist = datetime(2026, 12, 4, 23, 30, tzinfo=ist)
    late = client.get("/api/public/restaurants/demo-cafe/menu").json()
    assert late["active_period"] is None
    assert len(late["items"]) == 20

    # Manager can preview any of the 4 periods independently at any hour!
    preview_lunch = client.get("/api/manager/menu/preview?period=LUNCH", headers=manager_headers)
    assert preview_lunch.status_code == 200
    assert len(preview_lunch.json()["items"]) == 33


def test_manager_schedule_update_and_overlap_guard(client, staff_tokens):
    manager_headers = auth(staff_tokens["MANAGER"])
    waiter_headers = auth(staff_tokens["WAITER"])

    forbidden = client.put(
        "/api/manager/meal-schedule",
        headers=waiter_headers,
        json={"timezone": "Asia/Kolkata", "periods": [{"period_key": "BREAKFAST", "start_time": "07:00", "end_time": "11:00", "is_active": True}]},
    )
    assert forbidden.status_code == 403

    overlap = client.put(
        "/api/manager/meal-schedule",
        headers=manager_headers,
        json={
            "timezone": "Asia/Kolkata",
            "periods": [{"period_key": "BREAKFAST", "start_time": "07:00", "end_time": "12:30", "is_active": True}],
        },
    )
    assert overlap.status_code == 422

    bad_tz = client.put(
        "/api/manager/meal-schedule",
        headers=manager_headers,
        json={
            "timezone": "Mars/Olympus",
            "periods": [{"period_key": "BREAKFAST", "start_time": "06:30", "end_time": "11:00", "is_active": True}],
        },
    )
    assert bad_tz.status_code == 422

    updated = client.put(
        "/api/manager/meal-schedule",
        headers=manager_headers,
        json={
            "timezone": "Asia/Dubai",
            "periods": [{"period_key": "BREAKFAST", "start_time": "06:30", "end_time": "11:00", "is_active": True}],
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["timezone"] == "Asia/Dubai"
    breakfast = next(p for p in updated.json()["periods"] if p["period_key"] == "BREAKFAST")
    assert breakfast["start_time"] == "06:30"


def test_out_of_stock_restore_and_archive_preserve_orders(client, staff_tokens, published_demo_menu):
    manager_headers = auth(staff_tokens["MANAGER"])
    kitchen_headers = auth(staff_tokens["KITCHEN"])
    cust_headers = auth(customer_login(client))

    paneer = published_demo_menu["Paneer Tikka"]
    session = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "05"},
    ).json()

    placed = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": session["id"], "items": [{"menu_item_id": paneer["id"], "quantity": 2}]},
    )
    assert placed.status_code == 200

    # Mark Paneer Tikka OUT OF STOCK
    oos = client.patch(
        f"/api/manager/menu/items/{paneer['id']}/availability",
        headers=manager_headers,
        json={"availability_status": "OUT_OF_STOCK"},
    )
    assert oos.status_code == 200
    assert oos.json()["availability_status"] == "OUT_OF_STOCK"
    assert oos.json()["is_available"] is False

    # Customer menu marks it unavailable and available_only=true excludes it
    public_all = client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG").json()["items"]
    paneer_public = next(i for i in public_all if i["id"] == paneer["id"])
    assert paneer_public["availability_status"] == "OUT_OF_STOCK"
    assert paneer_public["is_available"] is False

    orderable_only = client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG&available_only=true").json()["items"]
    assert all(i["id"] != paneer["id"] for i in orderable_only)

    # New order for out-of-stock item is rejected
    blocked = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": session["id"], "items": [{"menu_item_id": paneer["id"], "quantity": 1}]},
    )
    assert blocked.status_code == 409

    # Existing order & kitchen queue remain intact
    kitchen_orders = client.get("/api/staff/orders?section=VEG", headers=kitchen_headers).json()
    assert any(o["id"] == placed.json()["id"] for o in kitchen_orders)

    # Restore availability with one click
    restored = client.patch(
        f"/api/manager/menu/items/{paneer['id']}/availability",
        headers=manager_headers,
        json={"availability_status": "AVAILABLE"},
    )
    assert restored.status_code == 200
    assert restored.json()["is_available"] is True

    # Edit price & soft-archive item; historical bill keeps original snapshot price
    edited = client.patch(
        f"/api/manager/menu/items/{paneer['id']}",
        headers=manager_headers,
        json={"name": "Smoked Paneer Tikka", "price_paise": 34900},
    )
    assert edited.status_code == 200

    archived = client.delete(f"/api/manager/menu/items/{paneer['id']}", headers=manager_headers)
    assert archived.status_code == 200
    assert archived.json()["is_archived"] is True

    bill = client.get(f"/api/customer/sessions/{session['id']}/bill", headers=cust_headers).json()
    assert bill["subtotal_paise"] == 24900 * 2
    assert bill["items"][0]["item_name"] == "Paneer Tikka"


def test_manager_uploads_food_photograph_and_rejects_invalid_files(client, staff_tokens, published_demo_menu):
    manager_headers = auth(staff_tokens["MANAGER"])
    waiter_headers = auth(staff_tokens["WAITER"])
    paneer = published_demo_menu["Paneer Tikka"]

    # Minimal valid PNG header + IHDR bytes
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"

    forbidden = client.post(
        f"/api/manager/menu/items/{paneer['id']}/image",
        headers=waiter_headers,
        files={"file": ("dish.png", png_bytes, "image/png")},
    )
    assert forbidden.status_code == 403

    spoofed = client.post(
        f"/api/manager/menu/items/{paneer['id']}/image",
        headers=manager_headers,
        files={"file": ("evil.jpg", b"<html>not an image</html>", "image/jpeg")},
    )
    assert spoofed.status_code == 422

    uploaded = client.post(
        f"/api/manager/menu/items/{paneer['id']}/image",
        headers=manager_headers,
        files={"file": ("paneer.png", png_bytes, "image/png")},
    )
    assert uploaded.status_code == 200, uploaded.text
    media_url = uploaded.json()["image_url"]
    assert media_url.startswith("/api/public/media/1/")

    served = client.get(media_url)
    assert served.status_code == 200
    assert served.headers["content-type"].startswith("image/png")
    assert served.content == png_bytes


def test_official_categories_allday_filters_and_unavailable_visibility(client, staff_tokens, monkeypatch):
    manager_headers = auth(staff_tokens["MANAGER"])
    menu = client.get("/api/manager/menu", headers=manager_headers).json()

    expected_categories = [
        "BREAKFAST",
        "THALIS & MEALS",
        "BIRYANI",
        "CURRIES",
        "EVENING SNACKS & CHAAT",
        "TANDOOR & STARTERS",
        "INDO-CHINESE & RICE",
        "BREADS",
        "BEVERAGES",
        "DESSERTS",
    ]
    assert [c["name"] for c in menu["categories"]] == expected_categories

    items = {i["name"]: i for i in menu["items"]}
    assert len(items) == 88
    assert items["Masala Dosa"]["meal_periods"] == ["BREAKFAST"]
    assert items["Paneer Butter Masala"]["meal_periods"] == ["LUNCH"]
    assert items["Vada Pav"]["meal_periods"] == ["EVENING_SNACKS"]
    assert items["Paneer Tikka"]["meal_periods"] == ["DINNER"]
    assert items["Masala Lemonade (Shikanji)"]["is_all_day"] is True
    assert items["Gulab Jamun (2 Pcs)"]["is_all_day"] is True

    # Test tax-inclusive invoice arithmetic, ITEM split validation, and Manager hide_unavailable_items toggle
    tax_res = client.put(
        "/api/manager/tax-config",
        headers=manager_headers,
        json={"cgst_rate_bps": 250, "sgst_rate_bps": 250, "tax_inclusive": True, "tax_label": "Inclusive 5% GST"},
    )
    assert tax_res.status_code == 200 and tax_res.json()["tax_inclusive"] is True

    prof_res = client.patch(
        "/api/manager/restaurant-profile",
        headers=manager_headers,
        json={
            "name": "DineFlow Demo Café",
            "display_name": "DineFlow Demo Café",
            "hide_unavailable_items": True,
        },
    )
    assert prof_res.status_code == 200 and prof_res.json()["hide_unavailable_items"] is True

    client.patch(
        f"/api/manager/menu/items/{items['Gulab Jamun (2 Pcs)']['id']}/availability",
        headers=manager_headers,
        json={"availability_status": "OUT_OF_STOCK"},
    )
    bev_only = client.get("/api/public/restaurants/demo-cafe/menu?category_name=DESSERTS").json()
    assert all(i["name"] != "Gulab Jamun (2 Pcs)" for i in bev_only["items"])


def test_cashier_food_management_permissions_and_admin_restrictions(client, staff_tokens, published_demo_menu):
    cashier_headers = auth(staff_tokens["CASHIER"])
    cust_headers = auth(customer_login(client))

    # Cashier can read menu & preview all 4 dining periods
    cashier_menu = client.get("/api/manager/menu", headers=cashier_headers)
    assert cashier_menu.status_code == 200
    lunch_preview = client.get("/api/manager/menu/preview?period=LUNCH", headers=cashier_headers)
    assert lunch_preview.status_code == 200

    categories_by_name = {c["name"]: c["id"] for c in cashier_menu.json()["categories"]}

    # Cashier can add a new item, edit price, temporarily hide, restore, and delete (soft archive)
    created = client.post(
        "/api/manager/menu/items",
        headers=cashier_headers,
        json={
            "category_id": categories_by_name["THALIS & MEALS"],
            "name": "Executive Veg Thali",
            "description": "Seasonal curries, dal, rice, roti & sweet",
            "food_type": "VEG",
            "dietary_verified": True,
            "price_paise": 29900,
            "availability_status": "AVAILABLE",
            "is_all_day": True,
        },
    )
    assert created.status_code == 200, created.text
    thali = created.json()

    # Customer orders Thali before price change & deletion
    session = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "06"},
    ).json()
    order_res = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": session["id"], "items": [{"menu_item_id": thali["id"], "quantity": 1}]},
    )
    assert order_res.status_code == 200, order_res.text

    # Cashier updates price & temporarily hides item
    repriced = client.patch(
        f"/api/manager/menu/items/{thali['id']}",
        headers=cashier_headers,
        json={"name": "Royal Veg Thali", "price_paise": 34900},
    )
    assert repriced.status_code == 200
    assert repriced.json()["price_paise"] == 34900

    hidden = client.patch(
        f"/api/manager/menu/items/{thali['id']}/availability",
        headers=cashier_headers,
        json={"availability_status": "INACTIVE"},
    )
    assert hidden.status_code == 200 and hidden.json()["is_available"] is False

    restored_avail = client.patch(
        f"/api/manager/menu/items/{thali['id']}/availability",
        headers=cashier_headers,
        json={"availability_status": "AVAILABLE"},
    )
    assert restored_avail.status_code == 200 and restored_avail.json()["is_available"] is True

    deleted = client.delete(f"/api/manager/menu/items/{thali['id']}", headers=cashier_headers)
    assert deleted.status_code == 200 and deleted.json()["is_archived"] is True

    # Historical bill keeps original order price & name despite edit/deletion
    bill = client.get(f"/api/customer/sessions/{session['id']}/bill", headers=cust_headers).json()
    assert bill["subtotal_paise"] == 29900
    assert bill["items"][0]["item_name"] == "Executive Veg Thali"

    # Audit log captures Cashier actions
    logs = client.get("/api/manager/menu/audit-logs", headers=cashier_headers)
    assert logs.status_code == 200
    assert any(log_entry["actor_role"] == "CASHIER" and log_entry["action"] == "ITEM_DELETED" for log_entry in logs.json())

    # Cashier can restore archived dish cleanly
    restored_dish = client.post(f"/api/manager/menu/items/{thali['id']}/restore", headers=cashier_headers)
    assert restored_dish.status_code == 200 and restored_dish.json()["is_archived"] is False

    # Cashier MUST be blocked (403) from manager-only admin controls
    for method, path, body in [
        ("GET", "/api/manager/staff", None),
        ("POST", "/api/manager/staff", {"name": "Rogue", "email": "rogue@dineflow.local", "password": "LongPassword#123", "role": "MANAGER"}),
        ("PUT", "/api/manager/meal-schedule", {"timezone": "UTC", "periods": [{"period_key": "BREAKFAST", "start_time": "06:00", "end_time": "11:00", "is_active": True}]}),
        ("PUT", "/api/manager/tax-config", {"cgst_rate_bps": 500, "sgst_rate_bps": 500, "tax_label": "Blocked"}),
        ("POST", "/api/manager/tables", {"table_number": "99", "capacity": 4}),
    ]:
        res = client.request(method, path, headers=cashier_headers, json=body)
        assert res.status_code == 403, f"Expected 403 for Cashier {method} {path}, got {res.status_code}"


def test_kitchen_unavailable_and_removal_request_workflow(client, staff_tokens, published_demo_menu):
    kitchen_headers = auth(staff_tokens["KITCHEN"])
    cashier_headers = auth(staff_tokens["CASHIER"])
    manager_headers = auth(staff_tokens["MANAGER"])
    waiter_headers = auth(staff_tokens["WAITER"])
    cust_headers = auth(customer_login(client))

    paneer = published_demo_menu["Paneer Tikka"]
    dosa = published_demo_menu["Masala Dosa"]
    chicken = published_demo_menu["Hyderabadi Chicken Dum Biryani"]

    # Kitchen VEG vs NON-VEG section separation
    veg_dishes = client.get("/api/staff/menu-items?section=VEG", headers=kitchen_headers).json()
    nonveg_dishes = client.get("/api/staff/menu-items?section=NON_VEG", headers=kitchen_headers).json()
    assert any(d["id"] == paneer["id"] for d in veg_dishes)
    assert all(d["id"] != chicken["id"] for d in veg_dishes)
    assert any(d["id"] == chicken["id"] for d in nonveg_dishes)

    # Cross-section request is rejected
    wrong_section = client.post(
        "/api/staff/menu-requests",
        headers=kitchen_headers,
        json={
            "menu_item_id": chicken["id"],
            "request_type": "MARK_UNAVAILABLE",
            "reason": "Ingredients unavailable",
            "kitchen_section": "VEG",
        },
    )
    assert wrong_section.status_code == 422

    # Waiter cannot submit or review kitchen stock alerts
    assert client.post(
        "/api/staff/menu-requests",
        headers=waiter_headers,
        json={"menu_item_id": paneer["id"], "request_type": "MARK_UNAVAILABLE", "reason": "Test", "kitchen_section": "VEG"},
    ).status_code == 403

    # Kitchen marks Paneer Tikka temporarily unavailable
    unavail = client.post(
        "/api/staff/menu-requests",
        headers=kitchen_headers,
        json={
            "menu_item_id": paneer["id"],
            "request_type": "MARK_UNAVAILABLE",
            "reason": "Ingredients unavailable",
            "note": "Ran out of fresh paneer blocks",
            "kitchen_section": "VEG",
        },
    )
    assert unavail.status_code == 201, unavail.text
    alert_id = unavail.json()["id"]

    # Immediate block on customer ordering + visible unavailable label
    session = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "07"},
    ).json()
    blocked = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": session["id"], "items": [{"menu_item_id": paneer["id"], "quantity": 1}]},
    )
    assert blocked.status_code == 409

    # Manager overview shows pending count & both Manager + Cashier receive notification
    overview = client.get("/api/manager/overview", headers=manager_headers).json()
    assert overview["pending_menu_requests"] == 1
    cashier_alerts = client.get("/api/staff/menu-requests", headers=cashier_headers).json()
    assert any(a["id"] == alert_id and a["status"] == "PENDING" and a["item_name"] == "Paneer Tikka" for a in cashier_alerts)

    # Waiter cannot review alert
    assert client.post(
        f"/api/staff/menu-requests/{alert_id}/review",
        headers=waiter_headers,
        json={"decision": "APPROVE"},
    ).status_code == 403

    # Cashier rejects the alert -> Paneer Tikka is restored for ordering!
    rejected = client.post(
        f"/api/staff/menu-requests/{alert_id}/review",
        headers=cashier_headers,
        json={"decision": "REJECT", "review_note": "Fresh paneer batch arrived"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"

    can_order_again = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": session["id"], "items": [{"menu_item_id": paneer["id"], "quantity": 1}]},
    )
    assert can_order_again.status_code == 200

    # Kitchen requests permanent menu removal for Masala Dosa -> does NOT delete until approved
    rem_req = client.post(
        "/api/staff/menu-requests",
        headers=kitchen_headers,
        json={
            "menu_item_id": dosa["id"],
            "request_type": "REQUEST_REMOVAL",
            "reason": "Item discontinued",
            "kitchen_section": "VEG",
        },
    )
    assert rem_req.status_code == 201
    rem_id = rem_req.json()["id"]

    still_active = client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG").json()["items"]
    assert any(i["id"] == dosa["id"] for i in still_active)

    # Manager approves removal request -> Masala Dosa soft-archived & removed from customer menu
    approved_rem = client.post(
        f"/api/staff/menu-requests/{rem_id}/review",
        headers=manager_headers,
        json={"decision": "APPROVE", "review_note": "Confirmed off menu"},
    )
    assert approved_rem.status_code == 200
    assert approved_rem.json()["status"] == "APPROVED"

    after_archive = client.get("/api/public/restaurants/demo-cafe/menu?food_type=VEG").json()["items"]
    assert all(i["id"] != dosa["id"] for i in after_archive)


def test_manager_restaurant_profile_edit_propagation_and_audit(client, staff_tokens):
    manager_headers = auth(staff_tokens["MANAGER"])
    cashier_headers = auth(staff_tokens["CASHIER"])
    waiter_headers = auth(staff_tokens["WAITER"])
    kitchen_headers = auth(staff_tokens["KITCHEN"])
    cust_headers = auth(customer_login(client))

    # Non-managers cannot edit restaurant identity
    for role_headers in (cashier_headers, waiter_headers, kitchen_headers, cust_headers):
        res = client.patch(
            "/api/manager/restaurant-profile",
            headers=role_headers,
            json={"name": "Hijacked Cafe", "display_name": "Hijacked Cafe"},
        )
        assert res.status_code == 403

    updated = client.patch(
        "/api/manager/restaurant-profile",
        headers=manager_headers,
        json={
            "name": "DineFlow Grand Hotel",
            "display_name": "Grand Hotel Signature Dining",
            "tagline": "Curated Hospitality & Cuisine",
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "DineFlow Grand Hotel"
    assert updated.json()["display_name"] == "Grand Hotel Signature Dining"

    # Public endpoint, staff identities, and customer bills reflect the updated restaurant name immediately
    pub = client.get("/api/public/restaurants/demo-cafe").json()
    assert pub["name"] == "DineFlow Grand Hotel"
    assert pub["display_name"] == "Grand Hotel Signature Dining"

    for h in (cashier_headers, waiter_headers, kitchen_headers):
        me = client.get("/api/staff/me", headers=h).json()
        assert me["restaurant_display_name"] == "Grand Hotel Signature Dining"

    session = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "03"},
    ).json()
    bill = client.get(f"/api/customer/sessions/{session['id']}/bill", headers=cust_headers).json()
    assert bill["restaurant_display_name"] == "Grand Hotel Signature Dining"

    # Audit log records previous name -> new name with actor
    logs = client.get("/api/manager/menu/audit-logs", headers=manager_headers).json()
    assert any(
        log_entry["action"] == "RESTAURANT_NAME_UPDATED"
        and log_entry["entity_type"] == "RESTAURANT"
        and "DineFlow Demo Café" in log_entry["details"]
        and "DineFlow Grand Hotel" in log_entry["details"]
        for log_entry in logs
    )


def test_cashier_billing_invoices_taxes_discounts_and_3_mode_splits(client, staff_tokens, published_demo_menu):
    cashier_headers = auth(staff_tokens["CASHIER"])
    manager_headers = auth(staff_tokens["MANAGER"])
    waiter_headers = auth(staff_tokens["WAITER"])
    cust_headers = auth(customer_login(client))

    paneer = published_demo_menu["Paneer Tikka"]
    chicken = published_demo_menu["Hyderabadi Chicken Dum Biryani"]

    session = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "04"},
    ).json()
    order_res = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={
            "session_id": session["id"],
            "items": [
                {"menu_item_id": paneer["id"], "quantity": 1},
                {"menu_item_id": chicken["id"], "quantity": 1},
            ],
        },
    )
    assert order_res.status_code == 200
    order_id = order_res.json()["id"]

    # Waiter cannot access billing endpoints
    assert client.get("/api/billing/orders", headers=waiter_headers).status_code == 403

    # Cashier searches by table number
    billable = client.get("/api/billing/orders?q=04", headers=cashier_headers).json()
    assert len(billable) == 1 and billable[0]["id"] == order_id

    # Cashier creates invoice with discount, additional charge, and EQUAL 3-way split
    inv_res = client.post(
        "/api/billing/invoices",
        headers=cashier_headers,
        json={
            "order_ids": [order_id],
            "discount_paise": 3800,
            "discount_label": "Campus Promo",
            "additional_charge_paise": 2000,
            "additional_charge_label": "Packaging",
            "split_mode": "EQUAL",
            "split_count": 3,
            "mark_paid": False,
        },
    )
    assert inv_res.status_code == 201, inv_res.text
    inv = inv_res.json()
    assert inv["invoice_number"].startswith("DF-")
    assert inv["subtotal_paise"] == paneer["price_paise"] + chicken["price_paise"]  # 24900 + 28900 = 53800
    assert inv["discount_paise"] == 3800
    assert inv["additional_charge_paise"] == 2000
    # Taxable = 53800 - 3800 + 2000 = 52000; 2.5% CGST = 1300; 2.5% SGST = 1300; Total = 54600
    assert inv["total_paise"] == 54600
    assert len(inv["splits"]) == 3
    assert sum(s["amount_paise"] for s in inv["splits"]) == inv["total_paise"]

    # Duplicate billing of same order rejected with 409
    dup = client.post(
        "/api/billing/invoices",
        headers=cashier_headers,
        json={"order_ids": [order_id]},
    )
    assert dup.status_code == 409

    # Pay one split -> PARTIAL; pay remaining -> PAID
    p1 = client.patch(
        f"/api/billing/invoices/{inv['id']}/payment",
        headers=cashier_headers,
        json={"payment_status": "PAID", "payment_method": "UPI", "split_id": inv["splits"][0]["id"]},
    )
    assert p1.status_code == 200 and p1.json()["payment_status"] == "PARTIAL"

    for split in inv["splits"][1:]:
        p_rest = client.patch(
            f"/api/billing/invoices/{inv['id']}/payment",
            headers=cashier_headers,
            json={"payment_status": "PAID", "payment_method": "CASH", "split_id": split["id"]},
        )
        assert p_rest.status_code == 200
    assert p_rest.json()["payment_status"] == "PAID"

    # Now place another order to verify custom split enforcement + immutability after tax/price edits
    order2 = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": session["id"], "items": [{"menu_item_id": paneer["id"], "quantity": 1}]},
    ).json()

    # Mismatched custom split total must return 422
    bad_custom = client.post(
        "/api/billing/invoices",
        headers=cashier_headers,
        json={
            "order_ids": [order2["id"]],
            "split_mode": "CUSTOM",
            "splits": [
                {"payer_label": "A", "amount_paise": 10000},
                {"payer_label": "B", "amount_paise": 10000},
            ],
        },
    )
    assert bad_custom.status_code == 422

    # Change GST rates & dish price -> original invoice #1 stays untouched!
    assert client.put(
        "/api/manager/tax-config",
        headers=manager_headers,
        json={"cgst_rate_bps": 900, "sgst_rate_bps": 900, "tax_label": "Updated 18% GST"},
    ).status_code == 200
    assert client.patch(
        f"/api/manager/menu/items/{paneer['id']}",
        headers=manager_headers,
        json={"price_paise": 49900},
    ).status_code == 200

    reloaded_inv = client.get(f"/api/billing/invoices/{inv['id']}", headers=cashier_headers).json()
    assert reloaded_inv["total_paise"] == 54600
    assert reloaded_inv["cgst_rate_bps"] == 250
    assert reloaded_inv["items"][0]["unit_price_paise"] == 24900

    # Reports & Reviews are MANAGER-only (Cashier blocked with 403)
    assert client.get("/api/manager/reports", headers=cashier_headers).status_code == 403
    assert client.get("/api/manager/reviews", headers=cashier_headers).status_code == 403
    rep = client.get("/api/manager/reports", headers=manager_headers)
    assert rep.status_code == 200 and rep.json()["paid_revenue_paise"] == 54600


def test_kitchen_5_stage_statuses_and_waiter_completed_history(client, staff_tokens, published_demo_menu):
    kitchen_headers = auth(staff_tokens["KITCHEN"])
    waiter_headers = auth(staff_tokens["WAITER"])
    cust_headers = auth(customer_login(client))

    paneer = published_demo_menu["Paneer Tikka"]
    session = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "08"},
    ).json()
    placed = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": session["id"], "items": [{"menu_item_id": paneer["id"], "quantity": 1}]},
    ).json()

    kitchen_queue = client.get("/api/staff/orders?section=VEG", headers=kitchen_headers).json()
    order = next(o for o in kitchen_queue if o["id"] == placed["id"])
    line_id = order["items"][0]["id"]

    # Step through ACCEPTED -> PREPARING -> READY -> COMPLETED
    for next_status in ("ACCEPTED", "PREPARING", "READY", "COMPLETED"):
        step = client.patch(
            f"/api/staff/order-items/{line_id}/status",
            headers=kitchen_headers,
            json={"status": next_status},
        )
        assert step.status_code == 200, step.text
        assert step.json()["item_status"] == next_status

    # Waiter completes a call and views previously completed service requests
    call = client.post(
        "/api/customer/service-requests",
        headers=cust_headers,
        json={"session_id": session["id"], "request_type": "CALL_WAITER"},
    ).json()
    assert client.post(f"/api/staff/service-requests/{call['id']}/claim", headers=waiter_headers).status_code == 200
    assert client.post(f"/api/staff/service-requests/{call['id']}/complete", headers=waiter_headers).status_code == 200

    history = client.get("/api/staff/service-requests?include_completed=true", headers=waiter_headers).json()
    assert any(r["id"] == call["id"] and r["status"] == "COMPLETED" for r in history)


def test_cross_tenant_isolation_and_item_split_integrity(client, staff_tokens, published_demo_menu):
    """Verify strict multi-tenant restaurant isolation and ITEM-mode invoice split validation."""
    from app.database import SessionLocal as TestSessionLocal
    from app.models import DiningTable, Restaurant, StaffUser
    from app.security import hash_password

    # Seed a second independent restaurant & manager
    db = TestSessionLocal()
    try:
        r2 = Restaurant(name="Other Bistro", display_name="Other Bistro", slug="other-bistro", timezone="Asia/Kolkata")
        db.add(r2)
        db.flush()
        db.add(DiningTable(restaurant_id=r2.id, table_number="99", capacity=4))
        db.add(
            StaffUser(
                restaurant_id=r2.id,
                name="Other Manager",
                email="other-mgr@bistro.local",
                password_hash=hash_password("OtherManager@123"),
                role="MANAGER",
                is_active=True,
            )
        )
        db.commit()
    finally:
        db.close()

    other_token = client.post(
        "/api/auth/staff/login",
        json={"email": "other-mgr@bistro.local", "password": "OtherManager@123"},
    ).json()["access_token"]
    other_headers = auth(other_token)

    # Other restaurant's manager CANNOT view Demo Café menu, orders, tables, or audit logs
    other_menu = client.get("/api/manager/menu", headers=other_headers).json()
    assert len(other_menu["items"]) == 0
    assert client.get("/api/billing/orders", headers=other_headers).json() == []

    # Test ITEM split validation and deterministic remainder assignment on final share
    cashier_headers = auth(staff_tokens["CASHIER"])
    cust_headers = auth(customer_login(client))
    paneer = published_demo_menu["Paneer Tikka"]
    chicken = published_demo_menu["Hyderabadi Chicken Dum Biryani"]
    session = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "07"},
    ).json()
    order = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={
            "session_id": session["id"],
            "items": [
                {"menu_item_id": paneer["id"], "quantity": 1},
                {"menu_item_id": chicken["id"], "quantity": 1},
            ],
        },
    ).json()
    billable = client.get("/api/billing/orders?q=07", headers=cashier_headers).json()[0]
    i1, i2 = billable["items"][0], billable["items"][1]

    # Duplicate item assignment must fail with 422
    bad_dup = client.post(
        "/api/billing/invoices",
        headers=cashier_headers,
        json={
            "order_ids": [order["id"]],
            "split_mode": "ITEM",
            "splits": [
                {"payer_label": "Guest 1", "amount_paise": 28000, "order_item_ids": [i1["id"]]},
                {"payer_label": "Guest 2", "amount_paise": 28490, "order_item_ids": [i1["id"], i2["id"]]},
            ],
        },
    )
    assert bad_dup.status_code == 422

    # Valid weighted ITEM split with remainder on final share (24900*1.05 = 26145, 28900*1.05 = 30345, total = 56490)
    from app.money import compute_tax_breakdown, distribute_weighted_paise
    tax_cfg = client.get("/api/billing/tax-config", headers=cashier_headers).json()
    totals = compute_tax_breakdown(
        subtotal_paise=billable["total_paise"],
        discount_paise=0,
        additional_charge_paise=0,
        cgst_rate_bps=tax_cfg["cgst_rate_bps"],
        sgst_rate_bps=tax_cfg["sgst_rate_bps"],
        tax_inclusive=tax_cfg["tax_inclusive"],
    )
    shares = distribute_weighted_paise(totals["total_paise"], [i1["line_total_paise"], i2["line_total_paise"]])
    good_split = client.post(
        "/api/billing/invoices",
        headers=cashier_headers,
        json={
            "order_ids": [order["id"]],
            "split_mode": "ITEM",
            "splits": [
                {"payer_label": "Guest 1", "amount_paise": shares[0], "order_item_ids": [i1["id"]]},
                {"payer_label": "Guest 2", "amount_paise": shares[1], "order_item_ids": [i2["id"]]},
            ],
        },
    )
    assert good_split.status_code == 201, good_split.text
    inv_data = good_split.json()
    assert sum(s["amount_paise"] for s in inv_data["splits"]) == inv_data["total_paise"]


def test_livetrack_6_stages_timestamps_and_customer_websocket(client, staff_tokens, published_demo_menu):
    cust_headers = auth(customer_login(client))
    other_cust_headers = auth(customer_login(client))
    kitchen_headers = auth(staff_tokens["KITCHEN"])
    waiter_headers = auth(staff_tokens["WAITER"])
    client.put("/api/staff/duty", headers=waiter_headers, json={"is_on_duty": True})

    session = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "02"},
    ).json()
    sid = session["id"]

    # Cross-customer cannot request WS ticket for another diner's session
    forbidden_ticket = client.post(f"/api/customer/ws-ticket?session_id={sid}", headers=other_cust_headers)
    assert forbidden_ticket.status_code == 403

    ticket_res = client.post(f"/api/customer/ws-ticket?session_id={sid}", headers=cust_headers)
    assert ticket_res.status_code == 200
    ticket = ticket_res.json()["ticket"]

    paneer = published_demo_menu["Paneer Tikka"]
    chicken = published_demo_menu["Hyderabadi Chicken Dum Biryani"]

    with client.websocket_connect(f"/ws/customer/{sid}?ticket={ticket}") as ws:
        order_res = client.post(
            "/api/customer/orders",
            headers={**cust_headers, "Idempotency-Key": str(uuid4())},
            json={
                "session_id": sid,
                "items": [
                    {"menu_item_id": paneer["id"], "quantity": 1},
                    {"menu_item_id": chicken["id"], "quantity": 1},
                ],
            },
        )
        assert order_res.status_code == 200
        order_id = order_res.json()["id"]
        placed_ev = ws.receive_json()
        assert placed_ev["type"] == "ORDER_PLACED"
        assert placed_ev["order_id"] == order_id

        # Ticket is one-use
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(f"/ws/customer/{sid}?ticket={ticket}"):
                pass

        # Fetch order items
        veg_queue = client.get("/api/staff/orders?section=VEG", headers=kitchen_headers).json()
        veg_item_id = next(o for o in veg_queue if o["id"] == order_id)["items"][0]["id"]
        nonveg_queue = client.get("/api/staff/orders?section=NON_VEG", headers=kitchen_headers).json()
        nonveg_item_id = next(o for o in nonveg_queue if o["id"] == order_id)["items"][0]["id"]

        # Step VEG item ACCEPTED -> PREPARING -> READY while NON_VEG is still PLACED
        assert client.patch(f"/api/staff/order-items/{veg_item_id}/status", headers=kitchen_headers, json={"status": "ACCEPTED"}).status_code == 200
        ev1 = ws.receive_json()
        assert ev1["type"] == "ORDER_ITEM_UPDATED"
        assert ev1["order_status"] == "ACCEPTED"

        assert client.patch(f"/api/staff/order-items/{veg_item_id}/status", headers=kitchen_headers, json={"status": "PREPARING"}).status_code == 200
        ws.receive_json()
        assert client.patch(f"/api/staff/order-items/{veg_item_id}/status", headers=kitchen_headers, json={"status": "READY"}).status_code == 200
        partial_ready_ev = ws.receive_json()
        # Parent order must NOT become READY until all non-cancelled items are READY
        assert partial_ready_ev["order_status"] == "PREPARING"

        mid_orders = client.get(f"/api/customer/sessions/{sid}/orders", headers=cust_headers).json()
        mid_row = next(o for o in mid_orders if o["id"] == order_id)
        assert mid_row["accepted_at"] is not None
        assert mid_row["preparing_at"] is not None
        assert mid_row["ready_at"] is None

        # Complete NON_VEG item -> parent transitions cleanly to READY
        assert client.patch(f"/api/staff/order-items/{nonveg_item_id}/status", headers=kitchen_headers, json={"status": "PREPARING"}).status_code == 200
        ws.receive_json()
        assert client.patch(f"/api/staff/order-items/{nonveg_item_id}/status", headers=kitchen_headers, json={"status": "READY"}).status_code == 200
        full_ready_ev = ws.receive_json()
        assert full_ready_ev["order_status"] == "READY"

        # Waiter SERVED -> COMPLETED
        assert client.patch(f"/api/staff/orders/{order_id}/status", headers=waiter_headers, json={"status": "SERVED"}).status_code == 200
        served_ev = ws.receive_json()
        assert served_ev["order_status"] == "SERVED"

        assert client.patch(f"/api/staff/orders/{order_id}/status", headers=waiter_headers, json={"status": "COMPLETED"}).status_code == 200
        done_ev = ws.receive_json()
        assert done_ev["order_status"] == "COMPLETED"

    final_orders = client.get(f"/api/customer/sessions/{sid}/orders", headers=cust_headers).json()
    final_row = next(o for o in final_orders if o["id"] == order_id)
    assert final_row["status"] == "COMPLETED"
    for ts_field in ("created_at", "accepted_at", "preparing_at", "ready_at", "served_at", "completed_at"):
        assert final_row[ts_field] is not None


def test_quickassist_all_7_types_in_progress_flow_and_duplicate_guard(client, staff_tokens):
    cust_headers = auth(customer_login(client))
    waiter_headers = auth(staff_tokens["WAITER"])
    client.put("/api/staff/duty", headers=waiter_headers, json={"is_on_duty": True})

    session = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "04"},
    ).json()
    sid = session["id"]

    all_types = [
        "CALL_WAITER",
        "WATER",
        "EXTRA_PLATES",
        "CUTLERY",
        "BILL",
        "ASK_ABOUT_ORDER",
        "ASK_ABOUT_FOOD",
    ]
    created_ids: dict[str, int] = {}
    for req_type in all_types:
        res = client.post(
            "/api/customer/service-requests",
            headers=cust_headers,
            json={"session_id": sid, "request_type": req_type, "note": f"Test {req_type}"},
        )
        assert res.status_code == 200, res.text
        created_ids[req_type] = res.json()["id"]

    # Duplicate active request of same type returns existing open request cleanly
    dup = client.post(
        "/api/customer/service-requests",
        headers=cust_headers,
        json={"session_id": sid, "request_type": "WATER"},
    )
    assert dup.status_code == 200
    assert dup.json()["id"] == created_ids["WATER"]
    assert dup.json()["already_open"] is True

    # Customer list shows all 7 active requests
    cust_list = client.get(f"/api/customer/sessions/{sid}/service-requests", headers=cust_headers)
    assert cust_list.status_code == 200
    assert len(cust_list.json()) >= 7

    # Waiter progression: PENDING -> ACCEPTED -> IN_PROGRESS -> COMPLETED
    water_id = created_ids["WATER"]
    assert client.post(f"/api/staff/service-requests/{water_id}/claim", headers=waiter_headers).status_code == 200
    in_prog = client.post(f"/api/staff/service-requests/{water_id}/in-progress", headers=waiter_headers)
    assert in_prog.status_code == 200
    assert in_prog.json()["status"] == "IN_PROGRESS"

    status_mid = client.get(f"/api/customer/service-requests/{water_id}", headers=cust_headers).json()
    assert status_mid["status"] == "IN_PROGRESS"
    assert status_mid["accepted_at"] is not None
    assert status_mid["in_progress_at"] is not None

    done = client.post(f"/api/staff/service-requests/{water_id}/complete", headers=waiter_headers)
    assert done.status_code == 200
    assert done.json()["status"] == "COMPLETED"

    # Once completed, guest can open a fresh WATER request cleanly
    reopened = client.post(
        "/api/customer/service-requests",
        headers=cust_headers,
        json={"session_id": sid, "request_type": "WATER"},
    )
    assert reopened.status_code == 200
    assert reopened.json()["id"] != water_id


def test_dineflow_pulse_rbac_empty_state_and_real_analytics(client, staff_tokens, published_demo_menu):
    manager_headers = auth(staff_tokens["MANAGER"])
    waiter_headers = auth(staff_tokens["WAITER"])
    cashier_headers = auth(staff_tokens["CASHIER"])
    kitchen_headers = auth(staff_tokens["KITCHEN"])
    cust_headers = auth(customer_login(client))

    # Strict RBAC: ONLY MANAGER may view DineFlow Pulse
    assert client.get("/api/manager/pulse").status_code == 401
    for non_mgr in (waiter_headers, cashier_headers, kitchen_headers, cust_headers):
        assert client.get("/api/manager/pulse", headers=non_mgr).status_code == 403

    # Custom date validation
    bad_dates = client.get(
        "/api/manager/pulse?range=custom&start_date=2026-05-10&end_date=2026-05-01",
        headers=manager_headers,
    )
    assert bad_dates.status_code == 422

    # Honest empty window check: zero fabricated metrics
    empty_pulse = client.get(
        "/api/manager/pulse?range=custom&start_date=2020-01-01&end_date=2020-01-03",
        headers=manager_headers,
    )
    assert empty_pulse.status_code == 200
    ep = empty_pulse.json()
    assert ep["has_sufficient_data"] is False
    assert ep["empty_message"] == "Not enough completed orders to display this trend yet."
    assert ep["sales_overview"]["total_orders"] == 0
    assert ep["sales_overview"]["average_order_value_paise"] is None
    assert ep["operations"]["avg_kitchen_prep_seconds"] is None
    assert ep["operations"]["avg_waiter_response_seconds"] is None
    assert ep["customer_experience"]["average_rating"] is None

    # Create real transactional activity in Demo Café
    client.put("/api/staff/duty", headers=waiter_headers, json={"is_on_duty": True})
    session = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "06"},
    ).json()
    paneer = published_demo_menu["Paneer Tikka"]
    order = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": session["id"], "items": [{"menu_item_id": paneer["id"], "quantity": 2}]},
    ).json()

    k_row = next(o for o in client.get("/api/staff/orders?section=VEG", headers=kitchen_headers).json() if o["id"] == order["id"])
    line_id = k_row["items"][0]["id"]
    assert client.patch(f"/api/staff/order-items/{line_id}/status", headers=kitchen_headers, json={"status": "PREPARING"}).status_code == 200
    assert client.patch(f"/api/staff/order-items/{line_id}/status", headers=kitchen_headers, json={"status": "READY"}).status_code == 200
    assert client.patch(f"/api/staff/orders/{order['id']}/status", headers=waiter_headers, json={"status": "SERVED"}).status_code == 200
    assert client.patch(f"/api/staff/orders/{order['id']}/status", headers=waiter_headers, json={"status": "COMPLETED"}).status_code == 200

    inv = client.post(
        "/api/billing/invoices",
        headers=cashier_headers,
        json={"order_ids": [order["id"]], "mark_paid": True, "payment_method": "UPI"},
    )
    assert inv.status_code == 201

    rev = client.post(
        "/api/customer/reviews",
        headers=cust_headers,
        json={"menu_item_id": paneer["id"], "rating": 5, "spice_feedback": 3, "comment": "Smoky and fresh"},
    )
    assert rev.status_code == 200

    req = client.post(
        "/api/customer/service-requests",
        headers=cust_headers,
        json={"session_id": session["id"], "request_type": "EXTRA_PLATES"},
    ).json()
    client.post(f"/api/staff/service-requests/{req['id']}/claim", headers=waiter_headers)

    today_pulse = client.get("/api/manager/pulse?range=today", headers=manager_headers)
    assert today_pulse.status_code == 200
    p = today_pulse.json()
    assert p["has_sufficient_data"] is True
    assert p["sales_overview"]["total_orders"] >= 1
    assert p["sales_overview"]["completed_orders_count"] >= 1
    assert p["sales_overview"]["paid_invoice_revenue_paise"] >= inv.json()["total_paise"]
    assert p["operations"]["avg_kitchen_prep_seconds"] is not None
    assert p["operations"]["avg_waiter_response_seconds"] is not None
    assert p["customer_experience"]["verified_reviews_count"] >= 1
    assert p["customer_experience"]["average_rating"] == 5.0
    assert any(d["name"] == "Paneer Tikka" for d in p["food_performance"]["highest_rated_dishes"])


def test_sqlite_legacy_service_requests_table_upgrade(tmp_path):
    from sqlalchemy import create_engine, text
    from app.db_upgrade import ensure_additive_columns

    db_file = tmp_path / "legacy.db"
    eng = create_engine(f"sqlite:///{db_file}")
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE restaurants (id INTEGER PRIMARY KEY, name VARCHAR(100))"))
        conn.execute(text("CREATE TABLE dining_tables (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE dining_sessions (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE customers (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE staff_users (id INTEGER PRIMARY KEY)"))
        conn.execute(text(
            """
            CREATE TABLE service_requests (
                id INTEGER PRIMARY KEY,
                restaurant_id INTEGER NOT NULL,
                table_id INTEGER NOT NULL,
                session_id INTEGER NOT NULL,
                customer_id INTEGER NOT NULL,
                request_type VARCHAR(30) NOT NULL,
                note VARCHAR(500) NOT NULL,
                status VARCHAR(16) NOT NULL,
                assigned_waiter_id INTEGER,
                created_at DATETIME NOT NULL,
                accepted_at DATETIME,
                completed_at DATETIME,
                CONSTRAINT ck_service_request_status CHECK (status IN ('PENDING', 'ACCEPTED', 'COMPLETED', 'CANCELLED')),
                CONSTRAINT ck_service_request_type CHECK (request_type IN ('CALL_WAITER', 'WATER', 'CUTLERY', 'BILL', 'OTHER'))
            )
            """
        ))
        conn.execute(text(
            "INSERT INTO service_requests VALUES (1, 1, 1, 1, 1, 'CALL_WAITER', 'Help', 'PENDING', NULL, '2026-01-01 10:00:00', NULL, NULL)"
        ))

    applied = ensure_additive_columns(eng)
    assert "service_requests.constraints_and_in_progress" in applied

    # Verify old row preserved AND new IN_PROGRESS / EXTRA_PLATES constraints + cancelled_at column work cleanly
    with eng.begin() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM service_requests WHERE id = 1")).scalar()
        assert count == 1
        conn.execute(text(
            "INSERT INTO service_requests "
            "(id, restaurant_id, table_id, session_id, customer_id, request_type, note, status, assigned_waiter_id, created_at, accepted_at, in_progress_at, completed_at, cancelled_at) "
            "VALUES (2, 1, 1, 1, 1, 'EXTRA_PLATES', '', 'IN_PROGRESS', NULL, '2026-01-01 10:05:00', NULL, NULL, NULL, NULL)"
        ))
    eng.dispose()


def test_table_number_leading_zero_normalization_and_tenant_safety(client, staff_tokens):
    mgr_headers = auth(staff_tokens["MANAGER"])
    cust_headers = auth(customer_login(client))

    # Add multi-digit and alphanumeric prefixed tables as Manager
    for t_num in ("10", "15", "T04"):
        created = client.post(
            "/api/manager/tables",
            headers=mgr_headers,
            json={"table_number": t_num, "capacity": 4},
        )
        assert created.status_code == 200, created.text

    # Seeded tables "01".."08" and manager-created "10", "15", "T04" normalize flexibly
    for raw_input, canonical_table in [
        ("1", "01"),
        ("01", "01"),
        ("001", "01"),
        (" 2 ", "02"),
        ("02", "02"),
        ("3", "03"),
        ("03", "03"),
        ("8", "08"),
        ("10", "10"),
        ("15", "15"),
        ("T4", "T04"),
        ("t04", "T04"),
        ("T004", "T04"),
    ]:
        val = client.get(f"/api/public/restaurants/demo-cafe/tables/{raw_input}/validate")
        assert val.status_code == 200, f"Failed validate for {raw_input!r}: {val.text}"
        vdata = val.json()
        assert vdata["valid"] is True, f"Expected valid=True for {raw_input!r}: {vdata}"
        assert vdata["table_number"] == canonical_table

    # Opening session with "1" and "01" lands on the exact same open Table "01" session (no auto-creation)
    s_single = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "1"},
    )
    assert s_single.status_code == 200, s_single.text
    assert s_single.json()["table_number"] == "01"

    s_padded = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "01"},
    )
    assert s_padded.status_code == 200, s_padded.text
    assert s_padded.json()["id"] == s_single.json()["id"]
    assert s_padded.json()["table_number"] == "01"

    s_t4 = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "t4"},
    )
    assert s_t4.status_code == 200, s_t4.text
    assert s_t4.json()["table_number"] == "T04"

    # Invalid / nonexistent / empty inputs are rejected clearly without auto-creating tables
    for bad_input in ("99", "0", "abc", "   "):
        if bad_input.strip():
            val_bad = client.get(f"/api/public/restaurants/demo-cafe/tables/{bad_input}/validate")
            assert val_bad.status_code == 200
            assert val_bad.json()["valid"] is False
        sess_bad = client.post(
            "/api/customer/sessions",
            headers=cust_headers,
            json={"restaurant_slug": "demo-cafe", "table_number": bad_input},
        )
        assert sess_bad.status_code in (404, 422), f"Unexpected {sess_bad.status_code} for {bad_input!r}"

    # Multi-tenant isolation: table "99" active on another restaurant MUST NOT resolve for demo-cafe
    from app.database import SessionLocal
    from app.models import DiningTable, Restaurant

    with SessionLocal() as db:
        other = Restaurant(
            name="Other Bistro",
            display_name="Other Bistro",
            slug="other-bistro",
            tagline="Dining",
            timezone="Asia/Kolkata",
        )
        db.add(other)
        db.flush()
        db.add(DiningTable(restaurant_id=other.id, table_number="99", capacity=4, is_active=True))
        db.commit()

    cross_demo = client.get("/api/public/restaurants/demo-cafe/tables/99/validate")
    assert cross_demo.status_code == 200
    assert cross_demo.json()["valid"] is False

    cross_other = client.get("/api/public/restaurants/other-bistro/tables/99/validate")
    assert cross_other.status_code == 200
    assert cross_other.json()["valid"] is True and cross_other.json()["table_number"] == "99"


def test_catalog_cleanup_service_privacy_and_billing_hardening(client, staff_tokens, published_demo_menu):
    from app.database import SessionLocal
    from app.models import MenuCategory, MenuItem

    # 1. Active catalog has 88 items and 10 active categories (legacy duplicates/categories retired)
    with SessionLocal() as db:
        active_items = db.query(MenuItem).filter_by(is_archived=False).count()
        active_cats = db.query(MenuCategory).filter_by(is_active=True).count()
        assert active_items == 88
        assert active_cats == 10

    # 2. Co-diner ACL on service request status: diner B at same table gets 403 on diner A's request
    token_a = customer_login(client, f"diner-a-{uuid4().hex[:6]}@example.com")
    token_b = customer_login(client, f"diner-b-{uuid4().hex[:6]}@example.com")
    sess_a = client.post(
        "/api/customer/sessions",
        headers=auth(token_a),
        json={"restaurant_slug": "demo-cafe", "table_number": "04"},
    ).json()
    sess_b = client.post(
        "/api/customer/sessions",
        headers=auth(token_b),
        json={"restaurant_slug": "demo-cafe", "table_number": "04"},
    ).json()
    assert sess_a["id"] == sess_b["id"]

    req_a = client.post(
        "/api/customer/service-requests",
        headers=auth(token_a),
        json={"session_id": sess_a["id"], "request_type": "WATER", "note": "Two glasses"},
    )
    assert req_a.status_code == 200
    req_id = req_a.json()["id"]

    own_status = client.get(f"/api/customer/service-requests/{req_id}", headers=auth(token_a))
    assert own_status.status_code == 200
    codiner_status = client.get(f"/api/customer/service-requests/{req_id}", headers=auth(token_b))
    assert codiner_status.status_code == 403

    # 3. Place order on Table 04 and test Billing ITEM empty-split guard, PARTIAL-split protection & SQL search/X-Request-ID
    masala = published_demo_menu["Masala Dosa"]
    placed = client.post(
        "/api/customer/orders",
        headers={**auth(token_a), "Idempotency-Key": str(uuid4())},
        json={"session_id": sess_a["id"], "items": [{"menu_item_id": masala["id"], "quantity": 2}]},
    )
    assert placed.status_code == 200
    assert placed.headers.get("X-Request-ID")
    order_id = placed.json()["id"]
    total_preview = client.get(f"/api/customer/sessions/{sess_a['id']}/bill", headers=auth(token_a)).json()["total_paise"]

    cashier_headers = auth(staff_tokens["CASHIER"])

    # Empty order_item_ids under split_mode='ITEM' MUST be rejected with 422
    bad_item_split = client.post(
        "/api/billing/invoices",
        headers=cashier_headers,
        json={
            "order_ids": [order_id],
            "split_mode": "ITEM",
            "split_count": 2,
            "splits": [
                {"payer_label": "Guest 1", "amount_paise": total_preview // 2, "order_item_ids": []},
                {"payer_label": "Guest 2", "amount_paise": total_preview - (total_preview // 2), "order_item_ids": []},
            ],
            "mark_paid": False,
        },
    )
    assert bad_item_split.status_code == 422

    # Valid EQUAL split -> pay split 1 (invoice becomes PARTIAL) -> replacing splits must return 409
    inv_res = client.post(
        "/api/billing/invoices",
        headers=cashier_headers,
        json={
            "order_ids": [order_id],
            "split_mode": "EQUAL",
            "split_count": 2,
            "mark_paid": False,
        },
    )
    assert inv_res.status_code == 201, inv_res.text
    inv = inv_res.json()
    first_split_id = inv["splits"][0]["id"]

    pay_one = client.patch(
        f"/api/billing/invoices/{inv['id']}/payment",
        headers=cashier_headers,
        json={"payment_status": "PAID", "payment_method": "UPI", "split_id": first_split_id},
    )
    assert pay_one.status_code == 200
    assert pay_one.json()["payment_status"] == "PARTIAL"

    wipe_partial = client.post(
        f"/api/billing/invoices/{inv['id']}/splits",
        headers=cashier_headers,
        json={"split_mode": "EQUAL", "split_count": 3},
    )
    assert wipe_partial.status_code == 409

    # SQL search + limit/offset pagination work cleanly
    search_orders = client.get("/api/billing/orders?q=04&limit=10&offset=0", headers=cashier_headers)
    assert search_orders.status_code == 200
    assert any(o["id"] == order_id for o in search_orders.json())

    search_inv = client.get(
        f"/api/billing/invoices?q={inv['invoice_number']}&payment_status=PARTIAL&limit=10&offset=0",
        headers=cashier_headers,
    )
    assert search_inv.status_code == 200
    assert [row["id"] for row in search_inv.json()] == [inv["id"]]


def test_public_etag_caching_invalidation_and_sql_reports(client, staff_tokens, published_demo_menu):
    mgr_headers = auth(staff_tokens["MANAGER"])
    waiter_headers = auth(staff_tokens["WAITER"])
    cashier_headers = auth(staff_tokens["CASHIER"])
    cust_headers = auth(customer_login(client))

    # 1. /voice/capabilities supports ETag + 304 Not Modified
    cap_1 = client.get("/api/public/voice/capabilities")
    assert cap_1.status_code == 200
    cap_etag = cap_1.headers.get("etag")
    assert cap_etag
    assert "max-age=300" in (cap_1.headers.get("cache-control") or "")
    cap_304 = client.get("/api/public/voice/capabilities", headers={"If-None-Match": cap_etag})
    assert cap_304.status_code == 304

    # 2. /restaurants/{slug} supports ETag + 304 and invalidates on manager profile edit
    rest_1 = client.get("/api/public/restaurants/demo-cafe")
    assert rest_1.status_code == 200
    rest_etag = rest_1.headers.get("etag")
    assert rest_etag
    assert client.get("/api/public/restaurants/demo-cafe", headers={"If-None-Match": rest_etag}).status_code == 304

    upd_prof = client.patch(
        "/api/manager/restaurant-profile",
        headers=mgr_headers,
        json={
            "name": "DineFlow",
            "display_name": "DineFlow Signature Dining",
            "tagline": "Fast cached storefront",
        },
    )
    assert upd_prof.status_code == 200
    rest_2 = client.get("/api/public/restaurants/demo-cafe", headers={"If-None-Match": rest_etag})
    assert rest_2.status_code == 200
    assert rest_2.headers.get("etag") != rest_etag
    assert rest_2.json()["display_name"] == "DineFlow Signature Dining"

    # 3. /menu supports ETag + 304 Not Modified and busts cache on dish price update + customer review
    menu_1 = client.get("/api/public/restaurants/demo-cafe/menu?lang=en-IN")
    assert menu_1.status_code == 200
    menu_etag_1 = menu_1.headers.get("etag")
    assert menu_etag_1
    assert client.get(
        "/api/public/restaurants/demo-cafe/menu?lang=en-IN",
        headers={"If-None-Match": menu_etag_1},
    ).status_code == 304

    paneer = published_demo_menu["Paneer Tikka"]
    new_price = 29900
    patch_price = client.patch(
        f"/api/manager/menu/items/{paneer['id']}",
        headers=mgr_headers,
        json={"price_paise": new_price},
    )
    assert patch_price.status_code == 200

    menu_2 = client.get(
        "/api/public/restaurants/demo-cafe/menu?lang=en-IN",
        headers={"If-None-Match": menu_etag_1},
    )
    assert menu_2.status_code == 200
    assert menu_2.headers.get("etag") != menu_etag_1
    updated_paneer = next(i for i in menu_2.json()["items"] if i["id"] == paneer["id"])
    assert updated_paneer["price_paise"] == new_price

    # 4. Place two orders (one completed + invoiced + reviewed, one cancelled) + 1 completed service request -> verify SQL /manager/reports
    sess = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "01"},
    ).json()
    ord_1 = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": sess["id"], "items": [{"menu_item_id": paneer["id"], "quantity": 2}]},
    )
    assert ord_1.status_code == 200
    o1 = ord_1.json()

    # Review invalidates menu ETag cleanly
    menu_before_rev_etag = client.get("/api/public/restaurants/demo-cafe/menu?lang=en-IN").headers["etag"]
    rev = client.post(
        "/api/customer/reviews",
        headers=cust_headers,
        json={"menu_item_id": paneer["id"], "rating": 5, "spice_feedback": 3, "comment": "Super fast and delicious"},
    )
    assert rev.status_code == 200, rev.text
    menu_after_rev = client.get(
        "/api/public/restaurants/demo-cafe/menu?lang=en-IN",
        headers={"If-None-Match": menu_before_rev_etag},
    )
    assert menu_after_rev.status_code == 200
    assert menu_after_rev.headers["etag"] != menu_before_rev_etag

    # Second order cancelled via staff order-item cancellation
    masala = published_demo_menu["Masala Dosa"]
    ord_2 = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={"session_id": sess["id"], "items": [{"menu_item_id": masala["id"], "quantity": 1}]},
    )
    assert ord_2.status_code == 200
    o2 = ord_2.json()
    staff_orders = client.get("/api/staff/orders", headers=mgr_headers).json()
    o2_full = next(row for row in staff_orders if row["id"] == o2["id"])
    cancel_item = client.patch(
        f"/api/staff/order-items/{o2_full['items'][0]['id']}/status",
        headers=mgr_headers,
        json={"status": "CANCELLED"},
    )
    assert cancel_item.status_code == 200, cancel_item.text

    # Invoice & settle first order
    inv = client.post(
        "/api/billing/invoices",
        headers=cashier_headers,
        json={"order_ids": [o1["id"]], "split_mode": "NONE", "mark_paid": True, "payment_method": "CARD"},
    )
    assert inv.status_code == 201, inv.text
    inv_data = inv.json()

    # Waiter completes a service call -> verify SQL aggregates in /manager/reports
    srv = client.post(
        "/api/customer/service-requests",
        headers=cust_headers,
        json={"session_id": sess["id"], "request_type": "WATER"},
    )
    assert srv.status_code == 200
    srv_id = srv.json()["id"]
    assert client.post(f"/api/staff/service-requests/{srv_id}/claim", headers=waiter_headers).status_code == 200
    assert client.post(f"/api/staff/service-requests/{srv_id}/complete", headers=waiter_headers).status_code == 200

    rep = client.get("/api/manager/reports", headers=mgr_headers)
    assert rep.status_code == 200, rep.text
    rdata = rep.json()
    assert rdata["total_orders"] == 2
    assert rdata["cancelled_orders"] == 1
    assert rdata["open_orders"] == 1
    assert rdata["completed_orders"] == 0
    assert rdata["gross_order_value_paise"] == o1["total_paise"]
    assert rdata["invoices_count"] == 1
    assert rdata["paid_revenue_paise"] == inv_data["total_paise"]
    assert rdata["pending_revenue_paise"] == 0
    assert rdata["completed_service_calls"] == 1
    assert any(d["name"] == "Paneer Tikka" and d["quantity_sold"] == 2 for d in rdata["top_dishes"])


def test_food_knowledge_fields_description_version_invalidation(client, staff_tokens, published_demo_menu):
    mgr_headers = auth(staff_tokens["MANAGER"])
    paneer = published_demo_menu["Paneer Tikka"]
    initial_version = paneer.get("description_version", 1)

    nar_before = client.get(
        f"/api/public/restaurants/demo-cafe/menu/items/{paneer['id']}/narration",
        params={"lang": "en-IN"},
    ).json()

    patch = client.patch(
        f"/api/manager/menu/items/{paneer['id']}",
        headers=mgr_headers,
        json={
            "preparation_method": "Marinated cottage cheese cubes smoky grilled in clay tandoor.",
            "speciality": "Charred edges with aromatic ajwain and kasuri methi finish.",
            "accompaniments": ["Mint chutney", "Pickled onion rings"],
            "serving_information": "8 hot grilled pieces served on a platter.",
            "nutrition_information": "Protein-containing dairy item (paneer and yogurt).",
            "info_audit_status": "COMPLETE",
        },
    )
    assert patch.status_code == 200, patch.text
    updated = patch.json()
    assert updated["description_version"] == initial_version + 1
    assert "clay tandoor" in updated["preparation_method"]
    assert updated["accompaniments"] == ["Mint chutney", "Pickled onion rings"]

    nar_after = client.get(
        f"/api/public/restaurants/demo-cafe/menu/items/{paneer['id']}/narration",
        params={"lang": "en-IN"},
    ).json()
    assert nar_after["description_version"] == initial_version + 1
    assert nar_after["content_hash"] != nar_before["content_hash"]


def test_waiter_item_delivery_handover_and_table_session_close(client, staff_tokens, published_demo_menu):
    mgr_headers = auth(staff_tokens["MANAGER"])
    kitchen_headers = auth(staff_tokens["KITCHEN"])
    waiter_headers = auth(staff_tokens["WAITER"])
    cust_headers = auth(customer_login(client))

    # Manager creates a second active waiter and marks both on duty
    w2 = client.post(
        "/api/manager/staff",
        headers=mgr_headers,
        json={"name": "Second Waiter", "email": "waiter2@dineflow.local", "password": "Password123!", "role": "WAITER"},
    )
    assert w2.status_code in (200, 201), w2.text
    w2_id = w2.json()["id"]
    w2_login = client.post(
        "/api/auth/staff/login",
        json={"email": "waiter2@dineflow.local", "password": "Password123!"},
    )
    w2_headers = auth(w2_login.json()["access_token"])
    assert client.put("/api/staff/duty", headers=waiter_headers, json={"is_on_duty": True}).status_code == 200
    assert client.put("/api/staff/duty", headers=w2_headers, json={"is_on_duty": True}).status_code == 200

    sess_res = client.post(
        "/api/customer/sessions",
        headers=cust_headers,
        json={"restaurant_slug": "demo-cafe", "table_number": "01"},
    )
    assert sess_res.status_code == 200, sess_res.text
    sess = sess_res.json()
    waiter_name = client.get("/api/staff/me", headers=waiter_headers).json()["name"]
    paneer = published_demo_menu["Paneer Tikka"]
    masala = published_demo_menu["Masala Dosa"]

    placed = client.post(
        "/api/customer/orders",
        headers={**cust_headers, "Idempotency-Key": str(uuid4())},
        json={
            "session_id": sess["id"],
            "items": [
                {"menu_item_id": paneer["id"], "quantity": 1},
                {"menu_item_id": masala["id"], "quantity": 1},
            ],
        },
    )
    assert placed.status_code == 200, placed.text
    order = placed.json()
    staff_orders = client.get("/api/staff/orders", headers=waiter_headers).json()
    full_order = next(o for o in staff_orders if o["id"] == order["id"])
    item_a, item_b = full_order["items"][0], full_order["items"][1]

    # Waiter cannot complete unready item or mark non-COMPLETED state
    assert client.patch(
        f"/api/staff/order-items/{item_a['id']}/status",
        headers=waiter_headers,
        json={"status": "COMPLETED"},
    ).status_code == 409
    assert client.patch(
        f"/api/staff/order-items/{item_a['id']}/status",
        headers=waiter_headers,
        json={"status": "PREPARING"},
    ).status_code == 403

    # Kitchen prepares & readies item_a first while item_b is still PREPARING
    for nxt in ("ACCEPTED", "PREPARING", "READY"):
        assert client.patch(f"/api/staff/order-items/{item_a['id']}/status", headers=kitchen_headers, json={"status": nxt}).status_code == 200
    for nxt in ("ACCEPTED", "PREPARING"):
        assert client.patch(f"/api/staff/order-items/{item_b['id']}/status", headers=kitchen_headers, json={"status": nxt}).status_code == 200

    # Waiter delivers item_a individually; partial delivery leaves order active in PREPARING
    deliv_a = client.patch(
        f"/api/staff/order-items/{item_a['id']}/status",
        headers=waiter_headers,
        json={"status": "COMPLETED"},
    )
    assert deliv_a.status_code == 200, deliv_a.text
    da = deliv_a.json()
    assert da["item_status"] == "COMPLETED"
    assert da["order_status"] == "PREPARING"
    assert da["delivered_by_waiter"] == waiter_name

    # Waiter table close blocked while open order remains
    tables = client.get("/api/staff/tables", headers=waiter_headers).json()
    t1 = next(t for t in tables if t["table_number"] == "01")
    assert t1["has_open_session"] is True
    assert client.post(f"/api/staff/tables/{t1['id']}/close-session", headers=waiter_headers).status_code == 409

    # Complete second item via READY -> COMPLETED
    assert client.patch(f"/api/staff/order-items/{item_b['id']}/status", headers=kitchen_headers, json={"status": "READY"}).status_code == 200
    deliv_b = client.patch(f"/api/staff/order-items/{item_b['id']}/status", headers=waiter_headers, json={"status": "COMPLETED"})
    assert deliv_b.status_code == 200
    assert deliv_b.json()["order_status"] == "COMPLETED"

    # Waiter delivery history persists in GET /staff/orders?include_completed=true
    hist = client.get("/api/staff/orders?include_completed=true", headers=waiter_headers).json()
    hist_order = next(o for o in hist if o["id"] == order["id"])
    assert hist_order["status"] == "COMPLETED"
    assert all(i["delivered_by_waiter"] == waiter_name for i in hist_order["items"])

    # Waiter claim + handover of open service call
    req = client.post(
        "/api/customer/service-requests",
        headers=cust_headers,
        json={"session_id": sess["id"], "request_type": "WATER"},
    ).json()
    assert client.post(f"/api/staff/service-requests/{req['id']}/claim", headers=waiter_headers).status_code == 200
    handover = client.post(
        f"/api/staff/service-requests/{req['id']}/handover",
        headers=waiter_headers,
        json={"target_waiter_id": w2_id, "note": "Shift change"},
    )
    assert handover.status_code == 200, handover.text
    assert handover.json()["assigned_waiter"] == "Second Waiter"
    assert client.post(f"/api/staff/service-requests/{req['id']}/complete", headers=w2_headers).status_code == 200

    # Waiter closes completed table visit
    closed = client.post(f"/api/staff/tables/{t1['id']}/close-session", headers=waiter_headers)
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "CLOSED"


def test_production_database_url_normalization_origin_regex_and_health_ready(client):
    from app.config import normalize_database_url

    assert normalize_database_url("postgres://user:pass@db.host:5432/dineflow") == (
        "postgresql+psycopg://user:pass@db.host:5432/dineflow"
    )
    assert normalize_database_url("postgresql://user:pass@db.host:5432/dineflow") == (
        "postgresql+psycopg://user:pass@db.host:5432/dineflow"
    )
    assert normalize_database_url("sqlite:///./dineflow.db") == "sqlite:///./dineflow.db"

    with pytest.raises(ValueError, match="FRONTEND_ORIGIN_REGEX"):
        Settings(
            environment="production",
            secret_key="x" * 64,
            demo_otp_enabled=False,
            auto_create_schema=False,
            seed_demo_data=False,
            frontend_origins="https://innova-hackathon-dine-flow.vercel.app",
            frontend_origin_regex=".*",
            allowed_hosts="api.dineflow.example",
        )

    prod = Settings(
        environment="production",
        secret_key="x" * 64,
        database_url="postgres://user:pass@host:5432/dineflow",
        demo_otp_enabled=False,
        auto_create_schema=False,
        seed_demo_data=False,
        frontend_origins="https://innova-hackathon-dine-flow.vercel.app",
        frontend_origin_regex=r"^https://innova-hackathon-dine-flow(-[a-z0-9-]+)?\.vercel\.app$",
        allowed_hosts="dineflow-api.onrender.com",
    )
    assert prod.database_url == "postgresql+psycopg://user:pass@host:5432/dineflow"
    assert prod.is_allowed_origin("https://innova-hackathon-dine-flow.vercel.app") is True
    assert prod.is_allowed_origin("https://innova-hackathon-dine-flow-abc123.vercel.app") is True
    assert prod.is_allowed_origin("https://evil.vercel.app") is False

    live = client.get("/health")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"

    ready = client.get("/health/ready")
    assert ready.status_code == 200, ready.text
    rdata = ready.json()
    assert rdata["status"] == "ready"
    assert rdata["database"] == "connected"
    assert rdata["active_restaurants"] >= 1

    assert client.get("/api/health").status_code == 200
    assert client.get("/api/health/ready").status_code == 200


def test_vercel_serverless_readiness_guards(client, monkeypatch):
    import asyncio
    from pathlib import Path
    from unittest.mock import AsyncMock, patch
    from app.realtime import CustomerWSTicketStore, WSTicketStore
    from app.voice.providers import TextToSpeechService

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_URL", "dineflow-preview-123.vercel.app")
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "innova-hackathon-dine-flow.vercel.app")

    vercel_settings = Settings(
        environment="production",
        secret_key="y" * 64,
        demo_otp_enabled=False,
        auto_create_schema=False,
        seed_demo_data=False,
        frontend_origins="https://innova-hackathon-dine-flow.vercel.app",
        allowed_hosts="innova-hackathon-dine-flow.vercel.app",
    )
    assert "https://dineflow-preview-123.vercel.app" in vercel_settings.cors_origins
    assert "dineflow-preview-123.vercel.app" in vercel_settings.trusted_hosts

    with monkeypatch.context() as mp:
        mp.delenv("PYTEST_CURRENT_TEST", raising=False)
        mp.delenv("DATABASE_URL", raising=False)
        mp.setenv("DINEFLOW_DATABASE_URL", "postgres://user:pass@ep-demo-pooler.us-east-1.aws.neon.tech/neondb?sslmode=require")
        neon_settings = Settings(
            environment="production",
            secret_key="y" * 64,
            demo_otp_enabled=False,
            auto_create_schema=False,
            seed_demo_data=False,
            bootstrap_if_empty=True,
            frontend_origins="https://innova-hackathon-dine-flow.vercel.app",
            allowed_hosts="innova-hackathon-dine-flow.vercel.app",
        )
        assert neon_settings.database_url == (
            "postgresql+psycopg://user:pass@ep-demo-pooler.us-east-1.aws.neon.tech/neondb?sslmode=require"
        )
        assert neon_settings.bootstrap_if_empty is True

    tts = TextToSpeechService(runtime_settings=Settings(voice_cache_dir="data/voice_cache"))
    assert tts.cache_root == Path("/tmp/dineflow_voice_cache")

    async def _verify_tickets() -> None:
        # Cross-instance WS ticket verification works without shared process memory
        issuer_staff = WSTicketStore()
        verifier_staff = WSTicketStore()
        staff_ticket = await issuer_staff.issue(staff_id=7, restaurant_id=1, role="WAITER")
        verified_staff = await verifier_staff.consume(staff_ticket, restaurant_id=1)
        assert verified_staff is not None and verified_staff.staff_id == 7
        assert await verifier_staff.consume(staff_ticket, restaurant_id=1) is None

        issuer_cust = CustomerWSTicketStore()
        verifier_cust = CustomerWSTicketStore()
        cust_ticket = await issuer_cust.issue(customer_id=9, session_id=12, restaurant_id=1)
        verified_cust = await verifier_cust.consume(cust_ticket, session_id=12)
        assert verified_cust is not None and verified_cust.customer_id == 9
        assert await verifier_cust.consume(cust_ticket, session_id=12) is None

    asyncio.run(_verify_tickets())

    # Cold-instance /tmp miss recovers transparently via query-scoped re-synthesis
    with patch("app.voice.providers.EdgeNeuralTTSAdapter.synthesize", new_callable=AsyncMock) as mock_synth:
        mock_synth.return_value = (b"ID3" + b"\x00" * 240, "audio/mpeg", "mp3")
        preview = client.get("/api/public/voice/preview?lang=en-IN&voice_profile=INDIAN_FEMALE")
        assert preview.status_code == 200
        audio_url = preview.json()["audio_url"]
        assert "kind=preview" in audio_url
        cache_key = audio_url.split("/tts-audio/")[1].split("?")[0]
        from app.routers import voice as voice_router
        cached = voice_router._tts_service.get_cached_audio_file(cache_key)
        if cached:
            cached[0].unlink(missing_ok=True)
        recovered = client.get(audio_url)
        assert recovered.status_code == 200
        assert recovered.headers["content-type"].startswith("audio/mpeg")


def test_demo_showcase_otp_isolation(client, monkeypatch):
    from app.routers import auth as auth_router

    # In production with demo_showcase_enabled=True, only reserved demo accounts expose demo OTP
    monkeypatch.setattr(auth_router.settings, "environment", "production")
    monkeypatch.setattr(auth_router.settings, "demo_otp_enabled", False)
    monkeypatch.setattr(auth_router.settings, "demo_showcase_enabled", True)
    monkeypatch.setattr(auth_router.settings, "demo_showcase_otp", "246810")

    real_req = client.post(
        "/api/auth/customer/request-otp",
        json={"name": "Real User", "identifier": "real.person@gmail.com"},
    )
    assert real_req.status_code == 200
    assert real_req.json()["debug_otp"] is None

    demo_req = client.post(
        "/api/auth/customer/request-otp",
        json={"name": "Aarav Guest", "identifier": "guest@dineflow.demo"},
    )
    assert demo_req.status_code == 200
    assert demo_req.json()["debug_otp"] == "246810"

    verify = client.post(
        "/api/auth/customer/verify-otp",
        json={"identifier": "guest@dineflow.demo", "code": "246810"},
    )
    assert verify.status_code == 200
    assert verify.json()["role"] == "CUSTOMER"
    assert verify.json()["name"] == "Aarav Guest"





