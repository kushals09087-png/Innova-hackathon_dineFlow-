# DineFlow v0.3 — Full-stack restaurant and campus dining prototype

DineFlow is a responsive QR-based dining website and restaurant operations platform. The **complete frontend and backend live in this single `DineFlow_Full_Project` folder**. The one restaurant QR opens the customer site; customers enter their table number after scanning.

## Included experiences

- **Customer website:** restaurant branding, table entry, name + phone/email OTP flow, VEG/NON-VEG discovery, food details, cart, order placement, waiter calls, bill preview, equal group split and dish reviews.
- **Manager workspace:** restaurant overview, waiter duty visibility, tables, menu overview and restaurant CGST/SGST demo configuration.
- **Waiter workspace:** on-duty/off-duty state, table service requests, request claiming/completion and open-order visibility.
- **Kitchen display:** separate VEG and NON-VEG queues with item-level Preparing/Ready updates.
- **Backend:** FastAPI, SQLAlchemy, PostgreSQL, role- and restaurant-scoped endpoints, OTP authentication, order idempotency, waiter dispatch, bill preview and verified-review endpoints.

## DineFlow visual identity

The customer and staff interfaces use the selected **Midnight Navy (`#17243B`), Champagne Gold (`#D4B779`), Pearl Ivory (`#F7F3EB`), Charcoal (`#292D35`) and Muted Plum (`#765A69`)** palette. VEG and NON-VEG cards retain separate subtle category accents. The VEG tagline is **“Fresh Choices, Full of Flavour.”** The NON-VEG tagline is **“Bold Flavours, Unforgettable Taste.”** Selecting a dish shows **“Ahh! Good selection 😋”**. The category cards have floating food accents, hover lift, press feedback and reduced-motion support. The red **CALL WAITER** button has a restrained pulse animation.

The logo is currently a replaceable placeholder at `frontend/public/dineflow-logo.svg`. Replace that file with your final logo (keep the same filename or update the `BrandMark` component). Food photographs are loaded from each menu item's `image_url`; seeded menu rows currently use the visual fallback until you add real restaurant food photos.

---

# DineFlow — Restaurant & Campus Dining Platform

DineFlow is a software-only QR restaurant ordering and service platform for restaurants, hotels, cafés and campus canteens. A customer scans **one QR code per restaurant**, enters a table number, signs in, browses the VEG/NON-VEG menu, places orders and can call an on-duty waiter. Staff use separate Manager, Waiter and Kitchen workspaces.

This repository is the **DineFlow 0.3 prototype**. It is designed to be understandable, testable and extendable by a small development team. It is not certified production software and it does not claim a perfect or independently audited security score.

## Implemented in this prototype

- One restaurant-level QR destination and backend validation of the entered table number.
- Customer login with a six-digit OTP flow. In local development only, the OTP is returned/displayed as a demo convenience.
- Shared table dining sessions with customer participation checks.
- Restaurant menu with separate VEG and NON-VEG browsing, dish details, ingredients, allergens, spice levels and ratings.
- Cart and order placement with server-side price calculation and order-item price/name snapshots.
- Order idempotency keys with request fingerprints to prevent duplicate orders on retries and reject reuse of a key for a different cart.
- Red Call Waiter request sent to connected, currently on-duty waiters; manager fallback when no waiter is on duty.
- First-waiter-wins claim behavior enforced by a conditional database update.
- Manager, Waiter and Kitchen roles with backend role checks and restaurant scoping.
- Kitchen order queues separated by VEG and NON_VEG, with controlled item status transitions.
- Manager overview, waiter duty management, table creation and menu administration APIs.
- Short-lived, single-use WebSocket tickets instead of putting reusable JWTs in WebSocket URLs.
- Argon2id password hashing, signed short-lived JWTs, request validation, CORS allow-list, response security headers and basic endpoint rate limits.
- Automated backend tests for key user journeys and access-control rules.

