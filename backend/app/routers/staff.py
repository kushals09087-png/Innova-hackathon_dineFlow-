from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import exists, select, update
from sqlalchemy.orm import Session, aliased, selectinload
from ..audit import record_menu_audit
from ..database import get_db
from ..dependencies import Actor, require_roles
from ..meal_periods import parse_meal_periods_json
from ..models import (
    CustomerOrder,
    DiningSession,
    DiningTable,
    MenuAvailabilityRequest,
    MenuCategory,
    MenuItem,
    OrderItem,
    Restaurant,
    ServiceRequest,
    StaffUser,
)
from ..schemas import (
    DutyUpdateIn,
    MenuAvailabilityRequestCreateIn,
    MenuAvailabilityRequestOut,
    MenuAvailabilityRequestReviewIn,
    ServiceRequestHandoverIn,
    StatusUpdateIn,
)
from ..realtime import customer_hub, staff_hub
from ..response_cache import bump_restaurant_menu_version

router = APIRouter(prefix="/staff", tags=["staff and kitchen"])


def serialise_order(order: CustomerOrder, table_number: str, items=None, waiter_names: dict[int, str] | None = None):
    chosen = items if items is not None else order.items
    names_map = waiter_names or {}
    return {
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
                "delivered_by_waiter_id": item.delivered_by_waiter_id,
                "delivered_by_waiter": names_map.get(item.delivered_by_waiter_id) if item.delivered_by_waiter_id else None,
                "accepted_at": item.accepted_at,
                "preparing_at": item.preparing_at,
                "ready_at": item.ready_at,
                "completed_at": item.completed_at,
            }
            for item in chosen
        ],
    }


@router.get("/me")
def staff_me(actor: Actor = Depends(require_roles("MANAGER", "CASHIER", "WAITER", "KITCHEN")), db: Session = Depends(get_db)):
    user = db.get(StaffUser, actor.subject_id)
    restaurant = db.get(Restaurant, actor.restaurant_id)
    r_name = restaurant.name if restaurant else "DineFlow Restaurant"
    r_display = (restaurant.display_name or restaurant.name) if restaurant else r_name
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "restaurant_id": user.restaurant_id,
        "restaurant_name": r_name,
        "restaurant_display_name": r_display,
        "hide_unavailable_items": bool(restaurant.hide_unavailable_items) if restaurant else False,
        "is_on_duty": user.is_on_duty,
    }


@router.put("/duty")
async def set_duty(payload: DutyUpdateIn, actor: Actor = Depends(require_roles("WAITER")), db: Session = Depends(get_db)):
    user = db.get(StaffUser, actor.subject_id)
    user.is_on_duty = payload.is_on_duty
    db.commit()
    await staff_hub.broadcast(
        actor.restaurant_id,
        {"type": "WAITER_DUTY_UPDATED", "waiter_id": user.id, "is_on_duty": user.is_on_duty},
        roles={"MANAGER", "WAITER"},
    )
    if not user.is_on_duty:
        await staff_hub.close_staff(actor.restaurant_id, user.id)
    return {"is_on_duty": user.is_on_duty}


@router.get("/service-requests")
def list_service_requests(
    include_completed: bool = False,
    actor: Actor = Depends(require_roles("WAITER", "MANAGER", "CASHIER")),
    db: Session = Depends(get_db),
):
    allowed_statuses = (
        ["PENDING", "ACCEPTED", "IN_PROGRESS", "COMPLETED"]
        if include_completed
        else ["PENDING", "ACCEPTED", "IN_PROGRESS"]
    )
    query = db.query(
        ServiceRequest,
        DiningTable.table_number,
        StaffUser.name.label("assigned_waiter_name"),
    ).join(DiningTable, DiningTable.id == ServiceRequest.table_id).outerjoin(
        StaffUser, StaffUser.id == ServiceRequest.assigned_waiter_id
    ).filter(
        ServiceRequest.restaurant_id == actor.restaurant_id,
        ServiceRequest.status.in_(allowed_statuses),
    )
    if actor.role == "WAITER":
        waiter = db.get(StaffUser, actor.subject_id)
        if waiter.is_on_duty:
            query = query.filter(
                (ServiceRequest.status == "PENDING")
                | (ServiceRequest.assigned_waiter_id == actor.subject_id)
            )
        else:
            query = query.filter(ServiceRequest.assigned_waiter_id == actor.subject_id)
    rows = query.order_by(ServiceRequest.created_at.asc()).limit(200).all()
    return [
        {
            "id": req.id,
            "table_number": table_number,
            "request_type": req.request_type,
            "note": req.note,
            "status": req.status,
            "assigned_waiter": assigned_waiter_name,
            "created_at": req.created_at,
            "accepted_at": req.accepted_at,
            "in_progress_at": req.in_progress_at,
            "completed_at": req.completed_at,
        }
        for req, table_number, assigned_waiter_name in rows
    ]


