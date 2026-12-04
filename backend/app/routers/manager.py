import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import Actor, require_roles
from ..models import (
    CustomerOrder,
    DiningSession,
    DiningTable,
    MenuCategory,
    MenuItem,
    RestaurantTaxConfig,
    ServiceRequest,
    StaffUser,
)
from ..realtime import staff_hub
from ..schemas import (
    AvailabilityUpdateIn,
    CategoryCreateIn,
    DutyUpdateIn,
    MenuItemCreateIn,
    StaffActiveUpdateIn,
    StaffCreateIn,
    TableCreateIn,
    TableUpdateIn,
    TaxConfigUpdateIn,
)
from ..security import hash_password

router = APIRouter(prefix="/manager", tags=["manager"])


@router.get("/overview")
def overview(actor: Actor = Depends(require_roles("MANAGER")), db: Session = Depends(get_db)):
    rid = actor.restaurant_id
    active_tables = db.query(func.count(DiningTable.id)).filter_by(restaurant_id=rid, is_active=True).scalar() or 0
    open_orders = db.query(func.count(CustomerOrder.id)).filter(
        CustomerOrder.restaurant_id == rid,
        CustomerOrder.status.in_(["PLACED", "PREPARING", "READY"]),
    ).scalar() or 0
    pending_requests = db.query(func.count(ServiceRequest.id)).filter(
        ServiceRequest.restaurant_id == rid,
        ServiceRequest.status.in_(["PENDING", "ACCEPTED"]),
    ).scalar() or 0
    on_duty = db.query(func.count(StaffUser.id)).filter(
        StaffUser.restaurant_id == rid,
        StaffUser.role == "WAITER",
        StaffUser.is_on_duty.is_(True),
        StaffUser.is_active.is_(True),
    ).scalar() or 0
    return {
        "active_tables": active_tables,
        "open_orders": open_orders,
        "pending_service_requests": pending_requests,
        "on_duty_waiters": on_duty,
    }


@router.get("/tables")
def list_tables(actor: Actor = Depends(require_roles("MANAGER")), db: Session = Depends(get_db)):
    rows = db.query(DiningTable).filter_by(restaurant_id=actor.restaurant_id).order_by(DiningTable.table_number).all()
    open_table_ids = {
        row[0]
        for row in db.query(DiningSession.table_id)
        .filter_by(restaurant_id=actor.restaurant_id, status="OPEN")
        .all()
    }
    return [
        {
            "id": table.id,
            "table_number": table.table_number,
            "capacity": table.capacity,
            "is_active": table.is_active,
            "has_open_session": table.id in open_table_ids,
        }
        for table in rows
    ]


@router.post("/tables")
def create_table(
    payload: TableCreateIn,
    actor: Actor = Depends(require_roles("MANAGER")),
    db: Session = Depends(get_db),
):
    number = payload.table_number.strip().upper()
    if db.query(DiningTable).filter_by(restaurant_id=actor.restaurant_id, table_number=number).first():
        raise HTTPException(status_code=409, detail="That table number already exists")
    table = DiningTable(restaurant_id=actor.restaurant_id, table_number=number, capacity=payload.capacity)
    db.add(table)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="That table number already exists")
    db.refresh(table)
    return {"id": table.id, "table_number": table.table_number, "capacity": table.capacity, "is_active": table.is_active}


@router.patch("/tables/{table_id}")
def update_table(
    table_id: int,
    payload: TableUpdateIn,
    actor: Actor = Depends(require_roles("MANAGER")),
    db: Session = Depends(get_db),
):
    table = db.query(DiningTable).filter_by(id=table_id, restaurant_id=actor.restaurant_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="Table not found")
    if payload.is_active is False:
        open_session = db.query(DiningSession).filter_by(
            restaurant_id=actor.restaurant_id, table_id=table.id, status="OPEN"
        ).first()
        if open_session:
            raise HTTPException(status_code=409, detail="Close the table's open session before deactivating it")
    if payload.capacity is not None:
        table.capacity = payload.capacity
    if payload.is_active is not None:
        table.is_active = payload.is_active
    db.commit()
    return {"id": table.id, "table_number": table.table_number, "capacity": table.capacity, "is_active": table.is_active}


