# DineFlow — Quality and verification report

This report describes checks actually performed on this source tree. It is not a certification or a guarantee of a perfect security score.

## Verification results

| Check | Result |
|---|---|
| Backend automated tests (`.venv/bin/pytest -v`) | **PASS — 33 tests** |
| Python bytecode compilation (`compileall -q app scripts tests`) | **PASS** |
| Official 88-dish seed & idempotency (`scripts.import_menu --dry-run` / live) | **PASS — 88 dishes, 0 duplicates on re-run** |
| Dish image asset verification (`scripts.verify_images`) | **PASS — 81 unique WEBP + 7 clean Upload-Needed** |
| Frontend TypeScript + Vite build (`npx tsc -b && npm run build`) | **PASS** |
| PostgreSQL schema & migration 0008 (`schema.postgresql.sql`) | **Synced with SQLAlchemy models** |
| Docker image/compose runtime | **NOT RUN** — Docker runtime unavailable in this environment |
| Independent penetration test / load test | **NOT RUN** |

Backend test command:

```bash
cd backend
.venv/bin/pytest -v
```

Frontend build command:

```bash
cd frontend
npm run build
```

## Included controls and workflows

- Argon2id password hashing for staff passwords with constant-time dummy verification for unknown/inactive accounts.
- Signed short-lived JWT access tokens with issuer, audience, `jti` and required claims.
- Strict role and restaurant authorization for protected API routes.
- Customer table/session participant checks and `Cache-Control: no-store` on authenticated API paths.
- Pydantic validation that rejects unexpected request fields and bounds user inputs.
- OTP expiry, HMAC-based OTP storage, attempt limits and process-local throttling.
- Explicit CORS allow-list, `scope["path"]`-based security headers, and WebSocket `Origin` validation.
- One-time short-lived WebSocket tickets instead of placing reusable JWTs in socket URLs.
- Database-derived menu prices and order-item name/price snapshots (preserved across menu edits and soft archival).
- Timezone-aware (`Asia/Kolkata` default) smart dining periods (`BREAKFAST`, `LUNCH`, `EVENING_SNACKS`, `DINNER`) with `is_all_day` support, manager schedule configuration, period preview, and backend order period/stock enforcement.
- Initial 13-item draft catalogue stored as `DRAFT` with no invented prices, ingredients, allergens, or chef descriptions until manager verification, paired with 13 unique local 4:3 food photographs.
- Customer onboarding split cleanly into OTP login (full name + phone/email, no staff selector) followed by **"Which table are you sitting at?"** validation, smart time-based menus grouped into 8 categories, and 3-mode group bill splitting (**Equal**, **By Items**, **Custom Amounts**) with exact paise rounding reconciliation.
- Manager **Restaurant Profile & Branding** editor (`GET/PATCH /api/manager/restaurant-profile`) updating Hotel / Restaurant Name and Display Name dynamically across customer and staff interfaces (with audit logging), plus **Reports** and **Customer Feedback** tabs.
- Dedicated Cashier workspace with **BILLING** (`invoices`, `invoice_items`, `invoice_splits`, discounts, additional charges, CGST/SGST snapshot, Equal/Item/Custom splits, payment recording, searchable billing history, printable/downloadable receipts) and shared **FOOD MANAGEMENT** (`OUT_OF_STOCK` / `AVAILABLE` control, soft archival & restoration, 4-period previews), while strictly blocking Cashier (`403`) on Manager-only profile, staff, schedule, GST, report, review, and table admin routes.
- Kitchen 5-stage item lifecycle (`NEW`/`PLACED` → `ACCEPTED` → `PREPARING` → `READY` → `COMPLETED`) separated into VEG and NON-VEG queues, plus `MARK TEMPORARILY UNAVAILABLE` and `REQUEST MENU REMOVAL` workflows delivering `FOOD AVAILABILITY ALERT` cards to Manager and Cashier.
- Waiter workspace displaying active claimed/pending calls, assigned floor tables, incoming orders, and previously completed service requests, plus fallback alerts to both Manager and Cashier when no waiter is on duty.
- Custom DineFlow logo system (`Scan • Explore • Order`), non-overlapping hero culinary showcase, category-grouped smart menus across the 8 restaurant categories, and real dish photography under `/food/*.jpg`.
- Idempotency keys with request fingerprints to protect order retries.
- Conditional first-waiter-wins service-request claiming, active-duty checks, and manager fallback resolution.
- Controlled kitchen item state transitions, item-cancellation total recalculation, and separate VEG/NON_VEG query filtering.
- Session-scoped table bill preview using restaurant-specific tax configuration and equal group-split calculation.
- Verified review submission restricted to non-cancelled ordered items with unique order-item constraint.

## Current prototype scope and important limitations

1. The customer site includes an animated Midnight Navy & Champagne Gold DineFlow logo intro on fresh entry (with `?intro=1` / `?replayIntro=1` and UI **"Replay intro"** support), table entry, OTP demo flow, smart time-based menu switching (`BREAKFAST`, `LUNCH`, `EVENING_SNACKS`, `DINNER`), category selection, clean `/food-images/*.webp` dish cards with `"Price to be confirmed"` guard when unpriced, cross-category cart, order placement and tracking, waiter calls, bill preview, equal group split, and verified reviews.
2. The manager, cashier, waiter and kitchen workspaces are implemented, including Manager/Cashier Food Management (add/edit/price/publish/assign periods/upload photos/toggle availability), Manager team onboarding/duty control, Cashier billing & settlement, floor/session closing, and live service/order monitoring.
3. Initial demo catalogue seeds idempotently (`python -m app.seed` and automatic startup seeding) with 12 published verified dishes and `Hyderabadi Biryani` intentionally retained in `DRAFT`/`UNVERIFIED` until Manager dietary confirmation.
3. OTP values are shown only in local development when demo OTP is enabled. Real SMS/email delivery and production account recovery are not integrated.
4. CGST/SGST values seeded in the demo are illustrative. A restaurant must configure the correct tax treatment with its accountant. The app does not yet issue an official GST invoice.
5. Bill preview and equal split are implemented. Payment gateway integration, settlement, signed webhooks, refunds, reconciliation, persisted invoice numbering, and item-based/custom splits are not implemented.
6. The process-local rate limiter, WebSocket ticket store and event hub are suitable for a single-process prototype. Multiple API replicas require shared Redis-backed rate limiting/ticket storage and cross-worker event distribution.
7. Browser access tokens currently use `sessionStorage`. A production web release should move to Secure, HttpOnly, SameSite cookies with CSRF protection, session revocation, and a reviewed XSS posture.
8. Production requires HTTPS, unique production secrets, private database credentials, migrations, backups, logging, alerting, accessibility review, load testing, dependency scanning, and independent security assessment.
