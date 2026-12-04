from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import exists, select, update
from sqlalchemy.orm import Session, selectinload
from ..database import get_db
from ..dependencies import Actor, require_roles
from ..models import StaffUser, ServiceRequest, DiningTable, CustomerOrder, OrderItem
from ..schemas import DutyUpdateIn, StatusUpdateIn
from ..realtime import staff_hub

router = APIRouter(prefix="/staff", tags=["staff and kitchen"])


def serialise_order(order: CustomerOrder, table_number: str, items=None):
    chosen = items if items is not None else order.items
    return {
        "id": order.id,
        "table_number": table_number,
        "status": order.status,
        "total_paise": order.total_paise,
        "customer_note": order.customer_note,
        "created_at": order.created_at,
        "items": [{"id": item.id, "menu_item_id": item.menu_item_id, "item_name": item.item_name_snapshot,
                   "food_type": item.food_type, "quantity": item.quantity, "unit_price_paise": item.unit_price_paise,
                   "line_total_paise": item.line_total_paise, "note": item.note, "status": item.status} for item in chosen],
    }


@router.get("/me")
def staff_me(actor: Actor = Depends(require_roles("MANAGER", "WAITER", "KITCHEN")), db: Session = Depends(get_db)):
    user = db.get(StaffUser, actor.subject_id)
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role, "restaurant_id": user.restaurant_id, "is_on_duty": user.is_on_duty}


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
    return {"is_on_duty": user.is_on_duty}


