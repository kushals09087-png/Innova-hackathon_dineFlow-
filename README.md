# DineFlow — Smart Digital Restaurant & Campus Dining Platform

DineFlow is a responsive QR-based digital restaurant ordering, kitchen display, and billing operations platform. The **complete frontend and backend live in this single `DineFlow_Full_Project` folder**. Each restaurant uses one common table QR code pointing to its customer URL; guests enter their table number manually after OTP login.

## Included experiences

- **Customer website:** Midnight Navy & Champagne Gold logo splash on fresh entry (`/`), OTP login (`name` + email/phone), manual table entry (`01`–`08`), smart timezone-aware menu periods (**Breakfast 07:00–11:00**, **Lunch 12:00–16:00**, **Evening Snacks 16:00–19:00**, **Dinner 19:30–23:00**) with transition-window messaging (`11:00–12:00`, `19:00–19:30`) and **All-Day Beverages & Desserts**, dietary/category switching (`Vegetarian`, `Non-Vegetarian`, `Beverages`, `Desserts`), structured variant selection (`Tandoori Chicken Half ₹320 / Full ₹580`, `Soft Drinks (300 ml) ₹45 / Mineral Water (1 L) ₹25`, etc.), Chef's Signature spotlight on **Paneer Tikka**, `"Ahh! Good selection! 😋"` interaction feedback, source-menu allergy note, live order tracking, persistent red **CALL WAITER**, 3-mode digital bill split (Equal, Item-based, Custom), and verified dish reviews.
- **Manager workspace:** Restaurant Profile & Branding (hotel/restaurant display name & unavailable-dish visibility preference with audit log), Food & Alerts studio (88-item catalog + variants editor + 4-period customer previews + approval of Kitchen permanent removal requests + image uploads), Schedules & GST settings (periods, timezone, CGST/SGST basis points, inclusive/exclusive toggle), Team & Tables, Reports & Reviews.
- **Cashier workspace:** Counter **Billing** desk (order search by table/order `#`, itemized digital invoices, discounts, charges, GST snapshot, Equal/Item/Custom deterministic split rounding, printable/downloadable receipts, payment status & history) plus shared **Food Management** (add/edit/reprice/archive/restore items & variants, kitchen alert reviews), while blocked (`403`) on Manager-only profile, staff, schedule, GST, report, review, and table admin routes.
- **Waiter workspace:** On-duty/off-duty control, atomic first-waiter-wins claim for Call Waiter requests, open floor orders, and completed request history.
- **Kitchen display (`/staff/login` -> `KITCHEN`):** Separate **VEG ORDERS** and **NON-VEG ORDERS** queues splitting parent orders cleanly across dietary lanes, 5-stage item workflow (`NEW` -> `ACCEPTED` -> `PREPARING` -> `READY` -> `COMPLETED`), one-tap **MARK ITEM UNAVAILABLE**, and **REQUEST MENU REMOVAL** alerts persisted + pushed live to Manager and Cashier.
- **Backend:** FastAPI, SQLAlchemy 2, PostgreSQL 16 (with SQLite local test/dev support), role- and restaurant-isolated endpoints, integer-paise tax/split math, and idempotent 88-dish CLI importer.

## DineFlow visual identity

The customer and staff interfaces use the selected **Midnight Navy (`#17243B`), Champagne Gold (`#D4B779`), Pearl Ivory (`#F7F3EB`), Charcoal (`#292D35`) and Muted Plum (`#765A69`)** palette. VEG and NON-VEG cards retain separate subtle category accents. The VEG tagline is **“Fresh Choices, Full of Flavour.”** The NON-VEG tagline is **“Bold Flavours, Unforgettable Taste.”** Selecting a dish shows **“Ahh! Good selection 😋”**. The category cards have floating food accents, hover lift, press feedback and reduced-motion support. The red **CALL WAITER** button has a restrained pulse animation.

