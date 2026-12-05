import json
from pathlib import Path
import re

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..meal_periods import parse_meal_periods_json, resolve_menu_window, serialise_period
from ..models import DiningTable, FoodReview, MenuCategory, MenuItem, Restaurant
from ..schemas import MenuCategoryOut, MenuItemOut, MenuItemVariantOut, MenuOut, RestaurantOut, TableCheckOut

router = APIRouter(prefix="/public", tags=["public restaurant and menu"])
UPLOAD_ROOT = Path(__file__).resolve().parents[2] / "uploads" / "menu"
_SAFE_MEDIA_RE = re.compile(r"^[a-f0-9]{32}\.(jpg|png|webp)$")
_MEDIA_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


def _parse_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(entry) for entry in parsed]
    except (ValueError, TypeError):
        pass
    return []


def serialise_public_menu_item(item: MenuItem) -> MenuItemOut:
    variants = [
        MenuItemVariantOut(
            id=v.id,
            label=v.label,
            price_paise=v.price_paise,
            is_default=v.is_default,
            is_available=v.is_available,
            display_order=v.display_order,
        )
        for v in (item.variants or [])
    ]
    return MenuItemOut(
        id=item.id,
        category_id=item.category_id,
        slug=item.slug or "",
        name=item.name,
        description=item.description,
        chef_description=item.chef_description,
        food_type=item.food_type,
        price_paise=item.price_paise,
        spice_level=item.spice_level,
        spice_profile=item.spice_profile or "",
        is_chef_signature=bool(item.is_chef_signature),
        ingredients=_parse_json_list(item.ingredients),
        allergens=_parse_json_list(item.allergens),
        image_url=item.image_url,
        average_rating=item.average_rating / 100,
        review_count=item.review_count,
        availability_status=item.availability_status,
        is_available=bool(item.is_available and item.availability_status == "AVAILABLE"),
        dietary_verified=item.dietary_verified,
        ingredients_verified=item.ingredients_verified,
        meal_periods=parse_meal_periods_json(item.meal_periods),
        is_all_day=item.is_all_day,
        variants=variants,
    )


@router.get("/restaurants/{slug}", response_model=RestaurantOut)
def get_restaurant(slug: str, db: Session = Depends(get_db)):
    restaurant = db.query(Restaurant).filter(Restaurant.slug == slug, Restaurant.is_active.is_(True)).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return {
        "id": restaurant.id,
        "name": restaurant.name,
        "display_name": restaurant.display_name or restaurant.name,
        "slug": restaurant.slug,
        "logo_url": restaurant.logo_url,
        "tagline": restaurant.tagline,
        "timezone": restaurant.timezone,
        "hide_unavailable_items": bool(restaurant.hide_unavailable_items),
    }


@router.get("/restaurants/{slug}/tables/{table_number}/validate", response_model=TableCheckOut)
def validate_table(slug: str, table_number: str, db: Session = Depends(get_db)):
    restaurant = db.query(Restaurant).filter(Restaurant.slug == slug, Restaurant.is_active.is_(True)).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    normalized = table_number.strip().upper()
    table = db.query(DiningTable).filter_by(restaurant_id=restaurant.id, table_number=normalized, is_active=True).first()
    return TableCheckOut(
        valid=bool(table),
        table_number=table.table_number if table else normalized,
        message="Table verified" if table else "Please check the table number",
    )


