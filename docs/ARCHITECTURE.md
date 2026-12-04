# DineFlow v0.2 architecture

```mermaid
flowchart TB
  C[Customer mobile browser / PWA] --> V[React + TypeScript frontend]
  M[Manager browser] --> V
  W[Waiter browser] --> V
  K[Kitchen display browser] --> V
  V -->|HTTPS REST + short-lived JWT| API[FastAPI modular backend]
  V -->|Request single-use ticket| AUTH[Authentication + RBAC]
  V <-->|WebSocket using one-use ticket| HUB[Staff event hub]
  API --> AUTH
  API --> TENANT[Restaurant / Table / Menu]
  API --> ORDER[Dining Sessions + Orders]
  API --> SERVICE[Waiter Request Dispatch]
  API --> OPS[Manager + Kitchen Operations]
  AUTH --> DB[(PostgreSQL)]
  TENANT --> DB
  ORDER --> DB
  SERVICE --> DB
  OPS --> DB
  HUB -->|events by restaurant and role| W
  HUB -->|events by restaurant and role| K
  HUB -->|manager fallback| M
```

## Architecture style

DineFlow uses a **modular monolith** for the prototype. Authentication, tenant scoping, dining sessions, order processing, waiter dispatch and kitchen workflows are separated into backend modules but deployed as one API. This keeps the prototype understandable and testable without introducing premature microservices.

## Restaurant tenancy and QR entry

Each restaurant has one public QR destination based on its public slug. After opening it, a customer enters a table number. The backend validates that the table is active and belongs to the selected restaurant, then creates or joins an active dining session. Customers can only place orders or inspect service requests for sessions in which they are participants.

## Role boundaries

The backend enforces `MANAGER`, `WAITER` and `KITCHEN` access. A staff token is bound to one restaurant and one role. Waiter dispatch verifies that the waiter is active and on duty at claim time. Kitchen users must select a `VEG` or `NON_VEG` queue and can only move order items through the permitted preparation transitions.

## Order integrity

The backend derives prices from current menu records and stores item name/price snapshots at order time. The client cannot set its own price. Order creation accepts an idempotency key and request fingerprint so a retry can return the original order while reusing the same key for a different cart returns a conflict. A database uniqueness guard prevents duplicate active requests for the same customer, session and request type.

## Staff notifications

Waiter requests are persisted first. Connected, on-duty waiters at the restaurant receive a real-time event; if there are no on-duty waiters, the manager receives a fallback event. The first waiter claim is a conditional database update, so only one waiter can claim a pending request. The database remains the source of truth; the staff UI also polls for changes after transient socket disconnects.

WebSocket connections use short-lived, single-use tickets obtained through an authenticated HTTP endpoint. Reusable JWT access tokens are not placed in WebSocket query strings.

## Scale path and current boundary

The current rate limiter, one-use WebSocket ticket store and event hub are process-local. They are suitable for a single API process prototype only. A multi-replica deployment requires shared Redis-backed rate limits and ticket state, plus Redis Pub/Sub or a durable message broker/outbox for event fan-out. Background push notifications require a separate provider and retry handling.

The prototype uses bearer tokens held in `sessionStorage`. This is less persistent than `localStorage` but does not protect tokens from JavaScript running through an XSS flaw. A production release should use Secure, HttpOnly, SameSite cookies with CSRF protection and session revocation, after a deliberate auth-flow migration.
