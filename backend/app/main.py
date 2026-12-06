from __future__ import annotations

from contextlib import asynccontextmanager
import asyncio
import logging
import os
import threading
import time
from uuid import uuid4

from fastapi import FastAPI, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import settings
from .database import Base, SessionLocal, engine
from .logging_config import configure_logging, request_id_ctx
from .models import DiningSession, Restaurant, SessionParticipant, StaffUser
from .realtime import customer_hub, customer_ws_tickets, staff_hub, ws_tickets
from .routers import auth, billing, customer, manager, public, staff, voice

configure_logging()
logger = logging.getLogger("dineflow.api")

_BOOTSTRAPPED = False
_BOOTSTRAP_LOCK = threading.Lock()


def _ensure_production_bootstrap() -> None:
    """Create missing tables & seed catalog once when Postgres starts empty."""
    global _BOOTSTRAPPED
    if _BOOTSTRAPPED or not settings.bootstrap_if_empty:
        return
    if settings.database_url.startswith("sqlite") or "PYTEST_CURRENT_TEST" in os.environ:
        _BOOTSTRAPPED = True
        return
    with _BOOTSTRAP_LOCK:
        if _BOOTSTRAPPED:
            return
        from .db_upgrade import ensure_additive_columns
        from .seed import seed_demo

        db = SessionLocal()
        try:
            if engine.dialect.name == "postgresql":
                db.execute(text("SELECT pg_advisory_xact_lock(884201)"))
            Base.metadata.create_all(bind=db.connection(), checkfirst=True)
            if db.query(Restaurant).count() == 0:
                report = seed_demo(db, dry_run=False, overwrite_existing=False)
                logger.info("Bootstrapped empty PostgreSQL catalog: %s", report.as_dict())
            else:
                db.commit()
        except Exception as exc:
            db.rollback()
            logger.exception("Production database bootstrap failed: %s", type(exc).__name__)
            raise
        finally:
            db.close()

        ensure_additive_columns(engine)
        _BOOTSTRAPPED = True


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.bootstrap_if_empty and not _BOOTSTRAPPED:
        await asyncio.to_thread(_ensure_production_bootstrap)
    if settings.auto_create_schema:
        from .db_upgrade import ensure_additive_columns

        Base.metadata.create_all(bind=engine)
        ensure_additive_columns(engine)
    prewarm_task: asyncio.Task | None = None
    if settings.seed_demo_data and settings.env_name == "development":
        from .seed import seed_demo
        db = SessionLocal()
        try:
            seed_demo(db)
        finally:
            db.close()
        if "PYTEST_CURRENT_TEST" not in os.environ:
            async def _safe_prewarm() -> None:
                try:
                    from .voice.prewarm import prewarm_priority_catalog_audio

                    await prewarm_priority_catalog_audio(all_items=False, concurrency=3)
                except Exception as exc:
                    logging.getLogger("dineflow.voice.prewarm").warning("Startup voice prewarm skipped: %s", exc)

            prewarm_task = asyncio.create_task(_safe_prewarm())
    try:
        yield
    finally:
        if prewarm_task and not prewarm_task.done():
            prewarm_task.cancel()
        from .voice.providers import close_shared_http_client

        await close_shared_http_client()


app = FastAPI(
    title=settings.app_name,
    version="2.0.0",
    description="DineFlow 2.0 restaurant ordering, LiveTrack, QuickAssist, and DineFlow Pulse API",
    docs_url="/docs" if settings.docs_enabled and settings.env_name != "production" else None,
    redoc_url="/redoc" if settings.docs_enabled and settings.env_name != "production" else None,
    openapi_url="/openapi.json" if settings.docs_enabled and settings.env_name != "production" else None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Guest-Token", "X-Request-ID"],
    expose_headers=["ETag", "X-Request-ID"],
    max_age=600,
)

if settings.env_name != "development":
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.trusted_hosts)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    if settings.bootstrap_if_empty and not _BOOTSTRAPPED:
        await asyncio.to_thread(_ensure_production_bootstrap)
    rid = (request.headers.get("X-Request-ID") or uuid4().hex[:16]).strip()[:64]
    token = request_id_ctx.set(rid)
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.exception("Unhandled error %s %s (%.1f ms)", request.method, request.scope.get("path", ""), elapsed_ms)
        request_id_ctx.reset(token)
        raise

    elapsed_ms = (time.perf_counter() - start) * 1000
    # Use the raw routing scope path rather than request.url.path (Host-header safe).
    path = request.scope.get("path", "")
    response.headers.setdefault("X-Request-ID", rid)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if settings.env_name not in {"development", "dev", "local", "test", "testing"}:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if path not in {"/docs", "/redoc", "/openapi.json"}:
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
    if path.startswith(("/api/public/media/", "/api/public/voice/tts-audio/")):
        response.headers.setdefault("Cross-Origin-Resource-Policy", "cross-origin")
    if path.startswith(("/api/auth", "/api/customer", "/api/staff", "/api/manager", "/api/billing")):
        response.headers.setdefault("Cache-Control", "no-store")
    if path not in {"/health", "/health/ready", "/api/health", "/api/health/ready"}:
        logger.info("%s %s -> %s (%.1f ms)", request.method, path, response.status_code, elapsed_ms)
    request_id_ctx.reset(token)
    return response