The custom DineFlow logo system (`dineflow-logo-icon.png`, `dineflow-banner-light.png`, `dineflow-logo-dark.png`, and `dineflow-submark.png`, tagline **`Scan • Explore • Order`**) lives in `frontend/public/`. Real restaurant photographs for the 13 seeded draft dishes are stored locally under `frontend/public/food/*.jpg`, and additional dish photos can be uploaded per dish through the Manager/Cashier Food Management studio.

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
| Cashier | `cashier@dineflow.local` |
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

1. Customer scans the common restaurant QR code and opens `/r/demo-cafe`.
2. Splash screen plays the DineFlow introduction animation (~2.5s) once per session.
3. Customer signs in directly using **Full name** and **Phone number or email address** (without any staff selector), then verifies the 6-digit OTP.
4. Customer enters the table number on the **"Which table are you sitting at?"** screen, and the API validates it against the restaurant and opens/joins the shared table session.
5. The customer chooses VEG or NON-VEG and explores smart time-based menus grouped by category.
6. Dish details show description, chef note, ingredients, allergens, spice level and seeded/verified aggregate ratings.
7. Customer adds dishes to the cart, places orders, views real-time order statuses, previews bills, splits bills (equal, item-based, or custom amounts), and submits verified dish reviews.
8. The API calculates totals from current database prices; it does not trust client-supplied prices.
9. The customer can press the red **CALL WAITER** button. All connected, on-duty waiters at that restaurant receive the table request. The first waiter to claim it becomes responsible. If no waiter is on duty, both Manager and Cashier receive the fallback alert.

## 5. Staff roles

### Manager

- Edit Hotel / Restaurant Name and Restaurant Display Name (`RESTAURANT PROFILE & BRANDING`), automatically logged in the audit trail and propagated across customer and staff interfaces.
- View restaurant overview, revenue reports, and verified customer feedback/reviews.
- Manage Cashier, Waiter, Kitchen, and Manager accounts, waiter duty state, floor tables, and table session closing.
- Full Food Management, dining-period schedule/timezone configuration, GST settings, and kitchen stock/removal request approvals.

### Cashier

- Dedicated workspace split into **BILLING** and **FOOD MANAGEMENT** tabs.
- Generate immutable digital invoices with discounts, additional charges, CGST/SGST breakdown, printable/downloadable receipts, payment recording (`PAID`/`PENDING`/`PARTIAL`), billing history search, and Equal / Item-based / Custom split-bill settlement.
- Share basic Food Management (add/edit/reprice/hide/restore/delete dishes, preview 4 periods) and approve/reject kitchen stock alerts — while blocked (`403`) from Manager-only identity, staff, schedule, tax, report, and table controls.

### Waiter

- Go on duty or off duty.
- View assigned tables, pending calls while on duty, active claimed requests, and previously completed service requests.
- Claim a pending request (first-waiter-wins atomic DB lock) and mark requests completed.
- View open orders and mark ready orders as served.

### Kitchen

- Select `VEG ORDERS` (green indicator) or `NON-VEG ORDERS` (red indicator).
- View only the selected dietary section per queue and move items cleanly through `NEW / PLACED` → `ACCEPTED` → `PREPARING` → `READY` → `COMPLETED`.
- Submit **MARK TEMPORARILY UNAVAILABLE** (immediately blocks customer ordering) and **REQUEST MENU REMOVAL** alerts to Manager & Cashier with structured reasons.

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

## 9. Seeding, menu administration & quality checks

### Seed or re-seed the initial food catalogue (idempotent)

On backend startup (`SEED_DEMO_DATA=true`), DineFlow automatically creates tables and runs `seed_demo(db)`. You can also run the idempotent CLI seeder manually at any time without creating duplicate items:

```bash
cd backend
.venv/bin/python -m scripts.import_menu --dry-run
.venv/bin/python -m scripts.import_menu
.venv/bin/python -m scripts.verify_images
```