@router.post("/service-requests/{request_id}/claim")
async def claim_service_request(request_id: int, actor: Actor = Depends(require_roles("WAITER")), db: Session = Depends(get_db)):
    waiter = db.get(StaffUser, actor.subject_id)
    if not waiter.is_on_duty:
        raise HTTPException(status_code=409, detail="Go on duty before accepting waiter requests")
    waiter_is_available = exists(select(StaffUser.id).where(
        StaffUser.id == actor.subject_id,
        StaffUser.restaurant_id == actor.restaurant_id,
        StaffUser.role == "WAITER",
        StaffUser.is_active.is_(True),
        StaffUser.is_on_duty.is_(True),
    ))
    result = db.execute(update(ServiceRequest).where(
        ServiceRequest.id == request_id,
        ServiceRequest.restaurant_id == actor.restaurant_id,
        ServiceRequest.status == "PENDING",
        ServiceRequest.assigned_waiter_id.is_(None),
        waiter_is_available,
    ).values(status="ACCEPTED", assigned_waiter_id=actor.subject_id, accepted_at=datetime.now(timezone.utc)))
    db.commit()
    if result.rowcount != 1:
        current_waiter = db.get(StaffUser, actor.subject_id)
        if not current_waiter or not current_waiter.is_active or not current_waiter.is_on_duty:
            raise HTTPException(status_code=409, detail="You must be an active on-duty waiter to accept requests")
        raise HTTPException(status_code=409, detail="This request has already been accepted or is no longer available")
    req = db.get(ServiceRequest, request_id)
    table = db.get(DiningTable, req.table_id)
    await staff_hub.broadcast(
        actor.restaurant_id,
        {
            "type": "WAITER_REQUEST_CLAIMED",
            "request_id": req.id,
            "table_number": table.table_number,
            "waiter_name": waiter.name,
            "status": req.status,
        },
        roles={"WAITER", "MANAGER", "CASHIER"},
    )
    await customer_hub.broadcast(
        req.session_id,
        {
            "type": "SERVICE_REQUEST_UPDATED",
            "request_id": req.id,
            "request_type": req.request_type,
            "status": req.status,
            "assigned_waiter": waiter.name,
        },
    )
    return {"id": req.id, "status": req.status, "table_number": table.table_number, "assigned_waiter": waiter.name}