@router.get("/service-requests")
def list_service_requests(actor: Actor = Depends(require_roles("WAITER", "MANAGER")), db: Session = Depends(get_db)):
    query = db.query(
        ServiceRequest,
        DiningTable.table_number,
        StaffUser.name.label("assigned_waiter_name"),
    ).join(DiningTable, DiningTable.id == ServiceRequest.table_id).outerjoin(
        StaffUser, StaffUser.id == ServiceRequest.assigned_waiter_id
    ).filter(
        ServiceRequest.restaurant_id == actor.restaurant_id,
        ServiceRequest.status.in_(["PENDING", "ACCEPTED"]),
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
    await staff_hub.broadcast(actor.restaurant_id, {"type": "WAITER_REQUEST_CLAIMED", "request_id": req.id, "table_number": table.table_number, "waiter_name": waiter.name}, roles={"WAITER", "MANAGER"})
    return {"id": req.id, "status": req.status, "table_number": table.table_number}


@router.post("/service-requests/{request_id}/complete")
async def complete_service_request(request_id: int, actor: Actor = Depends(require_roles("WAITER", "MANAGER")), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    conditions = [
        ServiceRequest.id == request_id,
        ServiceRequest.restaurant_id == actor.restaurant_id,
    ]
    if actor.role == "WAITER":
        conditions.extend([
            ServiceRequest.status == "ACCEPTED",
            ServiceRequest.assigned_waiter_id == actor.subject_id,
        ])
    else:
        # Managers can resolve accepted requests or fallback pending requests when no waiter is on duty.
        conditions.append(ServiceRequest.status.in_(["PENDING", "ACCEPTED"]))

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
    await staff_hub.broadcast(
        actor.restaurant_id,
        {"type": "WAITER_REQUEST_COMPLETED", "request_id": request_id},
        roles={"WAITER", "MANAGER"},
    )
    return {"id": request_id, "status": "COMPLETED"}


@router.get("/orders")
def list_orders(section: str | None = None, actor: Actor = Depends(require_roles("WAITER", "KITCHEN", "MANAGER")), db: Session = Depends(get_db)):
    if actor.role == "KITCHEN" and section is None:
        raise HTTPException(status_code=422, detail="Kitchen screen must request a VEG or NON_VEG section")
    if section and section not in ("VEG", "NON_VEG"):
        raise HTTPException(status_code=422, detail="Section must be VEG or NON_VEG")
    orders = (
        db.query(CustomerOrder)
        .options(selectinload(CustomerOrder.items))
        .filter(
            CustomerOrder.restaurant_id == actor.restaurant_id,
            CustomerOrder.status.in_(["PLACED", "PREPARING", "READY"]),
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
    output = []
    for order in orders:
        items = order.items
        if actor.role == "KITCHEN":
            items = [item for item in items if item.food_type == section]
        if items and order.table_id in table_numbers:
            output.append(serialise_order(order, table_numbers[order.table_id], items))
    return output


@router.patch("/order-items/{item_id}/status")
async def update_order_item(item_id: int, payload: StatusUpdateIn, actor: Actor = Depends(require_roles("KITCHEN", "MANAGER")), db: Session = Depends(get_db)):
    item = db.query(OrderItem).join(CustomerOrder).filter(
        OrderItem.id == item_id,
        CustomerOrder.restaurant_id == actor.restaurant_id,
    ).with_for_update().first()
    if not item:
        raise HTTPException(status_code=404, detail="Order item not found")
    order = db.get(CustomerOrder, item.order_id)
    if order.status in {"SERVED", "CANCELLED"}:
        raise HTTPException(status_code=409, detail=f"Cannot modify items on a {order.status.lower()} order")
    if payload.status not in ("PREPARING", "READY", "CANCELLED"):
        raise HTTPException(status_code=422, detail="Kitchen can set PREPARING, READY or CANCELLED")
    allowed_transitions = {
        "PLACED": {"PREPARING"},
        "PREPARING": {"READY"},
        "READY": set(),
        "CANCELLED": set(),
    }
    if actor.role == "KITCHEN":
        if payload.status not in allowed_transitions.get(item.status, set()):
            raise HTTPException(status_code=409, detail=f"Cannot move an item from {item.status} to {payload.status}")
    elif payload.status == "CANCELLED" and item.status in {"READY", "CANCELLED"}:
        raise HTTPException(status_code=409, detail=f"Cannot cancel an item from {item.status}")
    elif payload.status not in allowed_transitions.get(item.status, set()) and payload.status != "CANCELLED":
        raise HTTPException(status_code=409, detail=f"Cannot move an item from {item.status} to {payload.status}")

    item.status = payload.status
    db.flush()
    item_states = [line.status for line in order.items]
    if all(state == "CANCELLED" for state in item_states):
        order.status = "CANCELLED"
    elif all(state in {"READY", "CANCELLED"} for state in item_states):
        order.status = "READY"
    elif any(state in {"PREPARING", "READY"} for state in item_states):
        order.status = "PREPARING"
    else:
        order.status = "PLACED"
    order.total_paise = sum(line.line_total_paise for line in order.items if line.status != "CANCELLED")
    order.updated_at = datetime.now(timezone.utc)
    db.commit()
    table = db.get(DiningTable, order.table_id)
    await staff_hub.broadcast(
        actor.restaurant_id,
        {
            "type": "ORDER_ITEM_UPDATED",
            "order_id": order.id,
            "item_id": item.id,
            "item_status": item.status,
            "order_status": order.status,
            "table_number": table.table_number,
        },
        roles={"KITCHEN", "WAITER", "MANAGER"},
    )
    return {"item_id": item.id, "item_status": item.status, "order_status": order.status, "order_total_paise": order.total_paise}


@router.patch("/orders/{order_id}/status")
async def update_order_status(order_id: int, payload: StatusUpdateIn, actor: Actor = Depends(require_roles("WAITER", "MANAGER")), db: Session = Depends(get_db)):
    order = db.query(CustomerOrder).options(selectinload(CustomerOrder.items)).filter_by(id=order_id, restaurant_id=actor.restaurant_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if payload.status != "SERVED":
        raise HTTPException(status_code=422, detail="Waiter can mark an order as SERVED only")
    if order.status in {"SERVED", "CANCELLED"}:
        raise HTTPException(status_code=409, detail=f"Order is already {order.status.lower()}")
    if not order.items or any(item.status not in {"READY", "CANCELLED"} for item in order.items):
        raise HTTPException(status_code=409, detail="All order items must be ready or cancelled before serving")
    if not any(item.status == "READY" for item in order.items):
        raise HTTPException(status_code=409, detail="An order with no ready items cannot be served")
    order.status = "SERVED"
    order.updated_at = datetime.now(timezone.utc)
    db.commit()
    table = db.get(DiningTable, order.table_id)
    await staff_hub.broadcast(
        actor.restaurant_id,
        {"type": "ORDER_SERVED", "order_id": order.id, "table_number": table.table_number if table else "Unknown"},
        roles={"WAITER", "MANAGER"},
    )
    return {"id": order.id, "status": order.status}
