# DineFlow v0.3 — Prototype quality and verification report

This report describes checks actually performed on this source tree. It is not a certification or a guarantee of a perfect security score.

## Verification results

| Check | Result |
|---|---|
| Backend automated tests | **PASS — 21 tests** |
| Python compilation (`compileall`) | **PASS** |
| Frontend TypeScript + Vite build (`npm run build`) | **PASS — `tsc -b && vite build`** |
| PostgreSQL schema generated from SQLAlchemy metadata | **PASS** |
| Frontend `npm audit` & Python `pip check` | **PASS — 0 vulnerabilities / no broken requirements** |
| Docker image/compose runtime | **NOT RUN** — Docker runtime unavailable in this environment |
| Independent penetration test / load test | **NOT RUN** |

Backend test command:

```bash
cd backend
.venv/bin/pytest -v
```

Python syntax command:

```bash
python -m compileall -q app tests
```

## Included controls and workflows

- Argon2id password hashing for staff passwords.
- Signed short-lived JWT access tokens with issuer, audience and required claims.
- Strict role and restaurant authorization for protected API routes.
- Customer table/session participant checks.
- Pydantic validation that rejects unexpected request fields and bounds user inputs.
- OTP expiry, HMAC-based OTP storage, attempt limits and basic process-local throttling.
- Explicit CORS allow-list and HTTP security response headers.
- One-time short-lived WebSocket tickets instead of placing reusable JWTs in socket URLs.
- Database-derived menu prices and order-item name/price snapshots.
- Idempotency keys with request fingerprints to protect order retries.
- Conditional first-waiter-wins service-request claiming and active-duty checks.
- Controlled kitchen item state transitions and separate VEG/NON_VEG query filtering.
- Session-scoped table bill preview using restaurant-specific tax configuration.
- Equal group-split calculation with paise remainder distribution.
- Verified review submission only after the customer has ordered that dish; a unique order-item constraint prevents duplicate reviews for the same order line.
- Manager-only restaurant tax configuration endpoint and UI.

## Current prototype scope and important limitations

1. The customer site includes table entry, OTP demo flow, category selection, interactive category filtering, dish detail, cross-category cart with kitchen notes, order placement, live order tracking, waiter calls, bill preview, equal group split and verified review submission.
2. The manager, waiter and kitchen workspaces are implemented. The manager can view overview, live service requests (including fallback alerts) and open orders, manage staff accounts and waiter duty, add tables and close sessions, add categories/dishes and toggle availability, and configure tax rates. Full editing/deletion of every existing menu field remains roadmap work.
3. OTP values are shown only in local development when demo OTP is enabled. Real SMS/email delivery and production account recovery are not integrated.
4. CGST/SGST values seeded in the demo are illustrative. A restaurant must configure the correct tax treatment with its accountant. The app does not yet issue an official GST invoice.
5. Bill preview and equal split are implemented. Payment gateway integration, settlement, signed webhooks, refunds, reconciliation, persisted invoice numbering and item-based/custom splits are not implemented.
6. Review submission is verified against an order. Moderation, abuse reporting, review photo uploads and business analytics are not implemented.
7. Food photos are supported through menu-item `image_url`. The seeded menu uses the visual fallback until the developer or restaurant supplies real photographs. The DineFlow logo is a replaceable SVG placeholder.
8. The process-local rate limiter, WebSocket ticket store and event hub are suitable for a single-process prototype. Multiple API replicas require shared Redis-backed rate limiting/ticket storage and cross-worker event distribution.
9. Browser access tokens currently use `sessionStorage`. A production web release should move to Secure, HttpOnly, SameSite cookies with CSRF protection, session revocation and a reviewed XSS posture.
10. Production requires HTTPS, unique production secrets, private database credentials, migrations, backups, logging, alerting, accessibility review, load testing, dependency scanning and independent security assessment.

## Quality target

A literal 100/100 code-quality, efficiency or security score cannot be promised in advance. It must be measured against acceptance criteria, code review, type-checking, automated tests, performance requirements, threat modelling, dependency scanning and independent security testing. This is a test-backed prototype, not a production certification.