@router.post("/service-requests/{request_id}/in-progress")
async def start_service_request(
    request_id: int,
    actor: Actor = Depends(require_roles("WAITER", "MANAGER")),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    conditions = [
        ServiceRequest.id == request_id,
        ServiceRequest.restaurant_id == actor.restaurant_id,
    ]
    if actor.role == "WAITER":
        waiter = db.get(StaffUser, actor.subject_id)
        if not waiter or not waiter.is_on_duty:
            raise HTTPException(status_code=409, detail="Go on duty before updating service requests")
        conditions.extend([
            ServiceRequest.status == "ACCEPTED",
            ServiceRequest.assigned_waiter_id == actor.subject_id,
        ])
    else:
        conditions.append(ServiceRequest.status.in_(["PENDING", "ACCEPTED"]))

    req_before = db.query(ServiceRequest).filter_by(id=request_id, restaurant_id=actor.restaurant_id).first()
    if not req_before:
        raise HTTPException(status_code=404, detail="Service request not found")

    values: dict = {"status": "IN_PROGRESS", "in_progress_at": now}
    if req_before.accepted_at is None:
        values["accepted_at"] = now

    result = db.execute(update(ServiceRequest).where(*conditions).values(**values))
    db.commit()
    if result.rowcount != 1:
        req = db.query(ServiceRequest).filter_by(id=request_id, restaurant_id=actor.restaurant_id).first()
        if not req:
            raise HTTPException(status_code=404, detail="Service request not found")
        if actor.role == "WAITER" and req.assigned_waiter_id != actor.subject_id:
            raise HTTPException(status_code=403, detail="Only the waiter who accepted this request can start it")
        raise HTTPException(status_code=409, detail="Request must be accepted before moving to In Progress")

    req = db.get(ServiceRequest, request_id)
    table = db.get(DiningTable, req.table_id)
    waiter_obj = db.get(StaffUser, req.assigned_waiter_id) if req.assigned_waiter_id else None
    waiter_name = waiter_obj.name if waiter_obj else None
    await staff_hub.broadcast(
        actor.restaurant_id,
        {
            "type": "WAITER_REQUEST_IN_PROGRESS",
            "request_id": req.id,
            "table_number": table.table_number if table else "—",
            "status": "IN_PROGRESS",
        },
        roles={"WAITER", "MANAGER", "CASHIER"},
    )
    await customer_hub.broadcast(
        req.session_id,
        {
            "type": "SERVICE_REQUEST_UPDATED",
            "request_id": req.id,
            "request_type": req.request_type,
            "status": "IN_PROGRESS",
            "assigned_waiter": waiter_name,
        },
    )
    return {"id": req.id, "status": "IN_PROGRESS"}


@router.post("/service-requests/{request_id}/complete")
async def complete_service_request(request_id: int, actor: Actor = Depends(require_roles("WAITER", "MANAGER")), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    conditions = [
        ServiceRequest.id == request_id,
        ServiceRequest.restaurant_id == actor.restaurant_id,
    ]
    if actor.role == "WAITER":
        conditions.extend([
            ServiceRequest.status.in_(["ACCEPTED", "IN_PROGRESS"]),
            ServiceRequest.assigned_waiter_id == actor.subject_id,
        ])
    else:
        # Managers can resolve accepted, in-progress, or fallback pending requests when no waiter is on duty.
        conditions.append(ServiceRequest.status.in_(["PENDING", "ACCEPTED", "IN_PROGRESS"]))

    result = db.execute(update(ServiceRequest).where(*conditions).values(
        status="COMPLETED", completed_at=now
    ))
    db.commit()
    if result.rowcount != 1:
        req = db.query(ServiceRequest).filter_by(id=request_id, restaurant_id=actor.restaurant_id).first()
        if not req:
            raise HTTPException(status_code=404, detail="Service request not found")
        if actor.role == "WAITER" and req.assigned_waiter_id != actor.subject_id:
            raise HTTPException(status_code=403, detail="Only the waiter who accepted this request can complete it")
        raise HTTPException(status_code=409, detail="Only open requests can be completed")
    req = db.get(ServiceRequest, request_id)
    waiter_obj = db.get(StaffUser, req.assigned_waiter_id) if req and req.assigned_waiter_id else None
    await staff_hub.broadcast(
        actor.restaurant_id,
        {"type": "WAITER_REQUEST_COMPLETED", "request_id": request_id},
        roles={"WAITER", "MANAGER", "CASHIER"},
    )
    if req:
        await customer_hub.broadcast(
            req.session_id,
            {
                "type": "SERVICE_REQUEST_UPDATED",
                "request_id": req.id,
                "request_type": req.request_type,
                "status": "COMPLETED",
                "assigned_waiter": waiter_obj.name if waiter_obj else None,
            },
        )
    return {"id": request_id, "status": "COMPLETED"}


@router.get("/waiters/on-duty")
def list_on_duty_waiters(
    actor: Actor = Depends(require_roles("WAITER", "MANAGER")),
    db: Session = Depends(get_db),
):
    waiters = (
        db.query(StaffUser)
        .filter(
            StaffUser.restaurant_id == actor.restaurant_id,
            StaffUser.role == "WAITER",
            StaffUser.is_active.is_(True),
        )
        .order_by(StaffUser.is_on_duty.desc(), StaffUser.name.asc())
        .all()
    )
    return [
        {
            "id": w.id,
            "name": w.name,
            "email": w.email,
            "is_on_duty": bool(w.is_on_duty),
            "is_self": w.id == actor.subject_id,
        }
        for w in waiters
    ]


@router.post("/service-requests/{request_id}/handover")
async def handover_service_request(
    request_id: int,
    payload: ServiceRequestHandoverIn,
    actor: Actor = Depends(require_roles("WAITER", "MANAGER")),
    db: Session = Depends(get_db),
):
    req = db.query(ServiceRequest).filter_by(
        id=request_id, restaurant_id=actor.restaurant_id
    ).first()
    if not req:
        raise HTTPException(status_code=404, detail="Service request not found")
    if req.status not in {"PENDING", "ACCEPTED", "IN_PROGRESS"}:
        raise HTTPException(status_code=409, detail="Only open requests can be handed over")
    if actor.role == "WAITER" and req.assigned_waiter_id != actor.subject_id:
        raise HTTPException(status_code=403, detail="You can only hand over requests assigned to you")

    target_waiter = db.query(StaffUser).filter_by(
        id=payload.target_waiter_id,
        restaurant_id=actor.restaurant_id,
        role="WAITER",
        is_active=True,
    ).first()
    if not target_waiter:
        raise HTTPException(status_code=404, detail="Target waiter not found")
    if not target_waiter.is_on_duty:
        raise HTTPException(status_code=409, detail="Target waiter must be on duty to receive handover")
    if target_waiter.id == req.assigned_waiter_id:
        raise HTTPException(status_code=409, detail="Request is already assigned to this waiter")

    now = datetime.now(timezone.utc)
    req.assigned_waiter_id = target_waiter.id
    if req.status == "PENDING":
        req.status = "ACCEPTED"
    if req.accepted_at is None:
        req.accepted_at = now
    clean_note = payload.note.strip()
    if clean_note:
        prefix = f"{req.note.strip()} | " if req.note.strip() else ""
        req.note = f"{prefix}Handover: {clean_note}"[:500]
    db.commit()

    table = db.get(DiningTable, req.table_id)
    table_num = table.table_number if table else "—"
    await staff_hub.broadcast(
        actor.restaurant_id,
        {
            "type": "WAITER_REQUEST_HANDED_OVER",
            "request_id": req.id,
            "table_number": table_num,
            "assigned_waiter_id": target_waiter.id,
            "assigned_waiter": target_waiter.name,
            "status": req.status,
        },
        roles={"WAITER", "MANAGER", "CASHIER"},
    )
    await customer_hub.broadcast(
        req.session_id,
        {
            "type": "SERVICE_REQUEST_UPDATED",
            "request_id": req.id,
            "request_type": req.request_type,
            "status": req.status,
            "assigned_waiter": target_waiter.name,
        },
    )
    return {
        "id": req.id,
        "status": req.status,
        "table_number": table_num,
        "assigned_waiter": target_waiter.name,
    }


@router.get("/tables")
def list_staff_tables(
    actor: Actor = Depends(require_roles("WAITER", "MANAGER", "CASHIER")),
    db: Session = Depends(get_db),
):
    tables = (
        db.query(DiningTable)
        .filter_by(restaurant_id=actor.restaurant_id, is_active=True)
        .order_by(DiningTable.id.asc())
        .all()
    )
    open_sessions = {
        s.table_id: s
        for s in db.query(DiningSession)
        .filter_by(restaurant_id=actor.restaurant_id, status="OPEN")
        .all()
    }
    output = []
    for table in tables:
        sess = open_sessions.get(table.id)
        unsettled = 0
        open_reqs = 0
        if sess:
            unsettled = db.query(CustomerOrder).filter(
                CustomerOrder.session_id == sess.id,
                CustomerOrder.status.notin_(["SERVED", "COMPLETED", "CANCELLED"]),
            ).count()
            open_reqs = db.query(ServiceRequest).filter(
                ServiceRequest.session_id == sess.id,
                ServiceRequest.status.in_(["PENDING", "ACCEPTED", "IN_PROGRESS"]),
            ).count()
        output.append({
            "id": table.id,
            "table_number": table.table_number,
            "capacity": table.capacity,
            "seating_capacity": table.capacity,
            "has_open_session": sess is not None,
            "open_session_id": sess.id if sess else None,
            "unsettled_orders": unsettled,
            "open_requests": open_reqs,
        })
    return output


@router.post("/tables/{table_id}/close-session")
async def staff_close_table_session(
    table_id: int,
    actor: Actor = Depends(require_roles("WAITER", "MANAGER")),
    db: Session = Depends(get_db),
):
    table = db.query(DiningTable).filter_by(id=table_id, restaurant_id=actor.restaurant_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="Table not found")
    session = (
        db.query(DiningSession)
        .filter_by(restaurant_id=actor.restaurant_id, table_id=table_id, status="OPEN")
        .order_by(DiningSession.created_at.desc())
        .first()
    )
    if not session:
        return {"message": "No open session for this table"}
    unsettled_orders = db.query(CustomerOrder).filter(
        CustomerOrder.session_id == session.id,
        CustomerOrder.status.notin_(["SERVED", "COMPLETED", "CANCELLED"]),
    ).count()
    open_requests = db.query(ServiceRequest).filter(
        ServiceRequest.session_id == session.id,
        ServiceRequest.status.in_(["PENDING", "ACCEPTED", "IN_PROGRESS"]),
    ).count()
    if unsettled_orders or open_requests:
        raise HTTPException(
            status_code=409,
            detail="This table still has open orders or service requests. Resolve them before closing the session",
        )
    session.status = "CLOSED"
    session.closed_at = datetime.now(timezone.utc)
    db.commit()
    await staff_hub.broadcast(
        actor.restaurant_id,
        {"type": "SESSION_CLOSED", "session_id": session.id, "table_number": table.table_number},
        roles={"WAITER", "MANAGER", "CASHIER"},
    )
    await customer_hub.close_session(session.id)
    return {"session_id": session.id, "status": session.status, "message": f"Table {table.table_number} session closed"}


@router.get("/orders")
def list_orders(
    section: str | None = None,
    include_completed: bool = False,
    actor: Actor = Depends(require_roles("WAITER", "KITCHEN", "MANAGER", "CASHIER")),
    db: Session = Depends(get_db),
):
    if actor.role == "KITCHEN" and section is None:
        raise HTTPException(status_code=422, detail="Kitchen screen must request a VEG or NON_VEG section")
    if section and section not in ("VEG", "NON_VEG"):
        raise HTTPException(status_code=422, detail="Section must be VEG or NON_VEG")
    if actor.role == "KITCHEN":
        visible_statuses = ["NEW", "PLACED", "ACCEPTED", "PREPARING", "READY"]
    elif include_completed:
        visible_statuses = ["NEW", "PLACED", "ACCEPTED", "PREPARING", "READY", "SERVED", "COMPLETED"]
    else:
        visible_statuses = ["NEW", "PLACED", "ACCEPTED", "PREPARING", "READY", "SERVED"]
    orders = (
        db.query(CustomerOrder)
        .options(selectinload(CustomerOrder.items))
        .filter(
            CustomerOrder.restaurant_id == actor.restaurant_id,
            CustomerOrder.status.in_(visible_statuses),
        )
        .order_by(CustomerOrder.created_at.desc())
        .limit(100)
        .all()
    )
    if not orders:
        return []
    table_ids = {order.table_id for order in orders}
    table_numbers = dict(
        db.query(DiningTable.id, DiningTable.table_number)
        .filter(DiningTable.id.in_(table_ids), DiningTable.restaurant_id == actor.restaurant_id)
        .all()
    )
    waiter_ids = {
        line.delivered_by_waiter_id
        for order in orders
        for line in order.items
        if line.delivered_by_waiter_id is not None
    }
    waiter_names = (
        dict(
            db.query(StaffUser.id, StaffUser.name)
            .filter(StaffUser.id.in_(waiter_ids))
            .all()
        )
        if waiter_ids
        else {}
    )
    output = []
    for order in orders:
        items = order.items
        if actor.role == "KITCHEN":
            items = [item for item in items if item.food_type == section]
        if items and order.table_id in table_numbers:
            output.append(serialise_order(order, table_numbers[order.table_id], items, waiter_names))
    return output


@router.patch("/order-items/{item_id}/status")
async def update_order_item(item_id: int, payload: StatusUpdateIn, actor: Actor = Depends(require_roles("KITCHEN", "MANAGER", "WAITER")), db: Session = Depends(get_db)):
    item = db.query(OrderItem).join(CustomerOrder).filter(
        OrderItem.id == item_id,
        CustomerOrder.restaurant_id == actor.restaurant_id,
    ).with_for_update().first()
    if not item:
        raise HTTPException(status_code=404, detail="Order item not found")
    order = db.get(CustomerOrder, item.order_id)
    if order.status in {"SERVED", "COMPLETED", "CANCELLED"}:
        raise HTTPException(status_code=409, detail=f"Cannot modify items on a {order.status.lower()} order")
    if payload.status not in ("ACCEPTED", "PREPARING", "READY", "COMPLETED", "CANCELLED"):
        raise HTTPException(status_code=422, detail="Staff can set ACCEPTED, PREPARING, READY, COMPLETED or CANCELLED")
    allowed_transitions = {
        "NEW": {"ACCEPTED", "PREPARING"},
        "PLACED": {"ACCEPTED", "PREPARING"},
        "ACCEPTED": {"PREPARING"},
        "PREPARING": {"READY"},
        "READY": {"COMPLETED"},
        "COMPLETED": set(),
        "CANCELLED": set(),
    }
    if actor.role == "WAITER":
        if payload.status != "COMPLETED":
            raise HTTPException(status_code=403, detail="Waiters can only mark ready items as delivered/completed")
        if item.status != "READY":
            raise HTTPException(status_code=409, detail="Only ready dishes can be marked delivered by a waiter")
    elif actor.role == "KITCHEN":
        if payload.status not in allowed_transitions.get(item.status, set()):
            raise HTTPException(status_code=409, detail=f"Cannot move an item from {item.status} to {payload.status}")
    elif payload.status == "CANCELLED" and item.status in {"READY", "COMPLETED", "CANCELLED"}:
        raise HTTPException(status_code=409, detail=f"Cannot cancel an item from {item.status}")
    elif payload.status not in allowed_transitions.get(item.status, set()) and payload.status != "CANCELLED":
        raise HTTPException(status_code=409, detail=f"Cannot move an item from {item.status} to {payload.status}")

    now = datetime.now(timezone.utc)
    item.status = payload.status
    if payload.status == "ACCEPTED":
        if item.accepted_at is None:
            item.accepted_at = now
    elif payload.status == "PREPARING":
        if item.accepted_at is None:
            item.accepted_at = now
        if item.preparing_at is None:
            item.preparing_at = now
    elif payload.status == "READY":
        if item.accepted_at is None:
            item.accepted_at = now
        if item.preparing_at is None:
            item.preparing_at = now
        if item.ready_at is None:
            item.ready_at = now
    elif payload.status == "COMPLETED":
        if item.accepted_at is None:
            item.accepted_at = now
        if item.preparing_at is None:
            item.preparing_at = now
        if item.ready_at is None:
            item.ready_at = now
        if item.completed_at is None:
            item.completed_at = now
        if actor.role == "WAITER":
            item.delivered_by_waiter_id = actor.subject_id
    elif payload.status == "CANCELLED":
        if item.cancelled_at is None:
            item.cancelled_at = now

    db.flush()
    item_states = [line.status for line in order.items]
    if all(state == "CANCELLED" for state in item_states):
        order.status = "CANCELLED"
        if order.cancelled_at is None:
            order.cancelled_at = now
    elif all(state in {"COMPLETED", "CANCELLED"} for state in item_states):
        order.status = "COMPLETED"
        if order.ready_at is None:
            order.ready_at = now
        if order.served_at is None:
            order.served_at = now
        if order.completed_at is None:
            order.completed_at = now
    elif all(state in {"READY", "COMPLETED", "CANCELLED"} for state in item_states):
        order.status = "READY"
        if order.accepted_at is None:
            order.accepted_at = now
        if order.preparing_at is None:
            order.preparing_at = now
        if order.ready_at is None:
            order.ready_at = now
    elif any(state in {"PREPARING", "READY", "COMPLETED"} for state in item_states):
        order.status = "PREPARING"
        if order.accepted_at is None:
            order.accepted_at = now
        if order.preparing_at is None:
            order.preparing_at = now
    elif any(state == "ACCEPTED" for state in item_states):
        order.status = "ACCEPTED"
        if order.accepted_at is None:
            order.accepted_at = now
    else:
        order.status = "PLACED"
    order.total_paise = sum(line.line_total_paise for line in order.items if line.status != "CANCELLED")
    order.updated_at = now
    deliverer = db.get(StaffUser, item.delivered_by_waiter_id) if item.delivered_by_waiter_id else None
    db.commit()
    table = db.get(DiningTable, order.table_id)
    table_num = table.table_number if table else "Unknown"
    payload_event = {
        "type": "ORDER_ITEM_UPDATED",
        "order_id": order.id,
        "item_id": item.id,
        "item_status": item.status,
        "order_status": order.status,
        "table_number": table_num,
        "delivered_by_waiter_id": item.delivered_by_waiter_id,
        "delivered_by_waiter": deliverer.name if deliverer else None,
    }
    await staff_hub.broadcast(
        actor.restaurant_id,
        payload_event,
        roles={"KITCHEN", "WAITER", "MANAGER", "CASHIER"},
    )
    await customer_hub.broadcast(order.session_id, payload_event)
    return {
        "item_id": item.id,
        "item_status": item.status,
        "order_status": order.status,
        "order_total_paise": order.total_paise,
        "delivered_by_waiter_id": item.delivered_by_waiter_id,
        "delivered_by_waiter": deliverer.name if deliverer else None,
    }


@router.patch("/orders/{order_id}/status")
async def update_order_status(order_id: int, payload: StatusUpdateIn, actor: Actor = Depends(require_roles("WAITER", "MANAGER")), db: Session = Depends(get_db)):
    order = db.query(CustomerOrder).options(selectinload(CustomerOrder.items)).filter_by(id=order_id, restaurant_id=actor.restaurant_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if payload.status not in ("SERVED", "COMPLETED"):
        raise HTTPException(status_code=422, detail="Waiter can mark an order as SERVED or COMPLETED only")
    if order.status in {"COMPLETED", "CANCELLED"}:
        raise HTTPException(status_code=409, detail=f"Order is already {order.status.lower()}")
    if order.status == "SERVED" and payload.status == "SERVED":
        raise HTTPException(status_code=409, detail="Order is already served")
    if not order.items or any(item.status not in {"READY", "COMPLETED", "CANCELLED"} for item in order.items):
        raise HTTPException(status_code=409, detail="All order items must be ready or cancelled before serving")
    if not any(item.status in {"READY", "COMPLETED"} for item in order.items):
        raise HTTPException(status_code=409, detail="An order with no ready items cannot be served")
    now = datetime.now(timezone.utc)
    order.status = payload.status
    if payload.status == "SERVED":
        if order.served_at is None:
            order.served_at = now
    elif payload.status == "COMPLETED":
        if order.served_at is None:
            order.served_at = now
        if order.completed_at is None:
            order.completed_at = now
        for line in order.items:
            if line.status == "READY":
                line.status = "COMPLETED"
                if line.completed_at is None:
                    line.completed_at = now
                if actor.role == "WAITER" and line.delivered_by_waiter_id is None:
                    line.delivered_by_waiter_id = actor.subject_id
    order.updated_at = now
    db.commit()
    table = db.get(DiningTable, order.table_id)
    table_num = table.table_number if table else "Unknown"
    await staff_hub.broadcast(
        actor.restaurant_id,
        {"type": "ORDER_SERVED" if order.status == "SERVED" else "ORDER_COMPLETED", "order_id": order.id, "order_status": order.status, "table_number": table_num},
        roles={"WAITER", "MANAGER", "CASHIER"},
    )
    await customer_hub.broadcast(
        order.session_id,
        {"type": "ORDER_STATUS_UPDATED", "order_id": order.id, "order_status": order.status, "table_number": table_num},
    )
    return {"id": order.id, "status": order.status}


def _serialise_menu_request(
    req: MenuAvailabilityRequest,
    item: MenuItem,
    requester: StaffUser | None,
    reviewer: StaffUser | None,
) -> dict:
    return {
        "id": req.id,
        "menu_item_id": req.menu_item_id,
        "item_name": item.name,
        "item_food_type": item.food_type,
        "item_availability_status": "ARCHIVED" if item.is_archived else item.availability_status,
        "requested_by_name": requester.name if requester else "Kitchen Staff",
        "requested_by_role": requester.role if requester else "KITCHEN",
        "kitchen_section": req.kitchen_section,
        "request_type": req.request_type,
        "reason": req.reason,
        "note": req.note,
        "status": req.status,
        "reviewed_by_name": reviewer.name if reviewer else None,
        "review_note": req.review_note,
        "created_at": req.created_at,
        "reviewed_at": req.reviewed_at,
    }


@router.get("/menu-items")
def list_staff_menu_items(
    section: str | None = None,
    actor: Actor = Depends(require_roles("KITCHEN", "CASHIER", "MANAGER")),
    db: Session = Depends(get_db),
):
    if section is not None and section not in ("VEG", "NON_VEG"):
        raise HTTPException(status_code=422, detail="Section must be VEG or NON_VEG")
    query = (
        db.query(MenuItem, MenuCategory.name)
        .join(MenuCategory, MenuCategory.id == MenuItem.category_id)
        .filter(
            MenuItem.restaurant_id == actor.restaurant_id,
            MenuItem.is_archived.is_(False),
        )
    )
    if section:
        query = query.filter(MenuItem.food_type == section)
    rows = query.order_by(MenuCategory.display_order, MenuItem.name).all()
    return [
        {
            "id": item.id,
            "category_name": category_name,
            "name": item.name,
            "food_type": item.food_type,
            "availability_status": item.availability_status,
            "is_available": item.is_available,
            "image_url": item.image_url,
            "meal_periods": parse_meal_periods_json(item.meal_periods),
        }
        for item, category_name in rows
    ]


@router.get("/menu-requests", response_model=list[MenuAvailabilityRequestOut])
def list_menu_requests(
    status_filter: str | None = None,
    actor: Actor = Depends(require_roles("MANAGER", "CASHIER", "KITCHEN")),
    db: Session = Depends(get_db),
):
    if status_filter is not None and status_filter not in ("PENDING", "APPROVED", "REJECTED"):
        raise HTTPException(status_code=422, detail="Invalid status filter")
    requester = aliased(StaffUser)
    reviewer = aliased(StaffUser)
    query = (
        db.query(MenuAvailabilityRequest, MenuItem, requester, reviewer)
        .join(MenuItem, MenuItem.id == MenuAvailabilityRequest.menu_item_id)
        .outerjoin(requester, requester.id == MenuAvailabilityRequest.requested_by_staff_id)
        .outerjoin(reviewer, reviewer.id == MenuAvailabilityRequest.reviewed_by_staff_id)
        .filter(MenuAvailabilityRequest.restaurant_id == actor.restaurant_id)
    )
    if status_filter:
        query = query.filter(MenuAvailabilityRequest.status == status_filter)
    rows = query.order_by(MenuAvailabilityRequest.created_at.desc()).limit(100).all()
    return [_serialise_menu_request(req, item, req_user, rev_user) for req, item, req_user, rev_user in rows]


@router.post("/menu-requests", response_model=MenuAvailabilityRequestOut, status_code=status.HTTP_201_CREATED)
async def create_menu_availability_request(
    payload: MenuAvailabilityRequestCreateIn,
    actor: Actor = Depends(require_roles("KITCHEN")),
    db: Session = Depends(get_db),
):
    item = db.query(MenuItem).filter_by(
        id=payload.menu_item_id, restaurant_id=actor.restaurant_id, is_archived=False
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    if (
        payload.kitchen_section in ("VEG", "NON_VEG")
        and item.food_type in ("VEG", "NON_VEG")
        and item.food_type != payload.kitchen_section
    ):
        raise HTTPException(
            status_code=422,
            detail=f"{item.name} belongs to the {item.food_type} kitchen section",
        )

    existing_pending = db.query(MenuAvailabilityRequest).filter_by(
        restaurant_id=actor.restaurant_id,
        menu_item_id=item.id,
        request_type=payload.request_type,
        status="PENDING",
    ).first()
    if existing_pending:
        raise HTTPException(
            status_code=409,
            detail=f"A pending {payload.request_type.replace('_', ' ').lower()} alert already exists for {item.name}",
        )

    staff_user = db.get(StaffUser, actor.subject_id)
    now = datetime.now(timezone.utc)
    if payload.request_type == "MARK_UNAVAILABLE" and item.availability_status != "DRAFT":
        item.availability_status = "OUT_OF_STOCK"
        item.is_available = False
        item.updated_at = now

    req = MenuAvailabilityRequest(
        restaurant_id=actor.restaurant_id,
        menu_item_id=item.id,
        requested_by_staff_id=actor.subject_id,
        kitchen_section=payload.kitchen_section,
        request_type=payload.request_type,
        reason=payload.reason,
        note=payload.note,
        status="PENDING",
    )
    db.add(req)
    action_code = (
        "KITCHEN_MARKED_UNAVAILABLE"
        if payload.request_type == "MARK_UNAVAILABLE"
        else "KITCHEN_REQUESTED_REMOVAL"
    )
    record_menu_audit(
        db,
        restaurant_id=actor.restaurant_id,
        menu_item_id=item.id,
        item_name=item.name,
        actor_user=staff_user,
        actor_role=actor.role,
        action=action_code,
        details=f"Section: {payload.kitchen_section} | Reason: {payload.reason}"
        + (f" | Note: {payload.note}" if payload.note else ""),
    )
    db.commit()
    bump_restaurant_menu_version(actor.restaurant_id)
    db.refresh(req)

    await staff_hub.broadcast(
        actor.restaurant_id,
        {
            "type": "MENU_ALERT_CREATED",
            "request_id": req.id,
            "request_type": req.request_type,
            "menu_item_id": item.id,
            "item_name": item.name,
            "kitchen_section": req.kitchen_section,
            "reason": req.reason,
            "requested_by": staff_user.name if staff_user else "Kitchen Staff",
        },
        roles={"MANAGER", "CASHIER", "KITCHEN"},
    )
    return _serialise_menu_request(req, item, staff_user, None)


@router.post("/menu-requests/{request_id}/review", response_model=MenuAvailabilityRequestOut)
async def review_menu_availability_request(
    request_id: int,
    payload: MenuAvailabilityRequestReviewIn,
    actor: Actor = Depends(require_roles("MANAGER", "CASHIER")),
    db: Session = Depends(get_db),
):
    req = db.query(MenuAvailabilityRequest).filter_by(
        id=request_id, restaurant_id=actor.restaurant_id
    ).first()
    if not req:
        raise HTTPException(status_code=404, detail="Menu availability alert not found")
    if req.status != "PENDING":
        raise HTTPException(status_code=409, detail="This alert has already been reviewed")

    item = db.query(MenuItem).filter_by(
        id=req.menu_item_id, restaurant_id=actor.restaurant_id
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item no longer exists")

    reviewer = db.get(StaffUser, actor.subject_id)
    requester = db.get(StaffUser, req.requested_by_staff_id)
    now = datetime.now(timezone.utc)
    req.status = "APPROVED" if payload.decision == "APPROVE" else "REJECTED"
    req.reviewed_by_staff_id = actor.subject_id
    req.review_note = payload.review_note
    req.reviewed_at = now

    if req.request_type == "REQUEST_REMOVAL":
        if payload.decision == "APPROVE" and not item.is_archived:
            item.is_archived = True
            item.availability_status = "INACTIVE"
            item.is_available = False
            item.archived_at = now
            item.archived_by_staff_id = actor.subject_id
            audit_action = "ITEM_ARCHIVED_BY_REQUEST"
            audit_detail = f"Approved removal request from kitchen ({req.reason})"
        else:
            audit_action = "REMOVAL_REQUEST_REJECTED"
            audit_detail = f"Rejected removal request from kitchen ({req.reason})"
    else:
        if payload.decision == "APPROVE":
            if not item.is_archived and item.availability_status != "DRAFT":
                item.availability_status = "OUT_OF_STOCK"
                item.is_available = False
            audit_action = "UNAVAILABILITY_APPROVED"
            audit_detail = f"Confirmed temporarily unavailable ({req.reason})"
        else:
            if (
                not item.is_archived
                and item.food_type in ("VEG", "NON_VEG")
                and item.dietary_verified
            ):
                item.availability_status = "AVAILABLE"
                item.is_available = True
            audit_action = "UNAVAILABILITY_REJECTED_RESTORED"
            audit_detail = f"Rejected unavailable alert and restored item ({req.reason})"

    if payload.review_note:
        audit_detail = f"{audit_detail} | Note: {payload.review_note}"

    record_menu_audit(
        db,
        restaurant_id=actor.restaurant_id,
        menu_item_id=item.id,
        item_name=item.name,
        actor_user=reviewer,
        actor_role=actor.role,
        action=audit_action,
        details=audit_detail,
    )
    db.commit()
    bump_restaurant_menu_version(actor.restaurant_id)
    db.refresh(req)
    db.refresh(item)

    await staff_hub.broadcast(
        actor.restaurant_id,
        {
            "type": "MENU_ALERT_REVIEWED",
            "request_id": req.id,
            "decision": payload.decision,
            "menu_item_id": item.id,
            "item_name": item.name,
        },
        roles={"MANAGER", "CASHIER", "KITCHEN"},
    )
    return _serialise_menu_request(req, item, requester, reviewer)