## Not yet implemented / external integration required

These are explicit follow-up milestones, not features that should be described as complete:

- Real SMS/email OTP delivery (the development OTP is not sent externally).
- Online payment gateway, signed webhooks, refunds and reconciliation.
- Official GST invoice issuance and professional tax review. The app currently provides a bill preview using restaurant-configured CGST/SGST basis-point rates; demo seed rates are illustrative only.
- Payment-gateway integration, signed webhooks, refunds, reconciliation and settlement.
- Persisted invoice records and final invoice numbering.
- Item-based/custom bill allocation; the prototype currently supports equal splitting of the current table bill.
- Review moderation, reporting and photo upload. Verified review submission is implemented and restricted to a customer who has ordered the dish.
- Full manager UI for creating staff accounts and editing every menu field (the manager API covers part of this; the current UI is a prototype workspace).
- Push notifications for backgrounded waiter devices.
- Multi-replica event delivery and distributed rate limiting.

## 1. Technology stack

| Layer | Technology |
|---|---|
| Customer and staff web UI | React, TypeScript, Vite |
| UI animation and icons | Framer Motion, Lucide React |
| API | FastAPI, Pydantic v2 |
| ORM | SQLAlchemy 2 |
| Database | PostgreSQL 16 (Docker); SQLite supported for local API tests |
| Authentication | PyJWT access tokens, Argon2id password hashes |
| Live staff events | WebSockets with short-lived, single-use connection tickets |
| Tests | pytest, FastAPI TestClient, HTTPX |

The backend is a **modular monolith**. This is intentional: it avoids premature microservices while keeping authentication, restaurant scoping, sessions, orders, dispatch and kitchen workflows separated into modules.

## 2. Run locally with Docker

Prerequisites: Docker Desktop / Docker Engine and Docker Compose.

1. Extract the ZIP archive.
2. Copy `.env.example` to `.env` in the project root.
3. Keep the supplied defaults for a local demo only, or change them for your local setup.
4. Run:

```bash
docker compose up --build
```

Open:

- Customer QR destination: <http://localhost:5173/r/demo-cafe>
- Staff login: <http://localhost:5173/staff/login>
- Backend health: <http://localhost:8000/health>
- API documentation (development only): <http://localhost:8000/docs>

The demo restaurant is **DineFlow Demo Café**. Tables `01` through `08` are seeded. The single restaurant QR can point to:

```text
http://localhost:5173/r/demo-cafe
```

Customers enter their table number after opening the page. The backend checks that the table is active and belongs to the selected restaurant.

### Demo staff logins

All local demo accounts use the password `Dineflow@123`.

| Workspace | Email |
|---|---|
| Manager | `manager@dineflow.local` |
| Waiter | `waiter@dineflow.local` |
| Kitchen | `kitchen@dineflow.local` |

The demo waiter starts on duty. Change duty state from the waiter workspace or manager workspace.

**These accounts and credentials are development-only.** Demo seeding runs only when `ENVIRONMENT=development` and `SEED_DEMO_DATA=true`. Never enable demo seeding in a live restaurant.

### Customer demo OTP

In local development, the OTP is displayed on the customer page (and returned in the API response) only when `DEMO_OTP_ENABLED=true`. It is not sent by SMS or email. A real pilot requires a verified OTP delivery provider, abuse monitoring and privacy notice/consent.

## 3. Run without Docker

### Backend

```bash
cd backend
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
```

By default, the backend uses SQLite at `backend/dineflow.db`. For PostgreSQL, set `DATABASE_URL` in the environment or project `.env` file.

### Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

The default API URL is `http://localhost:8000/api`. Override it in `frontend/.env.local` if required:

```env
VITE_API_BASE_URL=http://localhost:8000/api
```

## 4. Main customer flow

