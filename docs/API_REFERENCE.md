# DineFlow API reference — prototype 0.2

Base URL: `http://localhost:8000/api`

All protected routes use `Authorization: Bearer <access_token>`. API responses are JSON. Error responses use FastAPI's standard `detail` field.

## Public

- `GET /public/restaurants/{slug}` — restaurant identity and branding.
- `GET /public/restaurants/{slug}/tables/{table_number}/validate` — validates a table under the selected restaurant (case-insensitive after normalization).
- `GET /public/restaurants/{slug}/menu?food_type=VEG|NON_VEG` — active categories and available dishes.

## Authentication

- `POST /auth/customer/request-otp` — body `{ name, identifier }`; returns a local-only `debug_otp` in development when `DEMO_OTP_ENABLED=true`.
- `POST /auth/customer/verify-otp` — body `{ identifier, code }`; returns a short-lived customer access JWT.
- `POST /auth/staff/login` — body `{ email, password }`; returns a short-lived role-scoped staff access JWT.
- `POST /auth/staff/ws-ticket` — authenticated staff endpoint; returns a short-lived, single-use WebSocket ticket. Reusable JWTs must not be included in WebSocket URLs.

## Customer (Bearer customer JWT)

- `POST /customer/sessions` — body `{ restaurant_slug, table_number }`; opens or joins the active table session and adds the customer as a participant.
- `POST /customer/orders` — body `{ session_id, items: [{ menu_item_id, quantity, note }], customer_note }`. Send an `Idempotency-Key` header (8–64 safe characters). Repeating the same key and same request returns the original order. Reusing the key with a different payload returns `409`.
- `GET /customer/sessions/{session_id}/orders` — customer-participant-only list of orders and per-item kitchen statuses for the dining session.
- `POST /customer/service-requests` — body `{ session_id, request_type: CALL_WAITER|WATER|CUTLERY|BILL|OTHER, note }`; active duplicate requests by the same customer/session/type are reused.
- `GET /customer/service-requests/{id}` — customer-participant-only status lookup.

## Staff

- `GET /staff/me` — current staff identity and role.
- `PUT /staff/duty` — waiter sets `{ is_on_duty }`.
- `GET /staff/service-requests` — waiter sees pending requests while on duty plus requests assigned to them; manager sees active requests.
- `POST /staff/service-requests/{id}/claim` — active on-duty waiter atomically claims a pending request. First successful database update wins.
- `POST /staff/service-requests/{id}/complete` — assigned waiter completes an accepted request, or manager resolves open (`PENDING`/`ACCEPTED`) requests including fallback alerts.
- `GET /staff/orders` — waiter/manager order overview.
- `GET /staff/orders?section=VEG|NON_VEG` — kitchen must select one section; only the selected food type is returned.
- `PATCH /staff/order-items/{id}/status` — kitchen transitions an item through `PLACED` → `PREPARING` → `READY`; manager can cancel unready items (recalculating `order.total_paise`).
- `PATCH /staff/orders/{id}/status` — waiter/manager marks an order served only when its items are ready or cancelled and at least one item is ready.

## Manager

- `GET /manager/overview` — counts for tables, open orders, active service requests and on-duty waiters.
- `GET /manager/tables`, `POST /manager/tables`, `PATCH /manager/tables/{id}` — table administration.
- `POST /manager/tables/{table_id}/close-session` — closes an active session only after open orders and active waiter requests are resolved.
- `GET /manager/staff`, `POST /manager/staff`, `PATCH /manager/staff/{id}/active`, `PATCH /manager/staff/{id}/duty` — staff provisioning, activation, and waiter duty controls.
- `GET /manager/menu`, `POST /manager/menu/categories`, `POST /manager/menu/items`, `PATCH /manager/menu/items/{id}/availability` — menu basics.

## WebSocket

1. An authenticated staff client calls `POST /auth/staff/ws-ticket`.
2. It connects to `ws://localhost:8000/ws/staff/{restaurant_id}?ticket={one_time_ticket}`.
3. The ticket is single-use and expires after 30 seconds. Staff status and restaurant/role assignment are rechecked at connection time.

Events include `WAITER_CALL`, `WAITER_REQUEST_CLAIMED`, `ORDER_PLACED` and `ORDER_ITEM_UPDATED`. Persisted REST resources remain the source of truth. The browser also polls as a fallback if live delivery is unavailable.

## Not yet in API 0.2

Invoice generation, configured GST calculations, split-bill allocation, payment provider calls, verified customer reviews and manager staff-account creation are planned milestones, not implemented endpoints.


## v0.3 additions

### Customer bill preview

`GET /api/customer/sessions/{session_id}/bill` — customer session participant only. Returns the open table session's non-cancelled order lines, subtotal, configured CGST/SGST, total, table number and a flag indicating whether the tax label is demo-only. This is a preview, not a legally issued tax invoice or payment settlement.

### Customer dish reviews

`GET /api/public/restaurants/{slug}/menu/items/{menu_item_id}/reviews` — public list of visible reviews for the selected dish.

`POST /api/customer/reviews` — requires customer authentication and a previous order containing the dish. The API associates the review with an eligible order item and prevents a second review for the same order line. Payload: `{ "menu_item_id": 1, "rating": 5, "spice_feedback": 3, "comment": "Fresh and delicious." }`.

### Manager tax configuration

`GET /api/manager/tax-config` and `PUT /api/manager/tax-config` — manager only. Rates are integer basis points (100 basis points = 1%). The label is retained so demo configuration can be identified. A restaurant must verify its own tax treatment before producing live invoices.
