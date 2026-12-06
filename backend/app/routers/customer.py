from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..dependencies import Actor, require_roles
from ..meal_periods import parse_meal_periods_json, resolve_menu_window
from ..response_cache import bump_restaurant_menu_version
from ..models import (
    Customer,
    CustomerOrder,
    DiningSession,
    DiningTable,
    FoodReview,
    Invoice,
    MenuCategory,
    MenuItem,
    OrderItem,
    Restaurant,
    RestaurantTaxConfig,
    ServiceRequest,
    SessionParticipant,
    StaffUser,
)
from ..money import compute_tax_breakdown
from ..rate_limit import client_ip, rate_limiter
from ..realtime import customer_hub, customer_ws_tickets, staff_hub
from ..schemas import (
    CustomerVoicePreferencesOut,
    CustomerVoicePreferencesUpdateIn,
    FoodReviewCreateIn,
    OrderCreateIn,
    ServiceRequestIn,
    SessionCreateIn,
    SessionOut,
)
from ..table_utils import resolve_restaurant_table
from ..voice.preferences import VoicePreferenceService

router = APIRouter(prefix="/customer", tags=["customer"])
_voice_prefs = VoicePreferenceService()
_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9._:-]{8,64}$")


def _table_number(db: Session, table_id: int) -> str:
    table = db.get(DiningTable, table_id)
    return table.table_number if table else "Unknown"


@router.post("/sessions", response_model=SessionOut)
def open_or_join_session(
    request: Request,
    payload: SessionCreateIn,
    actor: Actor = Depends(require_roles("CUSTOMER")),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"session-open:{actor.subject_id}:{client_ip(request)}", limit=30, window_seconds=60)
    restaurant = db.query(Restaurant).filter_by(slug=payload.restaurant_slug, is_active=True).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    table = resolve_restaurant_table(db, restaurant.id, payload.table_number)
    if not table:
        raise HTTPException(
            status_code=404,
            detail="Table number not found. Please check the number with your restaurant staff.",
        )

    session = (
        db.query(DiningSession)
        .filter_by(restaurant_id=restaurant.id, table_id=table.id, status="OPEN")
        .order_by(DiningSession.created_at.desc())
        .first()
    )
    if session is None:
        session = DiningSession(restaurant_id=restaurant.id, table_id=table.id, status="OPEN")
        db.add(session)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            session = (
                db.query(DiningSession)
                .filter_by(restaurant_id=restaurant.id, table_id=table.id, status="OPEN")
                .order_by(DiningSession.created_at.desc())
                .first()
            )
            if session is None:
                raise HTTPException(status_code=409, detail="Could not open a table session. Please retry")

    participant = db.query(SessionParticipant).filter_by(
        session_id=session.id, customer_id=actor.subject_id
    ).first()
    if participant is None:
        db.add(SessionParticipant(session_id=session.id, customer_id=actor.subject_id))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = db.query(SessionParticipant).filter_by(
                session_id=session.id, customer_id=actor.subject_id
            ).first()
            if existing is None:
                raise HTTPException(status_code=409, detail="Could not join table session. Please retry")
    else:
        db.commit()
    return SessionOut(
        id=session.id,
        restaurant_id=restaurant.id,
        table_id=table.id,
        table_number=table.table_number,
        status=session.status,
        created_at=session.created_at,
    )