@router.get("/staff")
def list_staff(actor: Actor = Depends(require_roles("MANAGER")), db: Session = Depends(get_db)):
    users = db.query(StaffUser).filter_by(restaurant_id=actor.restaurant_id).order_by(StaffUser.role, StaffUser.name).all()
    return [
        {"id": user.id, "name": user.name, "email": user.email, "role": user.role,
         "is_active": user.is_active, "is_on_duty": user.is_on_duty}
        for user in users
    ]


@router.post("/staff")
def create_staff_user(
    payload: StaffCreateIn,
    actor: Actor = Depends(require_roles("MANAGER")),
    db: Session = Depends(get_db),
):
    email = payload.email.casefold()
    if db.query(StaffUser).filter_by(email=email).first():
        raise HTTPException(status_code=409, detail="A staff account with that email already exists")
    user = StaffUser(
        restaurant_id=actor.restaurant_id,
        name=payload.name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
        is_on_duty=payload.is_on_duty if payload.role == "WAITER" else False,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A staff account with that email already exists")
    db.refresh(user)
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
        "is_on_duty": user.is_on_duty,
    }


@router.patch("/staff/{staff_id}/active")
def manager_set_staff_active(
    staff_id: int,
    payload: StaffActiveUpdateIn,
    actor: Actor = Depends(require_roles("MANAGER")),
    db: Session = Depends(get_db),
):
    user = db.query(StaffUser).filter_by(id=staff_id, restaurant_id=actor.restaurant_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Staff user not found")
    if user.id == actor.subject_id and not payload.is_active:
        raise HTTPException(status_code=409, detail="You cannot deactivate your own manager account")
    user.is_active = payload.is_active
    if not payload.is_active:
        user.is_on_duty = False
    db.commit()
    return {"id": user.id, "is_active": user.is_active, "is_on_duty": user.is_on_duty}


@router.patch("/staff/{staff_id}/duty")
async def manager_set_staff_duty(
    staff_id: int,
    payload: DutyUpdateIn,
    actor: Actor = Depends(require_roles("MANAGER")),
    db: Session = Depends(get_db),
):
    user = db.query(StaffUser).filter_by(
        id=staff_id, restaurant_id=actor.restaurant_id, role="WAITER"
    ).first()
    if not user:
        raise HTTPException(status_code=404, detail="Waiter not found")
    if not user.is_active and payload.is_on_duty:
        raise HTTPException(status_code=409, detail="An inactive waiter cannot be placed on duty")
    user.is_on_duty = payload.is_on_duty
    db.commit()
    await staff_hub.broadcast(
        actor.restaurant_id,
        {"type": "WAITER_DUTY_UPDATED", "waiter_id": user.id, "is_on_duty": user.is_on_duty},
        roles={"MANAGER", "WAITER"},
    )
    return {"id": user.id, "is_on_duty": user.is_on_duty}


@router.get("/menu")
def list_menu(actor: Actor = Depends(require_roles("MANAGER")), db: Session = Depends(get_db)):
    cats = db.query(MenuCategory).filter_by(restaurant_id=actor.restaurant_id).order_by(MenuCategory.display_order).all()
    items = db.query(MenuItem).filter_by(restaurant_id=actor.restaurant_id).order_by(MenuItem.name).all()
    return {
        "categories": [
            {"id": category.id, "name": category.name, "food_type": category.food_type,
             "display_order": category.display_order, "is_active": category.is_active}
            for category in cats
        ],
        "items": [
            {"id": item.id, "category_id": item.category_id, "name": item.name,
             "food_type": item.food_type, "price_paise": item.price_paise,
             "spice_level": item.spice_level, "is_available": item.is_available,
             "description": item.description, "image_url": item.image_url}
            for item in items
        ],
    }


@router.post("/menu/categories")
def create_category(
    payload: CategoryCreateIn,
    actor: Actor = Depends(require_roles("MANAGER")),
    db: Session = Depends(get_db),
):
    existing = db.query(MenuCategory).filter(
        MenuCategory.restaurant_id == actor.restaurant_id,
        func.lower(MenuCategory.name) == payload.name.casefold(),
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="A category with that name already exists")
    category = MenuCategory(
        restaurant_id=actor.restaurant_id,
        name=payload.name,
        food_type=payload.food_type,
        display_order=payload.display_order,
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return {"id": category.id, "name": category.name, "food_type": category.food_type, "display_order": category.display_order}


@router.post("/menu/items")
def create_menu_item(
    payload: MenuItemCreateIn,
    actor: Actor = Depends(require_roles("MANAGER")),
    db: Session = Depends(get_db),
):
    category = db.query(MenuCategory).filter_by(
        id=payload.category_id, restaurant_id=actor.restaurant_id, is_active=True
    ).first()
    if not category:
        raise HTTPException(status_code=404, detail="Menu category not found")
    if category.food_type != "BOTH" and category.food_type != payload.food_type:
        raise HTTPException(status_code=422, detail=f"Cannot add a {payload.food_type} dish to a {category.food_type} category")
    item = MenuItem(
        restaurant_id=actor.restaurant_id,
        category_id=category.id,
        name=payload.name,
        description=payload.description,
        chef_description=payload.chef_description,
        food_type=payload.food_type,
        price_paise=payload.price_paise,
        spice_level=payload.spice_level,
        ingredients=json.dumps(payload.ingredients),
        allergens=json.dumps(payload.allergens),
        image_url=payload.image_url,
        is_available=payload.is_available,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "name": item.name}


@router.patch("/menu/items/{item_id}/availability")
def set_item_availability(
    item_id: int,
    payload: AvailabilityUpdateIn,
    actor: Actor = Depends(require_roles("MANAGER")),
    db: Session = Depends(get_db),
):
    item = db.query(MenuItem).filter_by(id=item_id, restaurant_id=actor.restaurant_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    item.is_available = payload.is_available
    db.commit()
    return {"id": item.id, "is_available": item.is_available}


@router.get("/tax-config")
def get_tax_config(actor: Actor = Depends(require_roles("MANAGER")), db: Session = Depends(get_db)):
    config = db.query(RestaurantTaxConfig).filter_by(restaurant_id=actor.restaurant_id).first()
    if not config:
        return {"cgst_rate_bps": 0, "sgst_rate_bps": 0, "tax_label": "Tax configuration not set", "is_demo": False}
    return {
        "cgst_rate_bps": config.cgst_rate_bps,
        "sgst_rate_bps": config.sgst_rate_bps,
        "tax_label": config.tax_label,
        "is_demo": "demo" in config.tax_label.casefold(),
    }


@router.put("/tax-config")
def update_tax_config(
    payload: TaxConfigUpdateIn,
    actor: Actor = Depends(require_roles("MANAGER")),
    db: Session = Depends(get_db),
):
    config = db.query(RestaurantTaxConfig).filter_by(restaurant_id=actor.restaurant_id).first()
    if config is None:
        config = RestaurantTaxConfig(restaurant_id=actor.restaurant_id)
        db.add(config)
    config.cgst_rate_bps = payload.cgst_rate_bps
    config.sgst_rate_bps = payload.sgst_rate_bps
    config.tax_label = payload.tax_label.strip()
    db.commit()
    return {"cgst_rate_bps": config.cgst_rate_bps, "sgst_rate_bps": config.sgst_rate_bps, "tax_label": config.tax_label, "is_demo": "demo" in config.tax_label.casefold()}


@router.post("/tables/{table_id}/close-session")
async def close_table_session(
    table_id: int,
    actor: Actor = Depends(require_roles("MANAGER")),
    db: Session = Depends(get_db),
):
    table = db.query(DiningTable).filter_by(id=table_id, restaurant_id=actor.restaurant_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="Table not found")
    session = db.query(DiningSession).filter_by(
        restaurant_id=actor.restaurant_id, table_id=table_id, status="OPEN"
    ).order_by(DiningSession.created_at.desc()).first()
    if not session:
        return {"message": "No open session for this table"}
    unsettled_orders = db.query(CustomerOrder).filter(
        CustomerOrder.session_id == session.id,
        CustomerOrder.status.notin_(["SERVED", "CANCELLED"]),
    ).count()
    open_requests = db.query(ServiceRequest).filter(
        ServiceRequest.session_id == session.id,
        ServiceRequest.status.in_(["PENDING", "ACCEPTED"]),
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
        roles={"WAITER", "MANAGER"},
    )
    return {"session_id": session.id, "status": session.status, "message": f"Table {table.table_number} session closed"}