The official seed populates **88 distinct dish records** (76 rows from `DineFlow Complete Hotel Menu.pdf` + 12 Breakfast additions) across 10 categories (`BREAKFAST`, `THALIS & MEALS`, `BIRYANI`, `CURRIES`, `EVENING SNACKS & CHAAT`, `TANDOOR & STARTERS`, `INDO-CHINESE & RICE`, `BREADS`, `BEVERAGES`, `DESSERTS`) without duplicating dishes or overwriting existing Manager edits on re-run.

- **Image asset audit:** See [`IMAGE_MAPPING_REPORT.md`](./IMAGE_MAPPING_REPORT.md) (`81` unique verified `.webp` photographs under `frontend/public/food-images/*.webp`, `7` dishes cleanly rendered in an explicit **Upload Needed** state with zero broken links or unrelated image substitutions).
- **Schedules (`Asia/Kolkata`):** `BREAKFAST` `07:00–11:00`, `LUNCH` `12:00–16:00`, `EVENING_SNACKS` `16:00–19:00`, `DINNER` `19:30–23:00` (with `11:00–12:00` and `19:00–19:30` transition windows showing all-day `BEVERAGES` and `DESSERTS`).

### Managing dishes, prices, variants, periods & photos (Manager / Cashier)

1. Open `/staff/login` (bypasses the customer splash intro) and sign in as Manager or Cashier.
2. In **Food Management**, create or edit dishes, configure structured variants (e.g. `Half ₹320 / Full ₹580`), mark `Chef's Signature`, upload `.jpg`/`.png`/`.webp` photos (validated by magic-bytes and size limits), assign periods, toggle availability, or archive/restore records without losing historical orders/invoices.
3. Assigning/updating numeric prices immediately reflects on new orders while past orders & finalized invoices preserve immutable snapshots.

### Customer entry & replaying the DineFlow Logo Intro

- Fresh visits to `/` (when not restoring an already-active table session) play the **2.75s Midnight Navy & Champagne Gold DineFlow logo introduction** (`Scan. Explore. Order. Connect. Enjoy.` / `A better way to experience dining.`) before revealing the customer OTP login.
- Logo asset paths live centrally in `frontend/src/brandConfig.ts` for easy single-point replacement.
- To replay the introduction animation at any time for testing or demos, click **"Replay intro"** on the customer login/footer bar or open `http://localhost:5173/?intro=1` (or `?replayIntro=1`).

### Automated backend checks & frontend production build

Run backend checks:

```bash
cd backend
pip install -r requirements-dev.txt
.venv/bin/python -m compileall -q app scripts tests
.venv/bin/pytest -v
```

Run frontend type-check and production build:

```bash
cd frontend
npm install
npx tsc -b
npm run build
```

The automated backend suite (`33` tests) covers:

- Official 88-dish catalogue completeness, 12 Breakfast additions & exact prices, Paneer Tikka `Chef's Signature` deduplication, idempotent seed & `--dry-run`, variant ordering & price snapshots, and `409` protection on unpriced dishes.
- Time-based dining periods (`BREAKFAST` 07:00–11:00, transition windows 11:00–12:00 & 19:00–19:30, `LUNCH` 12:00–16:00, `EVENING_SNACKS` 16:00–19:00, `DINNER` 19:30–23:00), period-restricted order rejection, and Manager `hide_unavailable_items` toggle.
- Tax-inclusive & tax-exclusive GST calculations, Cashier itemized invoices, Equal/Item/Custom deterministic split rounding (remainder paise to final share), and cross-tenant restaurant isolation.
- Role-based access boundaries (`MANAGER`, `CASHIER`, `WAITER`, `KITCHEN`, `CUSTOMER`), Kitchen `VEG`/`NON-VEG` item splitting, unavailability/removal alert approvals, audit logging, WebSocket ticket security, and file-upload validation.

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