@app.exception_handler(IntegrityError)
async def handle_integrity_error(_request: Request, exc: IntegrityError):
    logger.warning("Database integrity conflict: %s", type(exc).__name__)
    return JSONResponse(
        status_code=409,
        content={"detail": "A conflicting record or uniqueness rule prevented completing this request."},
    )


@app.exception_handler(SQLAlchemyError)
async def handle_database_error(request: Request, exc: SQLAlchemyError):
    rid = request_id_ctx.get("-")
    logger.exception("Database error [req=%s] on %s %s: %s", rid, request.method, request.scope.get("path", ""), type(exc).__name__)
    return JSONResponse(
        status_code=503,
        content={"detail": f"Restaurant database service is temporarily unavailable (reference: {rid})."},
    )


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, exc: Exception):
    rid = request_id_ctx.get("-")
    logger.exception("Unhandled exception [req=%s] on %s %s", rid, request.method, request.scope.get("path", ""))
    return JSONResponse(
        status_code=500,
        content={"detail": f"Internal server error (reference: {rid}). Please try again."},
    )


app.include_router(auth.router, prefix="/api")
app.include_router(public.router, prefix="/api")
app.include_router(voice.router, prefix="/api")
app.include_router(customer.router, prefix="/api")
app.include_router(staff.router, prefix="/api")
app.include_router(billing.router, prefix="/api")
app.include_router(manager.router, prefix="/api")


@app.get("/health", tags=["operations"])
@app.get("/api/health", tags=["operations"])
def health():
    return {"status": "ok", "service": "dineflow-api", "version": "2.0.0"}


@app.get("/health/ready", tags=["operations"])
@app.get("/api/health/ready", tags=["operations"])
def health_ready():
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        active_restaurants = db.query(Restaurant).filter(Restaurant.is_active.is_(True)).count()
        return JSONResponse(
            status_code=200 if active_restaurants > 0 else 503,
            content={
                "status": "ready" if active_restaurants > 0 else "degraded",
                "service": "dineflow-api",
                "database": "connected",
                "active_restaurants": active_restaurants,
            },
        )
    except Exception as exc:
        logger.warning("Readiness check failed: %s", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "service": "dineflow-api",
                "database": "unavailable",
                "active_restaurants": 0,
            },
        )
    finally:
        db.close()


@app.websocket("/ws/staff/{restaurant_id}")
async def staff_websocket(
    websocket: WebSocket,
    restaurant_id: int,
    ticket: str | None = Query(default=None),
):
    origin = websocket.headers.get("origin")
    if origin and not settings.is_allowed_origin(origin):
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

    await staff_hub.connect(restaurant_id, identity.role, websocket, staff_id=identity.staff_id)
    try:
        while True:
            try:
                # Clients may send lightweight keepalive messages. No client commands are trusted here.
                await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
            except asyncio.TimeoutError:
                await asyncio.wait_for(websocket.send_json({"type": "PING"}), timeout=3.0)
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        await staff_hub.disconnect(restaurant_id, websocket)


@app.websocket("/ws/customer/{session_id}")
async def customer_websocket(
    websocket: WebSocket,
    session_id: int,
    ticket: str | None = Query(default=None),
):
    origin = websocket.headers.get("origin")
    if origin and not settings.is_allowed_origin(origin):
        await websocket.close(code=1008)
        return
    if not ticket:
        await websocket.close(code=1008)
        return

    identity = await customer_ws_tickets.consume(ticket, session_id)
    if identity is None:
        await websocket.close(code=1008)
        return

    db = SessionLocal()
    try:
        session = db.query(DiningSession).filter_by(id=session_id, status="OPEN").first()
        participant = (
            db.query(SessionParticipant)
            .filter_by(session_id=session_id, customer_id=identity.customer_id)
            .first()
        )
        if not session or not participant or session.restaurant_id != identity.restaurant_id:
            await websocket.close(code=1008)
            return
    finally:
        db.close()

    await customer_hub.connect(session_id, websocket)
    try:
        while True:
            try:
                await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
            except asyncio.TimeoutError:
                await asyncio.wait_for(websocket.send_json({"type": "PING"}), timeout=3.0)
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        await customer_hub.disconnect(session_id, websocket)
