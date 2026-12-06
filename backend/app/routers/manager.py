import asyncio
import json
from datetime import date, datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from sqlalchemy import case, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ..audit import record_menu_audit
from ..database import get_db
from ..dependencies import Actor, require_roles
from ..meal_periods import (
    VALID_PERIOD_KEYS,
    ensure_restaurant_meal_periods,
    hhmm_to_minute,
    parse_meal_periods_json,
    resolve_menu_window,
    serialise_period,
    validate_timezone,
)
from ..pulse import compute_restaurant_pulse
from ..response_cache import bump_restaurant_menu_version
from ..models import (
    CustomerOrder,
    DiningSession,
    DiningTable,
    FoodReview,
    Invoice,
    MenuAuditLog,
    MenuAvailabilityRequest,
    MenuCategory,
    MenuItem,
    MenuItemVariant,
    OrderItem,
    Restaurant,
    RestaurantTaxConfig,
    ServiceRequest,
    StaffUser,
)
from ..rate_limit import client_ip, rate_limiter
from ..realtime import customer_hub, staff_hub
from ..schemas import (
    AvailabilityUpdateIn,
    CategoryCreateIn,
    CategoryUpdateIn,
    DutyUpdateIn,
    MealScheduleUpdateIn,
    MenuAuditLogOut,
    MenuCategoryOut,
    MenuItemCreateIn,
    MenuItemUpdateIn,
    MenuItemVariantIn,
    MenuOut,
    RestaurantProfileUpdateIn,
    StaffActiveUpdateIn,
    StaffCreateIn,
    TableCreateIn,
    TableUpdateIn,
    TaxConfigUpdateIn,
)
from ..security import hash_password
from ..voice.narration import DishNarrationService
from ..voice.prewarm import schedule_dish_revalidation
from .public import UPLOAD_ROOT, _parse_json_list, serialise_public_menu_item

router = APIRouter(prefix="/manager", tags=["manager"])
_MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB


def _detect_image_extension(raw: bytes) -> str | None:
    if raw[:3] == b"\xff\xd8\xff":
        return "jpg"
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    return None


def _serialise_manager_item(item: MenuItem) -> dict:
    return {
        "id": item.id,
        "category_id": item.category_id,
        "slug": item.slug or "",
        "name": item.name,
        "description": item.description,
        "chef_description": item.chef_description,
        "food_type": item.food_type,
        "price_paise": item.price_paise,
        "spice_level": item.spice_level,
        "spice_profile": item.spice_profile or "",
        "is_chef_signature": bool(item.is_chef_signature),
        "ingredients": _parse_json_list(item.ingredients),
        "allergens": _parse_json_list(item.allergens),
        "preparation_method": item.preparation_method or "",
        "speciality": item.speciality or "",
        "accompaniments": _parse_json_list(item.accompaniments),
        "serving_information": item.serving_information or "",
        "nutrition_information": item.nutrition_information or "",
        "portion_options": [v.label for v in (item.variants or [])],
        "description_version": int(getattr(item, "description_version", 1) or 1),
        "info_audit_status": item.info_audit_status or "COMPLETE",
        "audit_notes": item.audit_notes or "",
        "image_url": item.image_url,
        "average_rating": item.average_rating / 100,
        "review_count": item.review_count,
        "availability_status": item.availability_status,
        "is_available": item.is_available,
        "is_archived": item.is_archived,
        "archived_at": item.archived_at,
        "updated_at": item.updated_at,
        "dietary_verified": item.dietary_verified,
        "ingredients_verified": item.ingredients_verified,
        "meal_periods": parse_meal_periods_json(item.meal_periods),
        "is_all_day": item.is_all_day,
        "variants": [
            {
                "id": v.id,
                "label": v.label,
                "price_paise": v.price_paise,
                "is_default": v.is_default,
                "is_available": v.is_available,
                "display_order": v.display_order,
            }
            for v in (item.variants or [])
        ],
    }


def _sync_item_variants(item: MenuItem, variants_in: list[MenuItemVariantIn]) -> None:
    seen: set[str] = set()
    cleaned: list[MenuItemVariantIn] = []
    for entry in variants_in:
        key = entry.label.strip().casefold()
        if not key:
            continue
        if key in seen:
            raise HTTPException(status_code=422, detail=f"Duplicate variant label '{entry.label}'")
        seen.add(key)
        cleaned.append(entry)

    item.variants.clear()
    has_default = any(v.is_default for v in cleaned)
    for idx, entry in enumerate(cleaned):
        is_def = entry.is_default if has_default else (idx == 0)
        item.variants.append(
            MenuItemVariant(
                label=entry.label.strip(),
                price_paise=entry.price_paise,
                is_default=is_def,
                is_available=entry.is_available,
                display_order=entry.display_order or idx,
            )
        )
    if cleaned and item.price_paise is None:
        default_var = next((v for v in cleaned if v.is_default and v.price_paise is not None), None)
        first_priced = next((v for v in cleaned if v.price_paise is not None), None)
        chosen = default_var or first_priced
        if chosen is not None:
            item.price_paise = chosen.price_paise


