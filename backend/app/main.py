from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import settings
from .database import Base, SessionLocal, engine
from .models import StaffUser
from .realtime import staff_hub, ws_tickets
from .routers import auth, billing, customer, manager, public, staff


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.auto_create_schema:
        from .db_upgrade import ensure_additive_columns

        Base.metadata.create_all(bind=engine)
        ensure_additive_columns(engine)
    if settings.seed_demo_data and settings.env_name == "development":
        from .seed import seed_demo
        db = SessionLocal()
        try:
            seed_demo(db)
        finally:
            db.close()
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.3.0",
    description="DineFlow restaurant ordering and service platform API",
    docs_url="/docs" if settings.docs_enabled and settings.env_name != "production" else None,
    redoc_url="/redoc" if settings.docs_enabled and settings.env_name != "production" else None,
    openapi_url="/openapi.json" if settings.docs_enabled and settings.env_name != "production" else None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    max_age=600,
)

if settings.env_name != "development":
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.trusted_hosts)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    # Use the raw routing scope path rather than request.url.path (Host-header safe).
    path = request.scope.get("path", "")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if path not in {"/docs", "/redoc", "/openapi.json"}:
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
    if path.startswith("/api/public/media/"):
        response.headers.setdefault("Cross-Origin-Resource-Policy", "cross-origin")
    if path.startswith(("/api/auth", "/api/customer", "/api/staff", "/api/manager", "/api/billing")):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


app.include_router(auth.router, prefix="/api")
app.include_router(public.router, prefix="/api")
app.include_router(customer.router, prefix="/api")
app.include_router(staff.router, prefix="/api")
app.include_router(billing.router, prefix="/api")
app.include_router(manager.router, prefix="/api")


@app.get("/health", tags=["operations"])
def health():
    return {"status": "ok", "service": "dineflow-api", "version": "0.3.0"}


@app.websocket("/ws/staff/{restaurant_id}")
async def staff_websocket(
    websocket: WebSocket,
    restaurant_id: int,
    ticket: str | None = Query(default=None),
):
    origin = websocket.headers.get("origin")
    if origin and "*" not in settings.cors_origins and origin.rstrip("/") not in settings.cors_origins:
        await websocket.close(code=1008)
        return
    if not ticket:
        await websocket.close(code=1008)
        return

    identity = await ws_tickets.consume(ticket, restaurant_id)
    if identity is None:
        await websocket.close(code=1008)
        return

    db = SessionLocal()
    try:
        staff_user = db.get(StaffUser, identity.staff_id)
        if (
            not staff_user
            or not staff_user.is_active
            or staff_user.restaurant_id != restaurant_id
            or staff_user.role != identity.role
            or (identity.role == "WAITER" and not staff_user.is_on_duty)
        ):
            await websocket.close(code=1008)
            return
    finally:
        db.close()

    await staff_hub.connect(restaurant_id, identity.role, websocket)
    try:
        while True:
            # Clients may send lightweight keepalive messages. No client commands are trusted here.
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await staff_hub.disconnect(restaurant_id, websocket)
