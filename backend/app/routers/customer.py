from __future__ import annotations

import hashlib
import json
import re

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..dependencies import Actor, require_roles
from ..models import (
    Customer,
    CustomerOrder,
    DiningSession,
    DiningTable,
    FoodReview,
    MenuItem,
    OrderItem,
    Restaurant,
    RestaurantTaxConfig,
    ServiceRequest,
    SessionParticipant,
    StaffUser,
)
from ..realtime import staff_hub
from ..schemas import FoodReviewCreateIn, OrderCreateIn, ServiceRequestIn, SessionCreateIn, SessionOut

router = APIRouter(prefix="/customer", tags=["customer"])
_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9._:-]{8,64}$")


def _table_number(db: Session, table_id: int) -> str:
    table = db.get(DiningTable, table_id)
    return table.table_number if table else "Unknown"


@router.post("/sessions", response_model=SessionOut)
def open_or_join_session(
    payload: SessionCreateIn,
    actor: Actor = Depends(require_roles("CUSTOMER")),
    db: Session = Depends(get_db),
):
    restaurant = db.query(Restaurant).filter_by(slug=payload.restaurant_slug, is_active=True).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    table_number = payload.table_number.strip().upper()
    table = db.query(DiningTable).filter_by(
        restaurant_id=restaurant.id, table_number=table_number, is_active=True
    ).first()
    if not table:
        raise HTTPException(status_code=404, detail="This table number is not active for the selected restaurant")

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
            # Concurrent join already inserted this customer as a participant.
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
    payload: OrderCreateIn,
    actor: Actor = Depends(require_roles("CUSTOMER")),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    if idempotency_key is not None:
        idempotency_key = idempotency_key.strip()
        if not _IDEMPOTENCY_RE.fullmatch(idempotency_key):
            raise HTTPException(status_code=422, detail="Idempotency-Key must be 8–64 safe characters")

    canonical_request = {
        "session_id": payload.session_id,
        "customer_note": payload.customer_note.strip(),
        "items": [
            {"menu_item_id": line.menu_item_id, "quantity": line.quantity, "note": line.note.strip()}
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

    menu_ids = {line.menu_item_id for line in payload.items}
    menu_items = db.query(MenuItem).filter(
        MenuItem.id.in_(menu_ids),
        MenuItem.restaurant_id == session.restaurant_id,
        MenuItem.is_available.is_(True),
    ).all()
    menu_by_id = {item.id: item for item in menu_items}
    if len(menu_by_id) != len(menu_ids):
        raise HTTPException(status_code=400, detail="One or more menu items are unavailable")

    total = sum(menu_by_id[line.menu_item_id].price_paise * line.quantity for line in payload.items)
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
        for line in payload.items:
            menu = menu_by_id[line.menu_item_id]
            db.add(OrderItem(
                order_id=order.id,
                menu_item_id=menu.id,
                item_name_snapshot=menu.name,
                food_type=menu.food_type,
                unit_price_paise=menu.price_paise,
                quantity=line.quantity,
                line_total_paise=menu.price_paise * line.quantity,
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
        roles={"KITCHEN", "WAITER", "MANAGER"},
    )
    return {
        "id": order.id,
        "status": order.status,
        "table_number": table_number,
        "total_paise": order.total_paise,
        "message": "Order sent to kitchen",
    }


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
            "items": [
                {
                    "id": item.id,
                    "menu_item_id": item.menu_item_id,
                    "item_name": item.item_name_snapshot,
                    "food_type": item.food_type,
                    "quantity": item.quantity,
                    "unit_price_paise": item.unit_price_paise,
                    "line_total_paise": item.line_total_paise,
                    "note": item.note,
                    "status": item.status,
                }
                for item in order.items
            ],
        }
        for order in orders
    ]


@router.post("/service-requests")
async def create_service_request(
    payload: ServiceRequestIn,
    actor: Actor = Depends(require_roles("CUSTOMER")),
    db: Session = Depends(get_db),
):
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
        ServiceRequest.status.in_(["PENDING", "ACCEPTED"]),
    ).first()
    if existing:
        return {"id": existing.id, "status": existing.status, "message": "Your request is already being handled"}

    request = ServiceRequest(
        restaurant_id=session.restaurant_id,
        table_id=session.table_id,
        session_id=session.id,
        customer_id=actor.subject_id,
        request_type=payload.request_type,
        note=payload.note.strip(),
        status="PENDING",
    )
    db.add(request)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(ServiceRequest).filter(
            ServiceRequest.session_id == session.id,
            ServiceRequest.customer_id == actor.subject_id,
            ServiceRequest.request_type == payload.request_type,
            ServiceRequest.status.in_(["PENDING", "ACCEPTED"]),
        ).first()
        if existing:
            return {"id": existing.id, "status": existing.status, "message": "Your request is already being handled"}
        raise HTTPException(status_code=409, detail="Could not create the service request. Please retry")

    db.refresh(request)
    table_number = _table_number(db, session.table_id)
    on_duty_count = db.query(StaffUser).filter_by(
        restaurant_id=session.restaurant_id,
        role="WAITER",
        is_active=True,
        is_on_duty=True,
    ).count()
    target_roles = {"WAITER", "MANAGER"} if on_duty_count else {"MANAGER"}
    await staff_hub.broadcast(
        session.restaurant_id,
        {
            "type": "WAITER_CALL",
            "request_id": request.id,
            "table_number": table_number,
            "request_type": request.request_type,
            "status": request.status,
        },
        roles=target_roles,
    )
    message = (
        "All on-duty waiters have been notified"
        if on_duty_count
        else "No waiters are currently on duty; the manager has been notified"
    )
    return {"id": request.id, "status": request.status, "message": message}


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
    waiter = db.get(StaffUser, request.assigned_waiter_id) if request.assigned_waiter_id else None
    return {
        "id": request.id,
        "status": request.status,
        "assigned_waiter": waiter.name if waiter else None,
        "request_type": request.request_type,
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
                "item_name": item.item_name_snapshot,
                "quantity": item.quantity,
                "unit_price_paise": item.unit_price_paise,
                "line_total_paise": line_total,
                "status": item.status,
            })
        if order_has_billable_item:
            active_orders_count += 1
    config = db.query(RestaurantTaxConfig).filter_by(restaurant_id=session.restaurant_id).first()
    cgst_bps = config.cgst_rate_bps if config else 0
    sgst_bps = config.sgst_rate_bps if config else 0
    cgst_paise = (subtotal * cgst_bps + 5000) // 10000
    sgst_paise = (subtotal * sgst_bps + 5000) // 10000
    table = db.get(DiningTable, session.table_id)
    return {
        "session_id": session.id,
        "restaurant_id": session.restaurant_id,
        "table_number": table.table_number if table else "—",
        "currency": "INR",
        "items": lines,
        "subtotal_paise": subtotal,
        "cgst_rate_bps": cgst_bps,
        "sgst_rate_bps": sgst_bps,
        "cgst_paise": cgst_paise,
        "sgst_paise": sgst_paise,
        "total_paise": subtotal + cgst_paise + sgst_paise,
        "tax_label": config.tax_label if config else "Tax configuration not set",
        "is_demo_tax_config": bool(config and "demo" in config.tax_label.casefold()),
        "orders_count": active_orders_count,
    }


@router.post("/reviews")
def create_food_review(
    payload: FoodReviewCreateIn,
    actor: Actor = Depends(require_roles("CUSTOMER")),
    db: Session = Depends(get_db),
):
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
    # Blend the new verified review into the locked aggregate instead of
    # discarding any imported/seeded rating history already on the menu item.
    old_count = max(0, int(item.review_count or 0))
    old_average_hundredths = max(0, int(item.average_rating or 0))
    new_count = old_count + 1
    item.average_rating = round((old_average_hundredths * old_count + payload.rating * 100) / new_count)
    item.review_count = new_count
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This order item has already been reviewed")
    db.refresh(review)
    return {
        "id": review.id,
        "message": "Thank you for sharing your review",
        "rating": review.rating,
        "is_verified": review.is_verified,
        "average_rating": item.average_rating / 100,
        "review_count": item.review_count,
    }