@router.post("/orders")
async def create_order(
    request: Request,
    payload: OrderCreateIn,
    actor: Actor = Depends(require_roles("CUSTOMER")),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    rate_limiter.check(f"order-create:{actor.subject_id}:{client_ip(request)}", limit=25, window_seconds=60)
    if idempotency_key is not None:
        idempotency_key = idempotency_key.strip()
        if not _IDEMPOTENCY_RE.fullmatch(idempotency_key):
            raise HTTPException(status_code=422, detail="Idempotency-Key must be 8–64 safe characters")

    canonical_request = {
        "session_id": payload.session_id,
        "customer_note": payload.customer_note.strip(),
        "items": [
            {
                "menu_item_id": line.menu_item_id,
                "variant_id": line.variant_id,
                "quantity": line.quantity,
                "note": line.note.strip(),
            }
            for line in payload.items
        ],
    }
    request_fingerprint = hashlib.sha256(
        json.dumps(canonical_request, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()

    if idempotency_key:
        existing = db.query(CustomerOrder).filter_by(
            customer_id=actor.subject_id, idempotency_key=idempotency_key
        ).first()
        if existing:
            if existing.session_id != payload.session_id or existing.request_fingerprint != request_fingerprint:
                raise HTTPException(status_code=409, detail="Idempotency key was already used with a different order request")
            return {
                "id": existing.id,
                "status": existing.status,
                "table_number": _table_number(db, existing.table_id),
                "total_paise": existing.total_paise,
                "message": "Existing order returned for this request key",
            }

    session = db.query(DiningSession).filter_by(id=payload.session_id, status="OPEN").first()
    if not session:
        raise HTTPException(status_code=404, detail="Dining session is not active")
    participant = db.query(SessionParticipant).filter_by(
        session_id=session.id, customer_id=actor.subject_id
    ).first()
    if not participant:
        raise HTTPException(status_code=403, detail="You are not a participant in this table session")

    restaurant = db.get(Restaurant, session.restaurant_id)
    if not restaurant or not restaurant.is_active:
        raise HTTPException(status_code=404, detail="Restaurant is not active")
    window = resolve_menu_window(db, restaurant)

    menu_ids = {line.menu_item_id for line in payload.items}
    menu_items = (
        db.query(MenuItem)
        .options(selectinload(MenuItem.variants))
        .join(MenuCategory, MenuCategory.id == MenuItem.category_id)
        .filter(
            MenuItem.id.in_(menu_ids),
            MenuItem.restaurant_id == session.restaurant_id,
            MenuItem.is_archived.is_(False),
            MenuCategory.is_active.is_(True),
        )
        .all()
    )
    menu_by_id = {item.id: item for item in menu_items}
    if len(menu_by_id) != len(menu_ids):
        raise HTTPException(status_code=400, detail="One or more menu items are unavailable")

    active_period_key = window.active_period.period_key if window.active_period else None
    resolved_lines: list[tuple[object, MenuItem, int, int | None, str]] = []
    for line in payload.items:
        menu = menu_by_id[line.menu_item_id]
        if menu.availability_status == "OUT_OF_STOCK":
            raise HTTPException(status_code=409, detail=f"{menu.name} is currently out of stock")
        if (
            menu.availability_status != "AVAILABLE"
            or not menu.is_available
            or menu.food_type not in {"VEG", "NON_VEG"}
            or not menu.dietary_verified
        ):
            raise HTTPException(status_code=400, detail=f"{menu.name} is currently unavailable")

        if not menu.is_all_day:
            periods = parse_meal_periods_json(menu.meal_periods)
            if active_period_key is None:
                raise HTTPException(status_code=409, detail=f"{menu.name} is not available outside dining hours")
            if active_period_key not in periods:
                raise HTTPException(
                    status_code=409,
                    detail=f"{menu.name} is not available during {window.active_period.label}",
                )

        variants = [v for v in (menu.variants or [])]
        selected_variant = None
        if line.variant_id is not None:
            selected_variant = next((v for v in variants if v.id == line.variant_id), None)
            if not selected_variant or not selected_variant.is_available:
                raise HTTPException(status_code=409, detail=f"Selected option for {menu.name} is currently unavailable")
        elif variants:
            available_variants = [v for v in variants if v.is_available]
            if not available_variants:
                raise HTTPException(status_code=409, detail=f"{menu.name} has no available options right now")
            selected_variant = next((v for v in available_variants if v.is_default), available_variants[0])

        effective_price = (
            selected_variant.price_paise
            if selected_variant is not None and selected_variant.price_paise is not None
            else menu.price_paise
        )
        if effective_price is None:
            raise HTTPException(
                status_code=409,
                detail=f"{menu.name}: Price to be confirmed — ordering opens once staff enters a price",
            )
        variant_id = selected_variant.id if selected_variant is not None else None
        variant_label = selected_variant.label if selected_variant is not None else ""
        resolved_lines.append((line, menu, int(effective_price), variant_id, variant_label))

    total = sum(unit_price * line.quantity for line, _, unit_price, _, _ in resolved_lines)
    if total > 500_000_000:
        raise HTTPException(status_code=422, detail="Order total exceeds the supported limit")

    order = CustomerOrder(
        restaurant_id=session.restaurant_id,
        table_id=session.table_id,
        session_id=session.id,
        customer_id=actor.subject_id,
        customer_note=payload.customer_note.strip(),
        total_paise=total,
        idempotency_key=idempotency_key,
        request_fingerprint=request_fingerprint if idempotency_key else None,
    )

    try:
        db.add(order)
        db.flush()
        for line, menu, unit_price, variant_id, variant_label in resolved_lines:
            db.add(OrderItem(
                order_id=order.id,
                menu_item_id=menu.id,
                variant_id=variant_id,
                item_name_snapshot=menu.name,
                variant_label_snapshot=variant_label,
                food_type=menu.food_type,
                unit_price_paise=unit_price,
                quantity=line.quantity,
                line_total_paise=unit_price * line.quantity,
                note=line.note.strip(),
            ))
        db.commit()
    except IntegrityError:
        db.rollback()
        if idempotency_key:
            existing = db.query(CustomerOrder).filter_by(
                customer_id=actor.subject_id, idempotency_key=idempotency_key
            ).first()
            if existing and existing.session_id == payload.session_id and existing.request_fingerprint == request_fingerprint:
                return {
                    "id": existing.id,
                    "status": existing.status,
                    "table_number": _table_number(db, existing.table_id),
                    "total_paise": existing.total_paise,
                    "message": "Existing order returned for this request key",
                }
        raise HTTPException(status_code=409, detail="Order could not be saved safely. Please retry")

    db.refresh(order)
    table_number = _table_number(db, session.table_id)
    await staff_hub.broadcast(
        session.restaurant_id,
        {"type": "ORDER_PLACED", "order_id": order.id, "table_number": table_number},
        roles={"KITCHEN", "WAITER", "MANAGER", "CASHIER"},
    )
    await customer_hub.broadcast(
        session.id,
        {
            "type": "ORDER_PLACED",
            "order_id": order.id,
            "order_status": order.status,
            "table_number": table_number,
        },
    )
    return {
        "id": order.id,
        "status": order.status,
        "table_number": table_number,
        "total_paise": order.total_paise,
        "created_at": order.created_at,
        "message": "Order sent to kitchen",
    }


@router.post("/ws-ticket")
async def create_customer_ws_ticket(
    session_id: int = Query(gt=0),
    actor: Actor = Depends(require_roles("CUSTOMER")),
    db: Session = Depends(get_db),
):
    session = db.query(DiningSession).filter_by(id=session_id, status="OPEN").first()
    if not session:
        raise HTTPException(status_code=404, detail="Dining session is not active")
    participant = db.query(SessionParticipant).filter_by(
        session_id=session.id, customer_id=actor.subject_id
    ).first()
    if not participant:
        raise HTTPException(status_code=403, detail="You are not part of this table session")
    ticket = await customer_ws_tickets.issue(actor.subject_id, session.id, session.restaurant_id)
    return {"ticket": ticket, "expires_in": 30}


@router.get("/sessions/{session_id}/orders")
def list_session_orders(
    session_id: int,
    actor: Actor = Depends(require_roles("CUSTOMER")),
    db: Session = Depends(get_db),
):
    session = db.get(DiningSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Dining session not found")
    participant = db.query(SessionParticipant).filter_by(
        session_id=session.id, customer_id=actor.subject_id
    ).first()
    if not participant:
        raise HTTPException(status_code=403, detail="You are not part of this table session")
    orders = (
        db.query(CustomerOrder)
        .options(selectinload(CustomerOrder.items))
        .filter(CustomerOrder.session_id == session.id)
        .order_by(CustomerOrder.created_at.desc())
        .limit(100)
        .all()
    )
    table_number = _table_number(db, session.table_id)
    return [
        {
            "id": order.id,
            "table_number": table_number,
            "status": order.status,
            "total_paise": order.total_paise,
            "customer_note": order.customer_note,
            "created_at": order.created_at,
            "updated_at": order.updated_at,
            "accepted_at": order.accepted_at,
            "preparing_at": order.preparing_at,
            "ready_at": order.ready_at,
            "served_at": order.served_at,
            "completed_at": order.completed_at,
            "cancelled_at": order.cancelled_at,
            "items": [
                {
                    "id": item.id,
                    "menu_item_id": item.menu_item_id,
                    "variant_id": item.variant_id,
                    "variant_label": item.variant_label_snapshot or "",
                    "item_name": item.item_name_snapshot,
                    "food_type": item.food_type,
                    "quantity": item.quantity,
                    "unit_price_paise": item.unit_price_paise,
                    "line_total_paise": item.line_total_paise,
                    "note": item.note,
                    "status": item.status,
                    "accepted_at": item.accepted_at,
                    "preparing_at": item.preparing_at,
                    "ready_at": item.ready_at,
                    "completed_at": item.completed_at,
                }
                for item in order.items
            ],
        }
        for order in orders
    ]


@router.post("/service-requests")
async def create_service_request(
    payload: ServiceRequestIn,
    http_request: Request,
    actor: Actor = Depends(require_roles("CUSTOMER")),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"service-req:{actor.subject_id}:{client_ip(http_request)}", limit=40, window_seconds=120)
    session = db.query(DiningSession).filter_by(id=payload.session_id, status="OPEN").first()
    if not session:
        raise HTTPException(status_code=404, detail="Dining session is not active")
    participant = db.query(SessionParticipant).filter_by(
        session_id=session.id, customer_id=actor.subject_id
    ).first()
    if not participant:
        raise HTTPException(status_code=403, detail="You are not part of this table session")

    existing = db.query(ServiceRequest).filter(
        ServiceRequest.session_id == session.id,
        ServiceRequest.customer_id == actor.subject_id,
        ServiceRequest.request_type == payload.request_type,
        ServiceRequest.status.in_(["PENDING", "ACCEPTED", "IN_PROGRESS"]),
    ).first()
    if existing:
        waiter = db.get(StaffUser, existing.assigned_waiter_id) if existing.assigned_waiter_id else None
        return {
            "id": existing.id,
            "status": existing.status,
            "request_type": existing.request_type,
            "assigned_waiter": waiter.name if waiter else None,
            "created_at": existing.created_at,
            "already_open": True,
            "message": "Your request is already being handled",
        }

    request_row = ServiceRequest(
        restaurant_id=session.restaurant_id,
        table_id=session.table_id,
        session_id=session.id,
        customer_id=actor.subject_id,
        request_type=payload.request_type,
        note=payload.note.strip(),
        status="PENDING",
    )
    db.add(request_row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(ServiceRequest).filter(
            ServiceRequest.session_id == session.id,
            ServiceRequest.customer_id == actor.subject_id,
            ServiceRequest.request_type == payload.request_type,
            ServiceRequest.status.in_(["PENDING", "ACCEPTED", "IN_PROGRESS"]),
        ).first()
        if existing:
            return {
                "id": existing.id,
                "status": existing.status,
                "request_type": existing.request_type,
                "already_open": True,
                "message": "Your request is already being handled",
            }
        raise HTTPException(status_code=409, detail="Could not create the service request. Please retry")

    db.refresh(request_row)
    table_number = _table_number(db, session.table_id)
    on_duty_count = db.query(StaffUser).filter_by(
        restaurant_id=session.restaurant_id,
        role="WAITER",
        is_active=True,
        is_on_duty=True,
    ).count()
    target_roles = {"WAITER", "MANAGER"} if on_duty_count else {"MANAGER", "CASHIER"}
    await staff_hub.broadcast(
        session.restaurant_id,
        {
            "type": "WAITER_CALL",
            "request_id": request_row.id,
            "table_number": table_number,
            "request_type": request_row.request_type,
            "status": request_row.status,
        },
        roles=target_roles,
    )
    await customer_hub.broadcast(
        session.id,
        {
            "type": "SERVICE_REQUEST_UPDATED",
            "request_id": request_row.id,
            "request_type": request_row.request_type,
            "status": request_row.status,
        },
    )
    message = (
        "All on-duty waiters have been notified"
        if on_duty_count
        else "No waiters are currently on duty; the manager and cashier have been notified"
    )
    return {
        "id": request_row.id,
        "status": request_row.status,
        "request_type": request_row.request_type,
        "assigned_waiter": None,
        "created_at": request_row.created_at,
        "already_open": False,
        "message": message,
    }


@router.get("/sessions/{session_id}/service-requests")
def list_session_service_requests(
    session_id: int,
    actor: Actor = Depends(require_roles("CUSTOMER")),
    db: Session = Depends(get_db),
):
    session = db.get(DiningSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Dining session not found")
    participant = db.query(SessionParticipant).filter_by(
        session_id=session.id, customer_id=actor.subject_id
    ).first()
    if not participant:
        raise HTTPException(status_code=403, detail="You are not part of this table session")
    rows = (
        db.query(ServiceRequest, StaffUser.name.label("waiter_name"))
        .outerjoin(StaffUser, StaffUser.id == ServiceRequest.assigned_waiter_id)
        .filter(
            ServiceRequest.session_id == session.id,
            ServiceRequest.customer_id == actor.subject_id,
        )
        .order_by(ServiceRequest.created_at.desc())
        .limit(30)
        .all()
    )
    table_number = _table_number(db, session.table_id)
    return [
        {
            "id": req.id,
            "table_number": table_number,
            "request_type": req.request_type,
            "note": req.note,
            "status": req.status,
            "assigned_waiter": waiter_name,
            "created_at": req.created_at,
            "accepted_at": req.accepted_at,
            "in_progress_at": req.in_progress_at,
            "completed_at": req.completed_at,
        }
        for req, waiter_name in rows
    ]


@router.get("/service-requests/{request_id}")
def get_service_request_status(
    request_id: int,
    actor: Actor = Depends(require_roles("CUSTOMER")),
    db: Session = Depends(get_db),
):
    request = db.query(ServiceRequest).filter_by(id=request_id).first()
    if not request:
        raise HTTPException(status_code=404, detail="Service request not found")
    participant = db.query(SessionParticipant).filter_by(
        session_id=request.session_id, customer_id=actor.subject_id
    ).first()
    if not participant:
        raise HTTPException(status_code=403, detail="You are not part of this table session")
    if request.customer_id != actor.subject_id:
        raise HTTPException(status_code=403, detail="You can only view status for your own assistance request")
    waiter = db.get(StaffUser, request.assigned_waiter_id) if request.assigned_waiter_id else None
    return {
        "id": request.id,
        "status": request.status,
        "assigned_waiter": waiter.name if waiter else None,
        "request_type": request.request_type,
        "note": request.note,
        "created_at": request.created_at,
        "accepted_at": request.accepted_at,
        "in_progress_at": request.in_progress_at,
        "completed_at": request.completed_at,
    }


@router.get("/sessions/{session_id}/bill")
def get_session_bill(
    session_id: int,
    actor: Actor = Depends(require_roles("CUSTOMER")),
    db: Session = Depends(get_db),
):
    session = db.query(DiningSession).filter_by(id=session_id, status="OPEN").first()
    if not session:
        raise HTTPException(status_code=404, detail="Dining session is not active")
    participant = db.query(SessionParticipant).filter_by(session_id=session.id, customer_id=actor.subject_id).first()
    if not participant:
        raise HTTPException(status_code=403, detail="You are not part of this table session")
    orders = (
        db.query(CustomerOrder)
        .options(selectinload(CustomerOrder.items))
        .filter(CustomerOrder.session_id == session.id, CustomerOrder.status != "CANCELLED")
        .order_by(CustomerOrder.created_at.asc())
        .all()
    )
    lines = []
    subtotal = 0
    active_orders_count = 0
    for order in orders:
        order_has_billable_item = False
        for item in order.items:
            if item.status == "CANCELLED":
                continue
            order_has_billable_item = True
            line_total = int(item.line_total_paise)
            subtotal += line_total
            lines.append({
                "order_id": order.id,
                "item_id": item.id,
                "menu_item_id": item.menu_item_id,
                "variant_id": item.variant_id,
                "variant_label": item.variant_label_snapshot or "",
                "item_name": item.item_name_snapshot,
                "quantity": item.quantity,
                "unit_price_paise": item.unit_price_paise,
                "line_total_paise": line_total,
                "status": item.status,
            })
        if order_has_billable_item:
            active_orders_count += 1
    restaurant = db.get(Restaurant, session.restaurant_id)
    config = db.query(RestaurantTaxConfig).filter_by(restaurant_id=session.restaurant_id).first()
    cgst_bps = config.cgst_rate_bps if config else 0
    sgst_bps = config.sgst_rate_bps if config else 0
    tax_inclusive = bool(config.tax_inclusive) if config else False
    table = db.get(DiningTable, session.table_id)
    session_invoices = (
        db.query(Invoice)
        .options(selectinload(Invoice.items))
        .filter(Invoice.session_id == session.id, Invoice.payment_status != "VOID")
        .order_by(Invoice.created_at.desc())
        .all()
    )
    discount_paise = sum(inv.discount_paise for inv in session_invoices)
    additional_charge_paise = sum(inv.additional_charge_paise for inv in session_invoices)
    if session_invoices and len(session_invoices) == 1 and len(lines) == len(session_invoices[0].items):
        # Reflect cashier-issued immutable invoice amounts when all session items are on the finalized invoice.
        inv0 = session_invoices[0]
        cgst_paise = inv0.cgst_paise
        sgst_paise = inv0.sgst_paise
        total_paise = inv0.total_paise
        tax_inclusive = bool(inv0.tax_inclusive_snapshot)
    else:
        tax_calc = compute_tax_breakdown(
            subtotal_paise=subtotal,
            discount_paise=discount_paise,
            additional_charge_paise=additional_charge_paise,
            cgst_rate_bps=cgst_bps,
            sgst_rate_bps=sgst_bps,
            tax_inclusive=tax_inclusive,
        )
        cgst_paise = tax_calc["cgst_paise"]
        sgst_paise = tax_calc["sgst_paise"]
        total_paise = tax_calc["total_paise"]

    return {
        "session_id": session.id,
        "restaurant_id": session.restaurant_id,
        "restaurant_name": restaurant.name if restaurant else "DineFlow",
        "restaurant_display_name": (restaurant.display_name or restaurant.name) if restaurant else "DineFlow",
        "table_number": table.table_number if table else "—",
        "currency": "INR",
        "items": lines,
        "subtotal_paise": subtotal,
        "discount_paise": discount_paise,
        "additional_charge_paise": additional_charge_paise,
        "cgst_rate_bps": cgst_bps,
        "sgst_rate_bps": sgst_bps,
        "cgst_paise": cgst_paise,
        "sgst_paise": sgst_paise,
        "tax_inclusive": tax_inclusive,
        "total_paise": total_paise,
        "tax_label": config.tax_label if config else "Tax configuration not set",
        "is_demo_tax_config": bool(config and "demo" in config.tax_label.casefold()),
        "orders_count": active_orders_count,
        "invoices": [
            {
                "id": inv.id,
                "invoice_number": inv.invoice_number,
                "payment_status": inv.payment_status,
                "total_paise": inv.total_paise,
            }
            for inv in session_invoices
        ],
    }


@router.post("/reviews")
def create_food_review(
    request: Request,
    payload: FoodReviewCreateIn,
    actor: Actor = Depends(require_roles("CUSTOMER")),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"food-review:{actor.subject_id}:{client_ip(request)}", limit=20, window_seconds=60)
    item = (
        db.query(MenuItem)
        .join(Restaurant, Restaurant.id == MenuItem.restaurant_id)
        .filter(MenuItem.id == payload.menu_item_id, Restaurant.is_active.is_(True))
        .with_for_update()
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    eligible_item = (
        db.query(OrderItem)
        .join(CustomerOrder, CustomerOrder.id == OrderItem.order_id)
        .outerjoin(FoodReview, FoodReview.order_item_id == OrderItem.id)
        .filter(
            CustomerOrder.customer_id == actor.subject_id,
            CustomerOrder.restaurant_id == item.restaurant_id,
            CustomerOrder.status != "CANCELLED",
            OrderItem.status != "CANCELLED",
            OrderItem.menu_item_id == item.id,
            FoodReview.id.is_(None),
        )
        .order_by(CustomerOrder.created_at.desc())
        .first()
    )
    if eligible_item is None:
        raise HTTPException(status_code=409, detail="A review is available only after ordering this dish, and each ordered line can be reviewed once")
    customer = db.get(Customer, actor.subject_id)
    review = FoodReview(
        restaurant_id=item.restaurant_id,
        menu_item_id=item.id,
        customer_id=actor.subject_id,
        order_item_id=eligible_item.id,
        reviewer_name=customer.name if customer else "DineFlow diner",
        rating=payload.rating,
        spice_feedback=payload.spice_feedback,
        comment=payload.comment.strip(),
        is_verified=True,
        is_visible=True,
    )
    db.add(review)
    db.flush()
    agg = (
        db.query(func.count(FoodReview.id), func.coalesce(func.sum(FoodReview.rating), 0))
        .filter(FoodReview.menu_item_id == item.id, FoodReview.is_visible.is_(True))
        .one()
    )
    total_reviews = int(agg[0] or 0)
    total_stars = int(agg[1] or 0)
    item.review_count = total_reviews
    item.average_rating = round((total_stars * 100) / total_reviews) if total_reviews else 0
    item.updated_at = datetime.now(timezone.utc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This order item has already been reviewed")
    bump_restaurant_menu_version(item.restaurant_id)
    db.refresh(review)
    return {
        "id": review.id,
        "message": "Thank you for sharing your review",
        "rating": review.rating,
        "is_verified": review.is_verified,
        "average_rating": item.average_rating / 100,
        "review_count": item.review_count,
    }


@router.get("/voice-preferences", response_model=CustomerVoicePreferencesOut)
def get_customer_voice_preferences(
    actor: Actor = Depends(require_roles("CUSTOMER")),
    db: Session = Depends(get_db),
):
    customer = db.get(Customer, actor.subject_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer account not found")
    return _voice_prefs.serialize(customer)


@router.put("/voice-preferences", response_model=CustomerVoicePreferencesOut)
def update_customer_voice_preferences(
    payload: CustomerVoicePreferencesUpdateIn,
    actor: Actor = Depends(require_roles("CUSTOMER")),
    db: Session = Depends(get_db),
):
    customer = db.get(Customer, actor.subject_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer account not found")
    return _voice_prefs.update(db, customer, payload)