def _validate_item_for_publish(
    *,
    category: MenuCategory,
    food_type: str,
    price_paise: int | None,
    availability_status: str,
    dietary_verified: bool,
    meal_periods: list[str],
    is_all_day: bool,
) -> None:
    if food_type in {"VEG", "NON_VEG"} and category.food_type != "BOTH" and category.food_type != food_type:
        raise HTTPException(
            status_code=422,
            detail=f"Cannot assign a {food_type} dish to a {category.food_type} category",
        )
    if availability_status in {"AVAILABLE", "OUT_OF_STOCK"}:
        if food_type not in {"VEG", "NON_VEG"} or not dietary_verified:
            raise HTTPException(
                status_code=422,
                detail="Verify VEG or NON_VEG dietary classification before publishing this dish",
            )
        if price_paise is not None and price_paise < 0:
            raise HTTPException(
                status_code=422,
                detail="Price cannot be negative",
            )
        if not is_all_day and not meal_periods:
            raise HTTPException(
                status_code=422,
                detail="Assign at least one dining period (or enable All-day) before publishing",
            )


def _periods_overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    def _segments(s: int, e: int) -> list[tuple[int, int]]:
        return [(s, e)] if s < e else [(s, 1440), (0, e)]

    for s1, e1 in _segments(a_start, a_end):
        for s2, e2 in _segments(b_start, b_end):
            if s1 < e2 and s2 < e1:
                return True
    return False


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
    pending_menu_requests = db.query(func.count(MenuAvailabilityRequest.id)).filter(
        MenuAvailabilityRequest.restaurant_id == rid,
        MenuAvailabilityRequest.status == "PENDING",
    ).scalar() or 0
    return {
        "active_tables": active_tables,
        "open_orders": open_orders,
        "pending_service_requests": pending_requests,
        "on_duty_waiters": on_duty,
        "pending_menu_requests": pending_menu_requests,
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
        {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active,
            "is_on_duty": user.is_on_duty,
        }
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
async def manager_set_staff_active(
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
    if not payload.is_active:
        await staff_hub.close_staff(actor.restaurant_id, user.id)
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
    if not user.is_on_duty:
        await staff_hub.close_staff(actor.restaurant_id, user.id)
    return {"id": user.id, "is_on_duty": user.is_on_duty}


@router.get("/meal-schedule")
def get_meal_schedule(actor: Actor = Depends(require_roles("MANAGER")), db: Session = Depends(get_db)):
    restaurant = db.get(Restaurant, actor.restaurant_id)
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    window = resolve_menu_window(db, restaurant)
    if db.new or db.dirty:
        db.commit()
        bump_restaurant_menu_version(actor.restaurant_id)
    return {
        "timezone": window.timezone,
        "current_time_iso": window.local_now.isoformat(),
        "active_period": serialise_period(window.active_period) if window.active_period else None,
        "periods": [serialise_period(p) for p in window.all_periods],
    }


@router.put("/meal-schedule")
def update_meal_schedule(
    payload: MealScheduleUpdateIn,
    actor: Actor = Depends(require_roles("MANAGER")),
    db: Session = Depends(get_db),
):
    restaurant = db.get(Restaurant, actor.restaurant_id)
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    try:
        tz_name = validate_timezone(payload.timezone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    periods = ensure_restaurant_meal_periods(db, restaurant.id)
    period_by_key = {p.period_key: p for p in periods}

    proposed: dict[str, tuple[int, int, bool, str | None, str | None]] = {}
    for item in payload.periods:
        if item.period_key in proposed:
            raise HTTPException(status_code=422, detail=f"Duplicate period {item.period_key} in schedule update")
        try:
            start_min = hhmm_to_minute(item.start_time, allow_2400=False)
            end_min = hhmm_to_minute(item.end_time, allow_2400=True)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"{item.period_key}: {exc}")
        if start_min == end_min:
            raise HTTPException(status_code=422, detail=f"{item.period_key}: start time and end time cannot be identical")
        proposed[item.period_key] = (start_min, end_min, item.is_active, item.heading, item.tagline)

    effective_bounds: list[tuple[str, int, int, bool]] = []
    for key in VALID_PERIOD_KEYS:
        p = period_by_key[key]
        if key in proposed:
            s, e, active, _, _ = proposed[key]
            effective_bounds.append((key, s, e, active))
        else:
            effective_bounds.append((key, p.start_minute, p.end_minute, p.is_active))

    active_bounds = [(k, s, e) for k, s, e, active in effective_bounds if active]
    for i in range(len(active_bounds)):
        k1, s1, e1 = active_bounds[i]
        for j in range(i + 1, len(active_bounds)):
            k2, s2, e2 = active_bounds[j]
            if _periods_overlap(s1, e1, s2, e2):
                raise HTTPException(
                    status_code=422,
                    detail=f"Active periods {k1} and {k2} cannot overlap",
                )

    restaurant.timezone = tz_name
    for key, (s, e, active, heading, tagline) in proposed.items():
        row = period_by_key[key]
        row.start_minute = s
        row.end_minute = e
        row.is_active = active
        if heading is not None:
            row.heading = heading
        if tagline is not None:
            row.tagline = tagline

    db.commit()
    bump_restaurant_menu_version(actor.restaurant_id)
    window = resolve_menu_window(db, restaurant)
    return {
        "timezone": window.timezone,
        "current_time_iso": window.local_now.isoformat(),
        "active_period": serialise_period(window.active_period) if window.active_period else None,
        "periods": [serialise_period(p) for p in window.all_periods],
    }


@router.get("/menu")
def list_menu(
    include_archived: bool = Query(default=False),
    actor: Actor = Depends(require_roles("MANAGER", "CASHIER")),
    db: Session = Depends(get_db),
):
    restaurant = db.get(Restaurant, actor.restaurant_id)
    window = resolve_menu_window(db, restaurant)
    if db.new or db.dirty:
        db.commit()

    cats = db.query(MenuCategory).filter_by(restaurant_id=actor.restaurant_id).order_by(MenuCategory.display_order).all()
    item_query = (
        db.query(MenuItem)
        .options(selectinload(MenuItem.variants))
        .join(MenuCategory, MenuCategory.id == MenuItem.category_id)
        .filter(MenuItem.restaurant_id == actor.restaurant_id)
    )
    if not include_archived:
        item_query = item_query.filter(MenuItem.is_archived.is_(False))
    items = item_query.order_by(MenuCategory.display_order, MenuItem.id).all()
    return {
        "timezone": window.timezone,
        "current_time_iso": window.local_now.isoformat(),
        "active_period": serialise_period(window.active_period) if window.active_period else None,
        "periods": [serialise_period(p) for p in window.all_periods],
        "categories": [
            {
                "id": category.id,
                "name": category.name,
                "food_type": category.food_type,
                "display_order": category.display_order,
                "is_active": category.is_active,
            }
            for category in cats
        ],
        "items": [_serialise_manager_item(item) for item in items],
    }


@router.get("/menu/preview", response_model=MenuOut)
def preview_menu_for_period(
    period: str = Query(..., pattern="^(BREAKFAST|LUNCH|EVENING_SNACKS|DINNER)$"),
    food_type: str | None = Query(default=None, pattern="^(VEG|NON_VEG)$"),
    actor: Actor = Depends(require_roles("MANAGER", "CASHIER")),
    db: Session = Depends(get_db),
):
    restaurant = db.get(Restaurant, actor.restaurant_id)
    window = resolve_menu_window(db, restaurant)
    if db.new or db.dirty:
        db.commit()

    target_period = next((p for p in window.all_periods if p.period_key == period), None)
    if not target_period:
        raise HTTPException(status_code=404, detail="Meal period not found")

    item_query = (
        db.query(MenuItem)
        .options(selectinload(MenuItem.variants))
        .join(MenuCategory, MenuCategory.id == MenuItem.category_id)
        .filter(
            MenuItem.restaurant_id == actor.restaurant_id,
            MenuItem.is_archived.is_(False),
            MenuItem.availability_status.in_(["AVAILABLE", "OUT_OF_STOCK"]),
            MenuItem.food_type.in_(["VEG", "NON_VEG"]),
            MenuItem.dietary_verified.is_(True),
            MenuCategory.is_active.is_(True),
        )
    )
    if food_type:
        item_query = item_query.filter(MenuItem.food_type == food_type)
    candidates = item_query.order_by(MenuCategory.display_order, MenuItem.id).all()
    visible_items = [
        item for item in candidates
        if item.is_all_day or period in parse_meal_periods_json(item.meal_periods)
    ]

    visible_category_ids = {item.category_id for item in visible_items}
    cat_query = db.query(MenuCategory).filter(
        MenuCategory.restaurant_id == actor.restaurant_id,
        MenuCategory.is_active.is_(True),
    )
    if food_type:
        cat_query = cat_query.filter(MenuCategory.food_type.in_(["BOTH", food_type]))
    categories = (
        cat_query.filter(MenuCategory.id.in_(visible_category_ids)).order_by(MenuCategory.display_order).all()
        if visible_category_ids
        else []
    )

    return MenuOut(
        timezone=window.timezone,
        current_time_iso=window.local_now.isoformat(),
        active_period=serialise_period(target_period),
        next_period=None,
        seconds_until_change=0,
        periods=[serialise_period(p) for p in window.all_periods],
        categories=[
            MenuCategoryOut(id=c.id, name=c.name, food_type=c.food_type, display_order=c.display_order)
            for c in categories
        ],
        items=[serialise_public_menu_item(item) for item in visible_items],
    )


@router.post("/menu/categories")
def create_category(
    payload: CategoryCreateIn,
    actor: Actor = Depends(require_roles("MANAGER", "CASHIER")),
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
    bump_restaurant_menu_version(actor.restaurant_id)
    db.refresh(category)
    return {
        "id": category.id,
        "name": category.name,
        "food_type": category.food_type,
        "display_order": category.display_order,
        "is_active": category.is_active,
    }


@router.patch("/menu/categories/{category_id}")
def update_category(
    category_id: int,
    payload: CategoryUpdateIn,
    actor: Actor = Depends(require_roles("MANAGER", "CASHIER")),
    db: Session = Depends(get_db),
):
    category = db.query(MenuCategory).filter_by(id=category_id, restaurant_id=actor.restaurant_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Menu category not found")
    if payload.name is not None:
        dup = db.query(MenuCategory).filter(
            MenuCategory.restaurant_id == actor.restaurant_id,
            MenuCategory.id != category.id,
            func.lower(MenuCategory.name) == payload.name.casefold(),
        ).first()
        if dup:
            raise HTTPException(status_code=409, detail="Another category with that name already exists")
        category.name = payload.name
    if payload.food_type is not None:
        category.food_type = payload.food_type
    if payload.display_order is not None:
        category.display_order = payload.display_order
    if payload.is_active is not None:
        category.is_active = payload.is_active
    db.commit()
    bump_restaurant_menu_version(actor.restaurant_id)
    return {
        "id": category.id,
        "name": category.name,
        "food_type": category.food_type,
        "display_order": category.display_order,
        "is_active": category.is_active,
    }


@router.post("/menu/items")
def create_menu_item(
    payload: MenuItemCreateIn,
    actor: Actor = Depends(require_roles("MANAGER", "CASHIER")),
    db: Session = Depends(get_db),
):
    category = db.query(MenuCategory).filter_by(
        id=payload.category_id, restaurant_id=actor.restaurant_id, is_active=True
    ).first()
    if not category:
        raise HTTPException(status_code=404, detail="Menu category not found")

    if payload.availability_status is not None:
        target_status = payload.availability_status
    elif payload.is_available is True:
        target_status = "AVAILABLE"
    elif payload.is_available is False:
        target_status = "OUT_OF_STOCK"
    else:
        target_status = "AVAILABLE" if (payload.dietary_verified and payload.food_type in {"VEG", "NON_VEG"}) else "DRAFT"

    # Legacy API callers that supply a price, VEG/NON_VEG, and is_available=True directly
    # without setting dietary_verified explicitly still need explicit confirmation or flag:
    # require dietary_verified when publishing via UI; allow setting dietary_verified=True
    # when price and explicit VEG/NON_VEG are provided only if caller didn't leave UNVERIFIED.
    dietary_verified = payload.dietary_verified or (
        payload.is_available is True
        and payload.food_type in {"VEG", "NON_VEG"}
        and payload.price_paise is not None
    )
    periods = list(dict.fromkeys(payload.meal_periods))
    if not periods and not payload.is_all_day and payload.is_available is True and payload.availability_status is None:
        # Backwards compatibility for legacy callers that did not pass meal_periods
        is_all_day = True
    else:
        is_all_day = payload.is_all_day

    _validate_item_for_publish(
        category=category,
        food_type=payload.food_type,
        price_paise=payload.price_paise,
        availability_status=target_status,
        dietary_verified=dietary_verified,
        meal_periods=periods,
        is_all_day=is_all_day,
    )

    ingredients_clean = [s.strip() for s in payload.ingredients if s.strip()]
    allergens_clean = [s.strip() for s in payload.allergens if s.strip()]
    accompaniments_clean = [s.strip() for s in payload.accompaniments if s.strip()]
    base_slug = (payload.slug or "").strip().lower()
    if not base_slug:
        import re as _re
        base_slug = _re.sub(r"[^a-z0-9]+", "-", payload.name.strip().lower()).strip("-")
    if base_slug:
        candidate_slug = base_slug
        suffix = 2
        while db.query(MenuItem.id).filter_by(restaurant_id=actor.restaurant_id, slug=candidate_slug).first():
            candidate_slug = f"{base_slug}-{suffix}"
            suffix += 1
        base_slug = candidate_slug

    item = MenuItem(
        restaurant_id=actor.restaurant_id,
        category_id=category.id,
        slug=base_slug,
        name=payload.name,
        description=payload.description,
        chef_description=payload.chef_description,
        food_type=payload.food_type,
        price_paise=payload.price_paise,
        spice_level=payload.spice_level,
        spice_profile=payload.spice_profile,
        is_chef_signature=payload.is_chef_signature,
        ingredients=json.dumps(ingredients_clean),
        allergens=json.dumps(allergens_clean),
        preparation_method=payload.preparation_method.strip(),
        speciality=payload.speciality.strip(),
        accompaniments=json.dumps(accompaniments_clean),
        serving_information=payload.serving_information.strip(),
        nutrition_information=payload.nutrition_information.strip(),
        description_version=1,
        info_audit_status=payload.info_audit_status.strip() or "COMPLETE",
        audit_notes=payload.audit_notes.strip(),
        image_url=payload.image_url,
        availability_status=target_status,
        is_available=target_status == "AVAILABLE",
        is_archived=False,
        dietary_verified=dietary_verified,
        ingredients_verified=payload.ingredients_verified or bool(ingredients_clean),
        meal_periods=json.dumps(periods),
        is_all_day=is_all_day,
    )
    if payload.variants:
        _sync_item_variants(item, payload.variants)
    db.add(item)
    db.flush()
    actor_user = db.get(StaffUser, actor.subject_id)
    price_desc = f"₹{item.price_paise / 100:.2f}" if item.price_paise is not None else "Price unconfigured"
    record_menu_audit(
        db,
        restaurant_id=actor.restaurant_id,
        menu_item_id=item.id,
        item_name=item.name,
        actor_user=actor_user,
        actor_role=actor.role,
        action="ITEM_CREATED",
        details=f"Category: {category.name} | {item.food_type} | {price_desc} | Status: {item.availability_status}",
    )
    db.commit()
    bump_restaurant_menu_version(actor.restaurant_id)
    db.refresh(item)
    return _serialise_manager_item(item)


@router.patch("/menu/items/{item_id}")
def update_menu_item(
    item_id: int,
    payload: MenuItemUpdateIn,
    actor: Actor = Depends(require_roles("MANAGER", "CASHIER")),
    db: Session = Depends(get_db),
):
    item = db.query(MenuItem).filter_by(
        id=item_id, restaurant_id=actor.restaurant_id, is_archived=False
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")

    next_category_id = payload.category_id if payload.category_id is not None else item.category_id
    category = db.query(MenuCategory).filter_by(
        id=next_category_id, restaurant_id=actor.restaurant_id, is_active=True
    ).first()
    if not category:
        raise HTTPException(status_code=404, detail="Menu category not found")

    next_food_type = payload.food_type if payload.food_type is not None else item.food_type
    next_price = None if payload.clear_price else (payload.price_paise if payload.price_paise is not None else item.price_paise)
    next_spice = None if payload.clear_spice_level else (payload.spice_level if payload.spice_level is not None else item.spice_level)
    next_status = payload.availability_status if payload.availability_status is not None else item.availability_status
    next_dietary_verified = payload.dietary_verified if payload.dietary_verified is not None else item.dietary_verified
    next_periods = list(dict.fromkeys(payload.meal_periods)) if payload.meal_periods is not None else parse_meal_periods_json(item.meal_periods)
    next_all_day = payload.is_all_day if payload.is_all_day is not None else item.is_all_day

    _validate_item_for_publish(
        category=category,
        food_type=next_food_type,
        price_paise=next_price,
        availability_status=next_status,
        dietary_verified=next_dietary_verified,
        meal_periods=next_periods,
        is_all_day=next_all_day,
    )

    old_name = item.name
    old_price = item.price_paise
    old_status = item.availability_status

    item.category_id = category.id
    if payload.name is not None:
        item.name = payload.name
    if payload.description is not None:
        item.description = payload.description
    if payload.chef_description is not None:
        item.chef_description = payload.chef_description
    item.food_type = next_food_type
    item.price_paise = next_price
    item.spice_level = next_spice
    if payload.spice_profile is not None:
        item.spice_profile = payload.spice_profile
    if payload.is_chef_signature is not None:
        item.is_chef_signature = payload.is_chef_signature
    if payload.variants is not None:
        _sync_item_variants(item, payload.variants)
        changes.append(f"Variants updated ({len(payload.variants)})") if False else None
    if payload.ingredients is not None:
        item.ingredients = json.dumps([s.strip() for s in payload.ingredients if s.strip()])
    if payload.allergens is not None:
        item.allergens = json.dumps([s.strip() for s in payload.allergens if s.strip()])
    if payload.preparation_method is not None:
        item.preparation_method = payload.preparation_method.strip()
    if payload.speciality is not None:
        item.speciality = payload.speciality.strip()
    if payload.accompaniments is not None:
        item.accompaniments = json.dumps([s.strip() for s in payload.accompaniments if s.strip()])
    if payload.serving_information is not None:
        item.serving_information = payload.serving_information.strip()
    if payload.nutrition_information is not None:
        item.nutrition_information = payload.nutrition_information.strip()
    if payload.info_audit_status is not None:
        item.info_audit_status = payload.info_audit_status.strip() or item.info_audit_status
    if payload.audit_notes is not None:
        item.audit_notes = payload.audit_notes.strip()
    if any(
        val is not None
        for val in (
            payload.name,
            payload.description,
            payload.chef_description,
            payload.price_paise,
            payload.spice_level,
            payload.spice_profile,
            payload.ingredients,
            payload.allergens,
            payload.preparation_method,
            payload.speciality,
            payload.accompaniments,
            payload.serving_information,
            payload.nutrition_information,
            payload.variants,
        )
    ) or payload.clear_price or payload.clear_spice_level:
        item.description_version = int(getattr(item, "description_version", 1) or 1) + 1
    if payload.clear_image_url:
        previous_prefix = f"/api/public/media/{actor.restaurant_id}/"
        if item.image_url and item.image_url.startswith(previous_prefix):
            old_name = item.image_url.removeprefix(previous_prefix)
            rest_dir = (UPLOAD_ROOT / str(actor.restaurant_id)).resolve()
            old_path = (rest_dir / old_name).resolve()
            if old_path.parent == rest_dir and old_path.is_file():
                old_path.unlink(missing_ok=True)
        item.image_url = None
    elif payload.image_url is not None:
        item.image_url = payload.image_url
    item.availability_status = next_status
    item.is_available = next_status == "AVAILABLE"
    item.dietary_verified = next_dietary_verified
    if payload.ingredients_verified is not None:
        item.ingredients_verified = payload.ingredients_verified
    item.meal_periods = json.dumps(next_periods)
    item.is_all_day = next_all_day

    changes: list[str] = []
    if old_name != item.name:
        changes.append(f"Name: {old_name} -> {item.name}")
    if old_price != item.price_paise:
        prev_str = f"₹{old_price / 100:.2f}" if old_price is not None else "Unset"
        next_str = f"₹{item.price_paise / 100:.2f}" if item.price_paise is not None else "Unset"
        changes.append(f"Price: {prev_str} -> {next_str}")
    if old_status != item.availability_status:
        changes.append(f"Status: {old_status} -> {item.availability_status}")
    actor_user = db.get(StaffUser, actor.subject_id)
    record_menu_audit(
        db,
        restaurant_id=actor.restaurant_id,
        menu_item_id=item.id,
        item_name=item.name,
        actor_user=actor_user,
        actor_role=actor.role,
        action="PRICE_UPDATED" if old_price != item.price_paise and len(changes) == 1 else "ITEM_UPDATED",
        details=" | ".join(changes) if changes else "Updated dish details",
    )

    db.commit()
    bump_restaurant_menu_version(actor.restaurant_id)
    db.refresh(item)
    schedule_dish_revalidation(actor.restaurant_id, item.id)
    return _serialise_manager_item(item)


@router.patch("/menu/items/{item_id}/availability")
def set_item_availability(
    item_id: int,
    payload: AvailabilityUpdateIn,
    actor: Actor = Depends(require_roles("MANAGER", "CASHIER")),
    db: Session = Depends(get_db),
):
    item = db.query(MenuItem).filter_by(
        id=item_id, restaurant_id=actor.restaurant_id, is_archived=False
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")

    if payload.availability_status is not None:
        target_status = payload.availability_status
    elif payload.is_available is True:
        target_status = "AVAILABLE"
    elif payload.is_available is False:
        target_status = "OUT_OF_STOCK"
    else:
        raise HTTPException(status_code=422, detail="Provide availability_status or is_available")

    category = db.get(MenuCategory, item.category_id)
    if not category:
        raise HTTPException(status_code=404, detail="Menu category not found")

    _validate_item_for_publish(
        category=category,
        food_type=item.food_type,
        price_paise=item.price_paise,
        availability_status=target_status,
        dietary_verified=item.dietary_verified,
        meal_periods=parse_meal_periods_json(item.meal_periods),
        is_all_day=item.is_all_day,
    )

    old_status = item.availability_status
    item.availability_status = target_status
    item.is_available = target_status == "AVAILABLE"
    actor_user = db.get(StaffUser, actor.subject_id)
    record_menu_audit(
        db,
        restaurant_id=actor.restaurant_id,
        menu_item_id=item.id,
        item_name=item.name,
        actor_user=actor_user,
        actor_role=actor.role,
        action="AVAILABILITY_CHANGED",
        details=f"{old_status} -> {target_status}",
    )
    db.commit()
    bump_restaurant_menu_version(actor.restaurant_id)
    db.refresh(item)
    schedule_dish_revalidation(actor.restaurant_id, item.id)
    return _serialise_manager_item(item)


@router.delete("/menu/items/{item_id}")
def archive_menu_item(
    item_id: int,
    actor: Actor = Depends(require_roles("MANAGER", "CASHIER")),
    db: Session = Depends(get_db),
):
    item = db.query(MenuItem).filter_by(
        id=item_id, restaurant_id=actor.restaurant_id, is_archived=False
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    item.is_archived = True
    item.availability_status = "INACTIVE"
    item.is_available = False
    item.archived_at = datetime.now(timezone.utc)
    item.archived_by_staff_id = actor.subject_id
    actor_user = db.get(StaffUser, actor.subject_id)
    record_menu_audit(
        db,
        restaurant_id=actor.restaurant_id,
        menu_item_id=item.id,
        item_name=item.name,
        actor_user=actor_user,
        actor_role=actor.role,
        action="ITEM_DELETED",
        details="Archived from active menus while preserving order history",
    )
    db.commit()
    bump_restaurant_menu_version(actor.restaurant_id)
    DishNarrationService().invalidate_dish(item.id)
    return {"id": item.id, "is_archived": True, "message": f"{item.name} has been removed from the active menu"}


@router.post("/menu/items/{item_id}/restore")
def restore_menu_item(
    item_id: int,
    actor: Actor = Depends(require_roles("MANAGER", "CASHIER")),
    db: Session = Depends(get_db),
):
    item = db.query(MenuItem).filter_by(
        id=item_id, restaurant_id=actor.restaurant_id
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    can_publish = (
        item.food_type in {"VEG", "NON_VEG"}
        and item.dietary_verified
        and (item.is_all_day or bool(parse_meal_periods_json(item.meal_periods)))
    )
    next_status = "AVAILABLE" if can_publish else "DRAFT"
    item.is_archived = False
    item.archived_at = None
    item.archived_by_staff_id = None
    item.availability_status = next_status
    item.is_available = next_status == "AVAILABLE"
    actor_user = db.get(StaffUser, actor.subject_id)
    record_menu_audit(
        db,
        restaurant_id=actor.restaurant_id,
        menu_item_id=item.id,
        item_name=item.name,
        actor_user=actor_user,
        actor_role=actor.role,
        action="ITEM_RESTORED",
        details=f"Restored to {next_status}",
    )
    db.commit()
    bump_restaurant_menu_version(actor.restaurant_id)
    db.refresh(item)
    return _serialise_manager_item(item)


@router.get("/menu/audit-logs", response_model=list[MenuAuditLogOut])
def list_menu_audit_logs(
    actor: Actor = Depends(require_roles("MANAGER", "CASHIER")),
    db: Session = Depends(get_db),
):
    return (
        db.query(MenuAuditLog)
        .filter_by(restaurant_id=actor.restaurant_id)
        .order_by(MenuAuditLog.created_at.desc())
        .limit(100)
        .all()
    )


@router.post("/menu/items/{item_id}/image")
async def upload_menu_item_image(
    request: Request,
    item_id: int,
    file: UploadFile = File(...),
    actor: Actor = Depends(require_roles("MANAGER", "CASHIER")),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"upload-image:{actor.subject_id}:{client_ip(request)}", limit=30, window_seconds=60)
    item = db.query(MenuItem).filter_by(
        id=item_id, restaurant_id=actor.restaurant_id, is_archived=False
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")

    raw = await file.read(_MAX_IMAGE_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=422, detail="Uploaded image file is empty")
    if len(raw) > _MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image file must be 5 MB or smaller")

    ext = _detect_image_extension(raw)
    if ext is None:
        raise HTTPException(status_code=422, detail="Upload a valid JPEG, PNG, or WebP photograph")

    restaurant_dir = (UPLOAD_ROOT / str(actor.restaurant_id)).resolve()
    safe_name = f"{uuid4().hex}.{ext}"
    destination = (restaurant_dir / safe_name).resolve()
    if destination.parent != restaurant_dir:
        raise HTTPException(status_code=400, detail="Invalid upload destination")

    previous_prefix = f"/api/public/media/{actor.restaurant_id}/"
    old_image_url = item.image_url

    def _optimize_and_write() -> None:
        restaurant_dir.mkdir(parents=True, exist_ok=True)
        raw_to_save = raw
        if len(raw) > 120_000:
            try:
                from io import BytesIO
                from PIL import Image, ImageOps

                with Image.open(BytesIO(raw)) as uploaded_im:
                    fitted = ImageOps.contain(ImageOps.exif_transpose(uploaded_im), (1080, 810), method=Image.Resampling.LANCZOS)
                    buf = BytesIO()
                    if ext == "webp":
                        fitted.convert("RGB").save(buf, format="WEBP", quality=82, method=6)
                    elif ext == "png":
                        fitted.save(buf, format="PNG", optimize=True)
                    else:
                        fitted.convert("RGB").save(buf, format="JPEG", quality=82, optimize=True)
                    candidate = buf.getvalue()
                    if 0 < len(candidate) < len(raw):
                        raw_to_save = candidate
            except Exception:
                raw_to_save = raw

        tmp_dest = destination.with_suffix(f"{destination.suffix}.tmp")
        tmp_dest.write_bytes(raw_to_save)
        tmp_dest.replace(destination)

        if old_image_url and old_image_url.startswith(previous_prefix):
            old_name = old_image_url.removeprefix(previous_prefix)
            old_path = (restaurant_dir / old_name).resolve()
            if old_path.parent == restaurant_dir and old_path.is_file() and old_path != destination:
                old_path.unlink(missing_ok=True)

    await asyncio.to_thread(_optimize_and_write)

    item.image_url = f"{previous_prefix}{safe_name}"
    actor_user = db.get(StaffUser, actor.subject_id)
    record_menu_audit(
        db,
        restaurant_id=actor.restaurant_id,
        menu_item_id=item.id,
        item_name=item.name,
        actor_user=actor_user,
        actor_role=actor.role,
        action="IMAGE_UPDATED",
        details="Uploaded new dish photograph",
    )
    db.commit()
    bump_restaurant_menu_version(actor.restaurant_id)
    db.refresh(item)
    return {"id": item.id, "image_url": item.image_url}


@router.get("/tax-config")
def get_tax_config(actor: Actor = Depends(require_roles("MANAGER")), db: Session = Depends(get_db)):
    config = db.query(RestaurantTaxConfig).filter_by(restaurant_id=actor.restaurant_id).first()
    if not config:
        return {"cgst_rate_bps": 0, "sgst_rate_bps": 0, "tax_inclusive": False, "tax_label": "Tax configuration not set", "is_demo": False}
    return {
        "cgst_rate_bps": config.cgst_rate_bps,
        "sgst_rate_bps": config.sgst_rate_bps,
        "tax_inclusive": bool(config.tax_inclusive),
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
    config.tax_inclusive = payload.tax_inclusive
    config.tax_label = payload.tax_label.strip()
    db.commit()
    return {
        "cgst_rate_bps": config.cgst_rate_bps,
        "sgst_rate_bps": config.sgst_rate_bps,
        "tax_inclusive": bool(config.tax_inclusive),
        "tax_label": config.tax_label,
        "is_demo": "demo" in config.tax_label.casefold(),
    }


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
        roles={"WAITER", "MANAGER"},
    )
    await customer_hub.close_session(session.id)
    return {"session_id": session.id, "status": session.status, "message": f"Table {table.table_number} session closed"}


@router.get("/restaurant-profile")
def get_restaurant_profile(actor: Actor = Depends(require_roles("MANAGER")), db: Session = Depends(get_db)):
    restaurant = db.get(Restaurant, actor.restaurant_id)
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return {
        "id": restaurant.id,
        "name": restaurant.name,
        "display_name": restaurant.display_name or restaurant.name,
        "slug": restaurant.slug,
        "tagline": restaurant.tagline,
        "timezone": restaurant.timezone,
        "hide_unavailable_items": bool(restaurant.hide_unavailable_items),
    }


@router.patch("/restaurant-profile")
async def update_restaurant_profile(
    payload: RestaurantProfileUpdateIn,
    actor: Actor = Depends(require_roles("MANAGER")),
    db: Session = Depends(get_db),
):
    restaurant = db.get(Restaurant, actor.restaurant_id)
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    prev_name = restaurant.name
    prev_display = restaurant.display_name or restaurant.name
    restaurant.name = payload.name.strip()
    restaurant.display_name = payload.display_name.strip()
    if payload.tagline is not None:
        restaurant.tagline = payload.tagline.strip()
    if payload.hide_unavailable_items is not None:
        restaurant.hide_unavailable_items = payload.hide_unavailable_items

    actor_user = db.get(StaffUser, actor.subject_id)
    record_menu_audit(
        db,
        restaurant_id=actor.restaurant_id,
        entity_type="RESTAURANT",
        menu_item_id=None,
        item_name="Restaurant Profile",
        actor_user=actor_user,
        actor_role=actor.role,
        action="RESTAURANT_NAME_UPDATED",
        details=(
            f"Previous: '{prev_name}' / Display '{prev_display}' -> "
            f"Updated: '{restaurant.name}' / Display '{restaurant.display_name}' (Manager #{actor.subject_id})"
        ),
    )
    db.commit()
    bump_restaurant_menu_version(actor.restaurant_id)
    db.refresh(restaurant)

    await staff_hub.broadcast(
        actor.restaurant_id,
        {
            "type": "RESTAURANT_PROFILE_UPDATED",
            "name": restaurant.name,
            "display_name": restaurant.display_name or restaurant.name,
            "hide_unavailable_items": bool(restaurant.hide_unavailable_items),
        },
        roles={"MANAGER", "CASHIER", "WAITER", "KITCHEN"},
    )
    return {
        "id": restaurant.id,
        "name": restaurant.name,
        "display_name": restaurant.display_name or restaurant.name,
        "slug": restaurant.slug,
        "tagline": restaurant.tagline,
        "timezone": restaurant.timezone,
        "hide_unavailable_items": bool(restaurant.hide_unavailable_items),
        "message": "Restaurant profile & branding updated.",
    }


@router.get("/reports")
def get_restaurant_reports(actor: Actor = Depends(require_roles("MANAGER")), db: Session = Depends(get_db)):
    rid = actor.restaurant_id
    order_agg = (
        db.query(
            func.count(CustomerOrder.id),
            func.coalesce(func.sum(case((CustomerOrder.status == "CANCELLED", 1), else_=0)), 0),
            func.coalesce(func.sum(case((CustomerOrder.status.in_(("SERVED", "COMPLETED")), 1), else_=0)), 0),
            func.coalesce(
                func.sum(case((CustomerOrder.status != "CANCELLED", CustomerOrder.total_paise), else_=0)),
                0,
            ),
        )
        .filter(CustomerOrder.restaurant_id == rid)
        .one()
    )
    total_orders = int(order_agg[0] or 0)
    cancelled_orders = int(order_agg[1] or 0)
    completed_orders = int(order_agg[2] or 0)
    open_orders = total_orders - cancelled_orders - completed_orders
    gross_order_value_paise = int(order_agg[3] or 0)

    invoice_agg = (
        db.query(
            func.count(Invoice.id),
            func.coalesce(func.sum(case((Invoice.payment_status == "PAID", Invoice.total_paise), else_=0)), 0),
            func.coalesce(
                func.sum(case((Invoice.payment_status.in_(("PENDING", "PARTIAL")), Invoice.total_paise), else_=0)),
                0,
            ),
            func.coalesce(func.sum(Invoice.cgst_paise + Invoice.sgst_paise), 0),
        )
        .filter(Invoice.restaurant_id == rid, Invoice.payment_status != "VOID")
        .one()
    )
    invoices_count = int(invoice_agg[0] or 0)
    paid_revenue_paise = int(invoice_agg[1] or 0)
    pending_revenue_paise = int(invoice_agg[2] or 0)
    total_tax_paise = int(invoice_agg[3] or 0)

    top_rows = (
        db.query(
            OrderItem.item_name_snapshot,
            OrderItem.food_type,
            func.sum(OrderItem.quantity).label("qty"),
            func.sum(OrderItem.line_total_paise).label("rev"),
        )
        .join(CustomerOrder, CustomerOrder.id == OrderItem.order_id)
        .filter(
            CustomerOrder.restaurant_id == rid,
            CustomerOrder.status != "CANCELLED",
            OrderItem.status != "CANCELLED",
        )
        .group_by(OrderItem.item_name_snapshot, OrderItem.food_type)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(8)
        .all()
    )
    top_dishes = [
        {"name": name, "food_type": food_type, "quantity_sold": int(qty), "revenue_paise": int(rev)}
        for name, food_type, qty, rev in top_rows
    ]

    completed_service_calls = db.query(func.count(ServiceRequest.id)).filter_by(
        restaurant_id=rid, status="COMPLETED"
    ).scalar() or 0

    return {
        "total_orders": total_orders,
        "open_orders": open_orders,
        "completed_orders": completed_orders,
        "cancelled_orders": cancelled_orders,
        "gross_order_value_paise": gross_order_value_paise,
        "invoices_count": invoices_count,
        "paid_revenue_paise": paid_revenue_paise,
        "pending_revenue_paise": pending_revenue_paise,
        "total_tax_collected_paise": total_tax_paise,
        "completed_service_calls": completed_service_calls,
        "top_dishes": top_dishes,
    }


@router.get("/reviews")
def list_manager_customer_reviews(actor: Actor = Depends(require_roles("MANAGER")), db: Session = Depends(get_db)):
    rows = (
        db.query(FoodReview, MenuItem.name, MenuItem.food_type)
        .join(MenuItem, MenuItem.id == FoodReview.menu_item_id)
        .filter(FoodReview.restaurant_id == actor.restaurant_id)
        .order_by(FoodReview.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": review.id,
            "menu_item_id": review.menu_item_id,
            "dish_name": dish_name,
            "food_type": food_type,
            "reviewer_name": review.reviewer_name,
            "rating": review.rating,
            "spice_feedback": review.spice_feedback,
            "comment": review.comment,
            "is_verified": review.is_verified,
            "created_at": review.created_at,
        }
        for review, dish_name, food_type in rows
    ]


@router.get("/pulse")
def get_dineflow_pulse(
    range: str = Query(default="7d", pattern="^(today|7d|30d|custom)$"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    period: str = Query(default="ALL"),
    actor: Actor = Depends(require_roles("MANAGER")),
    db: Session = Depends(get_db),
):
    return compute_restaurant_pulse(
        db=db,
        restaurant_id=actor.restaurant_id,
        range_key=range,
        start_date=start_date,
        end_date=end_date,
        period_filter=period,
    )
