# DineFlow API reference — prototype 0.2

Base URL: `http://localhost:8000/api`

All protected routes use `Authorization: Bearer <access_token>`. API responses are JSON. Error responses use FastAPI's standard `detail` field.

## Public

- `GET /public/restaurants/{slug}` — restaurant identity, branding, and configured `timezone`.
- `GET /public/restaurants/{slug}/tables/{table_number}/validate` — validates a table under the selected restaurant (case-insensitive after normalization).
- `GET /public/restaurants/{slug}/menu?food_type=VEG|NON_VEG&available_only=false` — resolves the active dining period in the restaurant's timezone and returns active categories, visible dishes (`AVAILABLE` and `OUT_OF_STOCK` items assigned to the current period or `is_all_day`), and period timing metadata (`seconds_until_change`).
- `GET /public/media/{restaurant_id}/{filename}` — safely serves uploaded dish photography stored by managers.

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
- `GET /staff/service-requests?include_completed=false` — waiter sees pending/assigned requests (plus completed requests when `include_completed=true`); manager & cashier see active calls.
- `POST /staff/service-requests/{id}/claim` — active on-duty waiter atomically claims a pending request. First successful database update wins.
- `POST /staff/service-requests/{id}/complete` — assigned waiter completes an accepted request, or manager resolves open (`PENDING`/`ACCEPTED`) requests including fallback alerts.
- `GET /staff/orders` — waiter/manager/cashier order overview.
- `GET /staff/orders?section=VEG|NON_VEG` — kitchen must select one section; only the selected food type is returned.
- `PATCH /staff/order-items/{id}/status` — kitchen transitions an item through `NEW`/`PLACED` → `ACCEPTED` → `PREPARING` → `READY` → `COMPLETED`; manager can cancel unready items (recalculating `order.total_paise`).
- `PATCH /staff/orders/{id}/status` — waiter/manager marks an order `SERVED` or `COMPLETED` only when items are ready/completed/cancelled.
- `GET /staff/menu-items?section=VEG|NON_VEG` — kitchen/cashier/manager dish catalog filtered by section for out-of-stock / removal alerts.
- `POST /staff/menu-requests` — kitchen reports `MARK_UNAVAILABLE` (immediately sets `OUT_OF_STOCK` and blocks customer orders) or `REQUEST_REMOVAL` (requests manager/cashier approval) with structured reason and note; notifies Manager & Cashier over WebSocket + REST.
- `GET /staff/menu-requests` — manager, cashier, and kitchen view availability/removal alerts and approval status.
- `POST /staff/menu-requests/{id}/review` — manager or cashier approves or rejects (`APPROVE`/`REJECT`) a pending kitchen alert (approving removal soft-archives the item; rejecting temporary unavailability restores it to `AVAILABLE` if verified/priced).

## Manager & Cashier (Menu Desk) + Manager Admin

- Shared Manager & Cashier menu endpoints (`MANAGER` or `CASHIER` role):
  - `GET /manager/menu?include_archived=false` — full menu list including `DRAFT`, `OUT_OF_STOCK`, `AVAILABLE`, `INACTIVE` items (plus archived items when requested), meal periods, and verification flags.
  - `GET /manager/menu/preview?period=BREAKFAST|LUNCH|EVENING_SNACKS|DINNER&food_type=VEG|NON_VEG` — preview any dining period regardless of current time.
  - `POST /manager/menu/categories`, `PATCH /manager/menu/categories/{id}` — create or update categories.
  - `POST /manager/menu/items`, `PATCH /manager/menu/items/{id}`, `DELETE /manager/menu/items/{id}`, `POST /manager/menu/items/{id}/restore` — create, edit/reprice/verify, soft-archive (preserving historical orders/bills), or restore dishes.
  - `PATCH /manager/menu/items/{id}/availability` — set `availability_status` (`AVAILABLE`, `OUT_OF_STOCK`, `INACTIVE`, `DRAFT`).
  - `POST /manager/menu/items/{id}/image` — multipart JPEG/PNG/WebP photograph upload (up to 5 MB, validated by file magic bytes).
  - `GET /manager/menu/audit-logs` — immutable audit trail recording who changed prices, toggled availability, deleted/restored dishes, or reviewed kitchen alerts.
- Manager-only administrative endpoints (`MANAGER` role only; returns `403` for `CASHIER`):
  - `GET /manager/overview` — counts for tables, open orders, active service requests, on-duty waiters, and pending kitchen menu alerts.
  - `GET /manager/tables`, `POST /manager/tables`, `PATCH /manager/tables/{id}`, `POST /manager/tables/{table_id}/close-session` — table administration and session closing.
  - `GET /manager/staff`, `POST /manager/staff`, `PATCH /manager/staff/{id}/active`, `PATCH /manager/staff/{id}/duty` — staff provisioning (`MANAGER`, `CASHIER`, `WAITER`, `KITCHEN`), activation, and waiter duty controls.
  - `GET /manager/meal-schedule`, `PUT /manager/meal-schedule` — view/update restaurant timezone and start/end times, headings, taglines, and active state for all four dining periods.
  - `GET /manager/restaurant-profile`, `PATCH /manager/restaurant-profile` — update Hotel / Restaurant Name, Display Name, and tagline (audited and propagated across customer and staff interfaces).
  - `GET /manager/reports`, `GET /manager/reviews` — financial/order revenue reports and verified customer review feed.

## Billing (`CASHIER` or `MANAGER` role)

- `GET /billing/orders?q=` — search unbilled & active restaurant orders by table number or order ID.
- `POST /billing/invoices` — create an immutable digital invoice with discount, additional charges, GST snapshot, and `NONE` / `EQUAL` / `ITEM` / `CUSTOM` split allocations (rejects custom/item splits not matching `total_paise`).
- `GET /billing/invoices?q=&payment_status=` — search historical bills by invoice #, table #, order ID, or status (`PENDING`, `PARTIAL`, `PAID`, `VOID`).
- `GET /billing/invoices/{id}` — retrieve full digital invoice for viewing or reprinting.
- `PATCH /billing/invoices/{id}/payment` — mark full invoice or individual split allocation as `PAID` / `PENDING`.
- `POST /billing/invoices/{id}/splits` — configure/update split breakdown on unpaid invoices.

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