1. Customer scans the restaurant's single QR code and opens `/r/demo-cafe`.
2. Customer enters the table number, name and phone number or email.
3. Customer verifies the OTP. Use the visible local demo code in development.
4. The API validates the table against the restaurant and opens or joins the active dining session.
5. The customer chooses VEG or NON-VEG and explores the menu.
6. Dish details show description, chef note, ingredients, allergens, spice level and seeded aggregate rating.
7. Customer adds dishes to the cart and places an order.
8. The API calculates the total from current database prices; it does not trust a client-supplied price.
9. The customer can press the red **CALL WAITER** button. All connected, on-duty waiters at that restaurant receive the table request. The first waiter to claim it becomes responsible. If no waiter is on duty, the manager role receives the fallback alert.

## 5. Staff roles

### Manager

- View restaurant overview counts.
- View tables and active sessions.
- Add tables.
- View staff and change waiter duty state.
- View menu and add categories/menu items through the API.
- Close a table session only after open orders and service requests are resolved.

### Waiter

- Go on duty or off duty.
- View pending calls while on duty and requests assigned to them.
- Claim a pending request (only if active and on duty).
- Complete their accepted requests.
- View open orders and mark fully ready orders as served.

### Kitchen

- Must select a VEG or NON_VEG queue.
- View only the selected food type in that queue.
- Move items through PLACED → PREPARING → READY.
- Cannot skip a kitchen status transition.

The API enforces role and restaurant boundaries. Hiding UI controls is not considered authorization.

## 6. Code quality and security controls

- **Password storage:** Argon2id password hashes; plaintext passwords are never stored.
- **JWT:** HS256 signed access tokens with issuer, audience, token type, unique token ID and short expiry (45 minutes by default).
- **Staff/WebSocket auth:** the frontend asks the API for a one-use, 30-second WebSocket ticket; the reusable JWT is not put in the socket URL.
- **Browser token storage:** sessionStorage rather than persistent localStorage. This reduces persistence but does not defeat XSS; a production web deployment should move to an HttpOnly, Secure, SameSite cookie design and appropriate CSRF controls.
- **Input validation:** Pydantic request models reject unexpected fields and constrain lengths, quantities, amounts and enums.
- **Role checks:** every protected API endpoint validates the signed actor and required role.
- **Restaurant isolation:** operational queries are scoped by the restaurant ID from the authenticated staff token or validated restaurant session.
- **Order integrity:** the backend looks up current menu prices, stores price/name snapshots and supports idempotency keys with a payload fingerprint.
- **Waiter claims:** a conditional database update means only one waiter can claim a pending request. Duty status is checked in the database operation.
- **Duplicate service calls:** an active-request uniqueness guard prevents a customer from creating repeated active calls of the same type for the same table session.
- **CORS:** explicit frontend origin allow-list; credentials are not enabled for the bearer-token API.
- **Response headers:** content-type sniffing, framing, referrer and permissions protections are set.
- **Basic rate limiting:** login and OTP endpoints have process-local rate limits.

### Important limitations before production

The current in-memory rate limiter, WebSocket ticket store and WebSocket event hub are suitable for a **single API process prototype**. For multiple API replicas, move rate limiting and one-use ticket state to a shared Redis-backed service and use Redis Pub/Sub or a durable message broker for event fan-out. Do not run multiple workers with the current in-memory event hub and expect cross-worker real-time delivery.

Access tokens remain readable by application JavaScript. The production release should move to HttpOnly Secure cookies, implement CSRF protection, token/session revocation, account recovery, audit logging and incident monitoring.

Production must use HTTPS, strong unique secrets, trusted hostnames, explicit CORS origins, least-privilege database credentials, backups and a reviewed deployment environment.

## 7. Environment variables

