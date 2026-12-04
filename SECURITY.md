# DineFlow security notes

## Security posture

This repository is a hackathon/startup prototype. It includes baseline secure-development controls, but it has not undergone an independent penetration test, formal threat model review, dependency audit, SAST/DAST assessment or production load test. No score such as “100/100 security” can be honestly guaranteed from source review alone.

## Implemented controls

- Argon2id password hashing.
- HS256 JWTs with issuer, audience, expiry, token type and `jti` claims.
- Short-lived, one-time WebSocket tickets with WebSocket `Origin` validation; reusable access tokens are not put into WebSocket query strings.
- Role and restaurant scoping on protected API handlers.
- Constant-time staff login password verification to mitigate email enumeration.
- SQLite `PRAGMA foreign_keys=ON` enforcement and UTC timestamp normalization.
- Pydantic input validation and bounded request fields.
- Server-side order price computation, item-cancellation total recalculation, and snapshotting.
- Idempotent order retries with a canonical request fingerprint.
- Conditional database updates for one-waiter claim semantics.
- Partial unique index for an active service request per customer/session/type.
- Explicit CORS allow-list, Host-header-safe `scope["path"]` security headers, and `no-store` response headers on all authenticated API routes.
- Basic endpoint rate limiting for local single-process runs.
- Demo OTP and seed accounts disabled by production configuration validation.

## Known production gaps

1. Browser bearer tokens are held in `sessionStorage`. Move to HttpOnly Secure SameSite cookies with CSRF protection for production.
2. The in-memory rate limiter is not shared across workers or replicas. Replace with Redis or an equivalent shared implementation.
3. WebSocket tickets and event fan-out are process-local. Use shared Redis-backed one-use tickets and Pub/Sub or a durable message broker before scaling to multiple API processes.
4. The prototype does not provide OTP delivery. Integrate and monitor a trusted email/SMS provider; use abuse prevention, provider callbacks and delivery logs.
5. Add session/token revocation, staff account provisioning controls, password reset and MFA for manager accounts.
6. Add structured audit events for sensitive manager operations, order changes, refunds and staff access.
7. Add secure payment provider integration, signature-verified webhook handling, idempotency and reconciliation before collecting money.
8. Add reviewed tax configuration and invoice snapshots before issuing GST invoices.
9. Add dependency pinning/lockfiles, image scanning, secret scanning, SAST, DAST, dependency vulnerability checks and an independent penetration test.
10. Run HTTPS only, configure trusted proxy handling carefully, use a secret manager, enforce least-privilege database users, enable backups and test restore procedures.

## Threat boundaries

- Customer-provided table numbers are validated against the restaurant resolved from the QR slug.
- A customer can order and view service-request status only for a dining session in which their account is a participant.
- Staff tokens are checked against the live staff account record and role/restaurant assignment.
- A waiter must be active and on duty at the database update point to claim a service request.
- Kitchen role users can only access the kitchen order endpoints and must select a VEG or NON_VEG section.
- The client never sets authoritative prices or taxes.

## Production configuration guardrails

When `ENVIRONMENT=production`, the application refuses unsafe combinations such as a weak/default secret, demo OTP, automatic table creation, demo seeding, wildcard CORS or wildcard/empty trusted hosts. Configure all production environment variables deliberately before deployment.


## v0.3 billing and review controls

- Bill preview checks that the authenticated customer is a participant in the requested open dining session; order rows are retrieved only for that session.
- Tax rates are read from a restaurant-specific configuration. Demo seed rates are labeled as illustrative. This preview does not produce an official GST invoice and does not settle payment.
- Review submission requires an authenticated customer and an order line for the selected dish belonging to that customer. A unique constraint prevents multiple reviews for the same order item.
- Public review retrieval is scoped by restaurant and menu item.
