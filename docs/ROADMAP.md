# DineFlow development roadmap

## Milestone 1 — Core functional prototype (implemented in 0.2)

- Restaurant landing page, single QR destination, table validation and customer OTP flow.
- Shared table session and customer participant checks.
- VEG/NON-VEG category selection and dish detail cards.
- Cart, server-priced order creation and idempotent retry handling.
- Kitchen screen split into VEG/NON-VEG queues.
- Item-level Preparing / Ready updates with allowed state transitions.
- Red Call Waiter button, on-duty waiter notifications, first-claim-wins and manager fallback.
- Manager overview, table list/add, waiter duty toggle and menu overview.
- Argon2id passwords, JWT issuer/audience/expiry validation, role checks, one-use WebSocket tickets and basic rate limiting.
- Automated backend flow and authorization tests.

## Milestone 2 — Complete restaurant operations

- Manager UI for staff provisioning, full menu editing, image upload, category ordering, availability and pricing.
- Customer order history and order status tracking.
- Table session lifecycle and manager reconciliation.
- Waiter table assignments, request SLA timers and missed-call escalation.
- Notification delivery for backgrounded waiter devices.
- Redis-backed rate limiting, one-time ticket storage and WebSocket event fan-out before running multiple API replicas.

## Milestone 3 — Billing and payments

- Restaurant-specific tax configuration reviewed for the restaurant's actual registration and applicable rules.
- Invoice and tax snapshots at issue time.
- Equal, item-based and custom split allocation.
- Payment gateway integration, signed webhooks, idempotency, refunds and reconciliation.
- Receipt sharing and partial-payment tracking.

## Milestone 4 — Ratings and trust

- Reviews limited to customers with completed/served orders.
- Dish-level ratings, written feedback and optional photos.
- Review moderation, restaurant responses and verified-review labels.
- Aggregation rules and anti-spam controls.

## Milestone 5 — Pilot readiness

- Real SMS/email OTP provider, shared rate limits and abuse protection.
- Production session/token revocation and HttpOnly cookie authentication.
- Database migration pipeline, backups, audit trail, structured logs and monitoring.
- Automated tests for tenant isolation, concurrency, billing calculations and webhook replay.
- Dependency scanning, SAST, DAST, load testing and independent security review.
- Pilot with one café/canteen, observe staff workflow, then onboard another restaurant.

## Suggested order of work

Keep the core flow reliable first: QR/table -> sign in -> browse -> order -> kitchen updates -> waiter request. Do not start payment processing or advanced analytics until the customer, waiter and kitchen workflows have been tested with real staff and diners.


## v0.3 delivered in this prototype

- Luxury DineFlow palette and replaceable brand-logo asset.
- Updated category taglines, floating-food motion, hover/press states and pulsing waiter control.
- Customer bill preview with restaurant-configured CGST/SGST and equal group split.
- Dish review list and verified-order review submission.
- Manager tax-rate configuration screen.

## Remaining before a real restaurant pilot

- Install and run the frontend dependency-backed build, then test in Chrome/Safari/mobile.
- Replace the logo placeholder and add real dish photography.
- Integrate SMS/email OTP provider and production authentication cookie/CSRF flow.
- Integrate payment provider, signed webhooks, refunds and reconciliation.
- Add official tax invoice numbering and review tax setup with the restaurant's accountant.
- Add item-based/custom split payments and persisted invoice/payment records.
- Add review moderation/reporting and menu-image upload management.
- Run penetration testing, load testing, accessibility testing, backup/restore drills and production deployment review.
