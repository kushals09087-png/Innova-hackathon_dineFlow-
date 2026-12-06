import json
import os
from pathlib import Path
import re

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..meal_periods import parse_meal_periods_json, resolve_menu_window, serialise_period
from ..models import DiningTable, FoodReview, MealPeriodConfig, MenuCategory, MenuItem, MenuItemVariant, Restaurant
from ..rate_limit import client_ip, rate_limiter
from ..response_cache import (
    bump_restaurant_menu_version,
    compute_etag,
    etag_matches,
    get_cached_menu_payload,
    get_restaurant_menu_version,
    store_cached_menu_payload,
)
from ..schemas import (
    CustomerVoicePreferencesOut,
    CustomerVoicePreferencesUpdateIn,
    MenuCategoryOut,
    MenuItemOut,
    MenuItemVariantOut,
    MenuOut,
    RestaurantOut,
    TableCheckOut,
)
from ..table_utils import normalise_table_input, resolve_restaurant_table
from ..voice.preferences import VoicePreferenceService
from ..voice.registry import LanguageCapabilityRegistry
from ..voice.translator import localize_verified_description, translate_term

router = APIRouter(prefix="/public", tags=["public restaurant and menu"])
UPLOAD_ROOT = (
    Path(os.environ["UPLOAD_DIR"]).resolve()
    if os.environ.get("UPLOAD_DIR")
    else (
        Path("/tmp/dineflow_uploads/menu")
        if os.environ.get("VERCEL")
        else Path(__file__).resolve().parents[2] / "uploads" / "menu"
    )
)
_SAFE_MEDIA_RE = re.compile(r"^[a-f0-9]{32}\.(jpg|png|webp)$")
_SAFE_GUEST_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{12,64}$")
_MEDIA_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
_public_registry = LanguageCapabilityRegistry()
_public_voice_prefs = VoicePreferenceService(_public_registry)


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


def _resolve_display_lang_key(lang: str | None) -> str:
    raw = (lang or "en-IN").strip().lower()
    if not raw or raw == "auto" or raw.startswith("en"):
        return "en"
    return _public_registry.get_spec(raw).code.split("-")[0]