| Variable | Development | Production requirement |
|---|---|---|
| `ENVIRONMENT` | `development` | `production` |
| `SECRET_KEY` | local-only sample | Unique random secret, 48+ characters |
| `DATABASE_URL` | local Postgres or SQLite | Managed/private PostgreSQL |
| `FRONTEND_ORIGINS` | localhost origins | Exact HTTPS frontend origins |
| `ALLOWED_HOSTS` | localhost | Exact API hostnames |
| `ACCESS_TOKEN_MINUTES` | 45 | Short lifetime; configure deliberately |
| `OTP_EXPIRY_MINUTES` | 5 | 2–10 minutes |
| `DEMO_OTP_ENABLED` | `true` for local only | `false` |
| `AUTO_CREATE_SCHEMA` | `true` | `false`; use reviewed migrations |
| `SEED_DEMO_DATA` | `true` | `false` |
| `DOCS_ENABLED` | `true` | `false` |

The app validates several unsafe production combinations at startup. Do not commit `.env` files or production secrets to version control.

## 8. Database schema and upgrade

- `database/schema.postgresql.sql` is the current PostgreSQL schema for a new database.
- `database/migrations/0002_order_idempotency_and_open_request_guard.sql` upgrades an existing original 0.1 prototype database with order idempotency and the active-service-request uniqueness guard.
- Apply the upgrade to an existing database only once and back up the database first.

## 9. Tests and quality checks

Run backend tests:

```bash
cd backend
pip install -r requirements-dev.txt
PYTHONPATH=. pytest
python -m compileall -q app tests
```

The current automated suite covers:

- Customer OTP and table-session creation.
- Menu filtering.
- Order placement and idempotent retry behavior.
- Rejection of an idempotency key reused with a different payload.
- Customer session-participant enforcement.
- Waiter call, claim and completion.
- Role-based access restrictions.
- One-use WebSocket ticket behavior.
- Security response headers and tampered-token rejection.
- Off-duty waiter rejection.
- Kitchen VEG filtering and legal status transitions.

For the frontend:

```bash
cd frontend
npm install
npm run build
```

The frontend dependency installation/build must be run in your development environment. This delivery session could not complete `npm install` because the package registry request timed out, so a full dependency-backed frontend type-check/build has not been claimed here.

## 10. Suggested development sequence

1. Run the customer QR, OTP, table session and ordering flow end to end.
2. Log in as Waiter and Kitchen in separate browser profiles and verify the service-alert and VEG/NON_VEG flows.
3. Test role boundaries and order retry behavior.
4. Add real OTP delivery.
5. Add tax configuration and invoice snapshots with accountant-reviewed GST handling.
6. Add equal/item/custom bill allocation and payment-gateway integration with signed, idempotent webhooks.
7. Add verified dish reviews and moderation.
8. Complete manager staff/menu administration UI.
9. Add Redis-backed rate limiting and realtime fan-out before horizontal scaling.
10. Complete dependency scanning, SAST, DAST, load testing and an independent security review before a live restaurant pilot.

## 11. Source structure

```text
DineFlow/
├── backend/
│   ├── app/
│   │   ├── routers/        # Auth, public, customer, staff, manager APIs
│   │   ├── config.py       # Validated environment settings
│   │   ├── database.py     # SQLAlchemy engine/session
│   │   ├── dependencies.py  # Authenticated actor and role checks
│   │   ├── models.py       # Relational model and constraints
│   │   ├── rate_limit.py   # Local prototype rate limiter
│   │   ├── realtime.py     # One-use socket tickets and event hub
│   │   ├── security.py     # Argon2id and JWT functions
│   │   └── seed.py         # Development demo data
│   ├── tests/              # Automated API and security tests
│   ├── requirements.txt
│   └── requirements-dev.txt
├── frontend/
│   └── src/                # React/TypeScript customer and staff workspaces
├── database/
│   ├── schema.postgresql.sql
│   └── migrations/
├── docs/
├── docker-compose.yml
├── .env.example
└── README.md
```

The logo remains a placeholder until you provide the DineFlow asset. The colour system, animations and UI layout remain adjustable after you share the final UI references.