@router.get("/restaurants/{slug}/menu", response_model=MenuOut)
def get_menu(
    slug: str,
    food_type: str | None = Query(default=None, pattern="^(VEG|NON_VEG)$"),
    category_name: str | None = Query(default=None, max_length=100),
    available_only: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    restaurant = db.query(Restaurant).filter(Restaurant.slug == slug, Restaurant.is_active.is_(True)).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    window = resolve_menu_window(db, restaurant)
    db.commit()

    hide_unavailable = bool(available_only or restaurant.hide_unavailable_items)
    allowed_statuses = ["AVAILABLE"] if hide_unavailable else ["AVAILABLE", "OUT_OF_STOCK"]
    item_query = (
        db.query(MenuItem)
        .options(selectinload(MenuItem.variants))
        .join(MenuCategory, MenuCategory.id == MenuItem.category_id)
        .filter(
            MenuItem.restaurant_id == restaurant.id,
            MenuItem.is_archived.is_(False),
            MenuItem.availability_status.in_(allowed_statuses),
            MenuItem.food_type.in_(["VEG", "NON_VEG"]),
            MenuItem.dietary_verified.is_(True),
            MenuCategory.is_active.is_(True),
        )
    )
    if available_only:
        item_query = item_query.filter(MenuItem.price_paise.is_not(None))
    if food_type:
        item_query = item_query.filter(MenuItem.food_type == food_type)
    if category_name:
        item_query = item_query.filter(func.lower(MenuCategory.name) == category_name.strip().casefold())

    candidate_items = item_query.order_by(MenuCategory.display_order, MenuItem.id).all()
    active_key = window.active_period.period_key if window.active_period else None

    visible_items: list[MenuItem] = []
    for item in candidate_items:
        if item.is_all_day:
            visible_items.append(item)
            continue
        if active_key and active_key in parse_meal_periods_json(item.meal_periods):
            visible_items.append(item)

    visible_category_ids = {item.category_id for item in visible_items}
    cat_query = db.query(MenuCategory).filter(
        MenuCategory.restaurant_id == restaurant.id,
        MenuCategory.is_active.is_(True),
    )
    if food_type:
        cat_query = cat_query.filter(MenuCategory.food_type.in_(["BOTH", food_type]))
    if visible_category_ids:
        cat_query = cat_query.filter(MenuCategory.id.in_(visible_category_ids))
        categories = cat_query.order_by(MenuCategory.display_order).all()
    else:
        categories = []

    return MenuOut(
        timezone=window.timezone,
        current_time_iso=window.local_now.isoformat(),
        active_period=serialise_period(window.active_period) if window.active_period else None,
        next_period=serialise_period(window.next_period) if window.next_period else None,
        seconds_until_change=window.seconds_until_change,
        is_transition=window.is_transition,
        transition_message=window.transition_message,
        hide_unavailable_items=bool(restaurant.hide_unavailable_items),
        periods=[serialise_period(p) for p in window.all_periods],
        categories=[
            MenuCategoryOut(id=c.id, name=c.name, food_type=c.food_type, display_order=c.display_order)
            for c in categories
        ],
        items=[serialise_public_menu_item(item) for item in visible_items],
    )


@router.get("/restaurants/{slug}/menu/items/{menu_item_id}/reviews")
def get_menu_item_reviews(slug: str, menu_item_id: int, db: Session = Depends(get_db)):
    restaurant = db.query(Restaurant).filter(Restaurant.slug == slug, Restaurant.is_active.is_(True)).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    item = db.query(MenuItem).filter_by(id=menu_item_id, restaurant_id=restaurant.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    reviews = (
        db.query(FoodReview)
        .filter_by(restaurant_id=restaurant.id, menu_item_id=item.id, is_visible=True)
        .order_by(FoodReview.created_at.desc())
        .limit(12)
        .all()
    )
    return [
        {
            "id": review.id,
            "reviewer_name": review.reviewer_name,
            "rating": review.rating,
            "spice_feedback": review.spice_feedback,
            "comment": review.comment,
            "is_verified": review.is_verified,
            "created_at": review.created_at,
        }
        for review in reviews
    ]


@router.get("/media/{restaurant_id}/{filename}")
def get_uploaded_media(restaurant_id: int, filename: str):
    if restaurant_id <= 0 or not _SAFE_MEDIA_RE.fullmatch(filename):
        raise HTTPException(status_code=404, detail="Media file not found")
    target = (UPLOAD_ROOT / str(restaurant_id) / filename).resolve()
    expected_parent = (UPLOAD_ROOT / str(restaurant_id)).resolve()
    if target.parent != expected_parent or not target.is_file():
        raise HTTPException(status_code=404, detail="Media file not found")
    ext = filename.rsplit(".", 1)[-1]
    return FileResponse(
        path=target,
        media_type=_MEDIA_TYPES[ext],
        headers={"Cache-Control": "public, max-age=86400"},
    )