def serialise_public_menu_item(item: MenuItem, lang: str = "en-IN") -> MenuItemOut:
    lang_key = _resolve_display_lang_key(lang)
    raw_ingredients = _parse_json_list(item.ingredients)
    raw_allergens = _parse_json_list(item.allergens)

    display_desc = item.description
    if lang_key != "en" and (item.description or "").strip():
        translated = localize_verified_description(item.description, lang_key)
        if translated:
            display_desc = translated

    display_spice = item.spice_profile or ""
    if lang_key != "en" and display_spice and display_spice.strip().lower() != "not specified":
        display_spice = translate_term(display_spice, lang_key)

    display_ingredients = (
        [translate_term(entry, lang_key) for entry in raw_ingredients]
        if lang_key != "en"
        else raw_ingredients
    )
    display_allergens = (
        [translate_term(entry, lang_key) for entry in raw_allergens]
        if lang_key != "en"
        else raw_allergens
    )

    display_accompaniments = (
        [translate_term(entry, lang_key) for entry in _parse_json_list(item.accompaniments)]
        if lang_key != "en"
        else _parse_json_list(item.accompaniments)
    )
    variants = [
        MenuItemVariantOut(
            id=v.id,
            label=translate_term(v.label, lang_key) if lang_key != "en" else v.label,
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
        description=display_desc,
        chef_description=item.chef_description,
        food_type=item.food_type,
        price_paise=item.price_paise,
        spice_level=item.spice_level,
        spice_profile=display_spice,
        is_chef_signature=bool(item.is_chef_signature),
        ingredients=display_ingredients,
        allergens=display_allergens,
        preparation_method=item.preparation_method or "",
        speciality=item.speciality or "",
        accompaniments=display_accompaniments,
        serving_information=item.serving_information or "",
        nutrition_information=item.nutrition_information or "",
        portion_options=[v.label for v in variants],
        description_version=int(getattr(item, "description_version", 1) or 1),
        info_audit_status=item.info_audit_status or "COMPLETE",
        audit_notes=item.audit_notes or "",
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
def get_restaurant(
    slug: str,
    if_none_match: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    restaurant = db.query(Restaurant).filter(Restaurant.slug == slug, Restaurant.is_active.is_(True)).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    payload = {
        "id": restaurant.id,
        "name": restaurant.name,
        "display_name": restaurant.display_name or restaurant.name,
        "slug": restaurant.slug,
        "logo_url": restaurant.logo_url,
        "tagline": restaurant.tagline,
        "timezone": restaurant.timezone,
        "hide_unavailable_items": bool(restaurant.hide_unavailable_items),
    }
    etag = compute_etag(
        f"rest:{restaurant.id}:{get_restaurant_menu_version(restaurant.id)}:{json.dumps(payload, sort_keys=True, separators=(',', ':'))}"
    )
    headers = {"ETag": etag, "Cache-Control": "public, max-age=30"}
    if etag_matches(if_none_match, etag):
        return Response(status_code=304, headers=headers)
    return JSONResponse(content=payload, headers=headers)


@router.get("/restaurants/{slug}/tables/{table_number}/validate", response_model=TableCheckOut)
def validate_table(request: Request, slug: str, table_number: str, db: Session = Depends(get_db)):
    rate_limiter.check(f"table-validate:{client_ip(request)}", limit=60, window_seconds=60)
    restaurant = db.query(Restaurant).filter(Restaurant.slug == slug, Restaurant.is_active.is_(True)).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    cleaned = normalise_table_input(table_number)
    table = resolve_restaurant_table(db, restaurant.id, table_number)
    return TableCheckOut(
        valid=bool(table),
        table_number=table.table_number if table else cleaned,
        message=(
            "Table verified"
            if table
            else "Table number not found. Please check the number with your restaurant staff."
        ),
    )


@router.get("/restaurants/{slug}/menu", response_model=MenuOut)
def get_menu(
    slug: str,
    food_type: str | None = Query(default=None, pattern="^(VEG|NON_VEG)$"),
    category_name: str | None = Query(default=None, max_length=100),
    available_only: bool = Query(default=False),
    lang: str = Query(default="en-IN", max_length=16),
    if_none_match: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    restaurant = db.query(Restaurant).filter(Restaurant.slug == slug, Restaurant.is_active.is_(True)).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    window = resolve_menu_window(db, restaurant)
    if db.new or db.dirty:
        db.commit()
        bump_restaurant_menu_version(restaurant.id)

    active_key = window.active_period.period_key if window.active_period else None
    next_key = window.next_period.period_key if window.next_period else None
    cat_filter_norm = category_name.strip().casefold() if category_name else ""
    menu_ver = get_restaurant_menu_version(restaurant.id)
    item_stamp = (
        db.query(
            func.max(MenuItem.updated_at),
            func.count(MenuItem.id),
            func.coalesce(func.sum(MenuItem.review_count), 0),
            func.coalesce(func.sum(MenuItem.price_paise), 0),
            func.coalesce(func.sum(MenuItem.description_version), 0),
        )
        .filter(MenuItem.restaurant_id == restaurant.id)
        .one()
    )
    variant_stamp = (
        db.query(
            func.count(MenuItemVariant.id),
            func.coalesce(func.sum(MenuItemVariant.price_paise), 0),
        )
        .join(MenuItem, MenuItem.id == MenuItemVariant.menu_item_id)
        .filter(MenuItem.restaurant_id == restaurant.id)
        .one()
    )
    cat_stamp = (
        db.query(func.count(MenuCategory.id), func.coalesce(func.sum(MenuCategory.display_order), 0))
        .filter(MenuCategory.restaurant_id == restaurant.id, MenuCategory.is_active.is_(True))
        .one()
    )
    max_period_ts = (
        db.query(func.max(MealPeriodConfig.updated_at))
        .filter(MealPeriodConfig.restaurant_id == restaurant.id)
        .scalar()
    )
    stamp_parts = (
        restaurant.id,
        menu_ver,
        active_key or "",
        next_key or "",
        bool(window.is_transition),
        bool(restaurant.hide_unavailable_items),
        food_type or "",
        cat_filter_norm,
        bool(available_only),
        lang,
        str(item_stamp),
        str(variant_stamp),
        str(cat_stamp),
        str(max_period_ts),
    )
    etag = compute_etag("|".join(str(p) for p in stamp_parts))
    headers = {"ETag": etag, "Cache-Control": "public, max-age=5"}
    if etag_matches(if_none_match, etag):
        return Response(status_code=304, headers=headers)

    cached_hit = get_cached_menu_payload(stamp_parts)
    if cached_hit:
        _, cached_payload = cached_hit
        live_payload = {
            **cached_payload,
            "current_time_iso": window.local_now.isoformat(),
            "seconds_until_change": window.seconds_until_change,
        }
        return JSONResponse(content=live_payload, headers=headers)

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
    if cat_filter_norm:
        item_query = item_query.filter(func.lower(MenuCategory.name) == cat_filter_norm)

    candidate_items = item_query.order_by(MenuCategory.display_order, MenuItem.id).all()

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

    menu_out = MenuOut(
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
        items=[serialise_public_menu_item(item, lang=lang) for item in visible_items],
    )
    encoded = jsonable_encoder(menu_out)
    store_cached_menu_payload(stamp_parts, etag, encoded, ttl_seconds=20.0)
    return JSONResponse(content=encoded, headers=headers)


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


def _validate_guest_token(token: str) -> str:
    cleaned = (token or "").strip()
    if not _SAFE_GUEST_TOKEN_RE.fullmatch(cleaned):
        raise HTTPException(status_code=422, detail="Invalid guest preference token")
    return cleaned


@router.get("/guest-preferences", response_model=CustomerVoicePreferencesOut)
def get_guest_voice_preferences(
    request: Request,
    x_guest_token: str = Header(default="", alias="X-Guest-Token"),
    guest_token: str = Query(default="", max_length=64),
    restaurant_slug: str = Query(default="", max_length=100),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"guest-prefs-get:{client_ip(request)}", limit=90, window_seconds=60)
    token = _validate_guest_token(x_guest_token or guest_token)
    pref = _public_voice_prefs.get_or_create_guest(db, token, restaurant_slug=restaurant_slug)
    return _public_voice_prefs.serialize(pref)


@router.put("/guest-preferences", response_model=CustomerVoicePreferencesOut)
def update_guest_voice_preferences(
    request: Request,
    payload: CustomerVoicePreferencesUpdateIn,
    x_guest_token: str = Header(default="", alias="X-Guest-Token"),
    guest_token: str = Query(default="", max_length=64),
    restaurant_slug: str = Query(default="", max_length=100),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"guest-prefs-put:{client_ip(request)}", limit=60, window_seconds=60)
    token = _validate_guest_token(x_guest_token or guest_token)
    return _public_voice_prefs.update_guest(db, token, payload, restaurant_slug=restaurant_slug)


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
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )
