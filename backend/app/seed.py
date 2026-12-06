"""Idempotent database seed and official 88-dish catalogue importer."""
from __future__ import annotations

import json
from dataclasses import dataclass

from pathlib import Path
from sqlalchemy import func
from sqlalchemy.orm import Session

from .catalog_data import LEGACY_SUPERSEDED_NAMES, MenuItemSpec, OFFICIAL_CATEGORIES_SPEC, OFFICIAL_MENU_CATALOG
from .catalog_knowledge import get_dish_knowledge
from .database import Base, SessionLocal, engine
from .db_upgrade import ensure_additive_columns
from .meal_periods import DEFAULT_MEAL_PERIODS, LEGACY_DEFAULT_BOUNDS, ensure_restaurant_meal_periods
from .models import (
    DiningTable,
    FoodReview,
    MealPeriodConfig,
    MenuCategory,
    MenuItem,
    MenuItemVariant,
    OrderItem,
    Restaurant,
    RestaurantTaxConfig,
    StaffUser,
)
from .security import hash_password

FOOD_IMAGES_DIR = Path(__file__).resolve().parents[2] / "frontend" / "public" / "food-images"


def _resolve_verified_image_url(configured_url: str | None) -> str | None:
    """Return local food image path only if curated asset exists (or if running backend-only bundle)."""
    if not configured_url:
        return None
    if configured_url.startswith("/food-images/"):
        filename = configured_url.removeprefix("/food-images/")
        if "/" in filename or "\\" in filename:
            return None
        if FOOD_IMAGES_DIR.is_dir():
            return configured_url if (FOOD_IMAGES_DIR / filename).is_file() else None
        return configured_url
    return configured_url


@dataclass
class SeedReport:
    restaurant_slug: str
    dry_run: bool
    overwrite_existing: bool
    categories_created: int = 0
    items_created: int = 0
    items_upgraded_from_legacy: int = 0
    items_overwritten: int = 0
    items_preserved: int = 0
    legacy_superseded_archived: int = 0
    legacy_superseded_removed: int = 0
    variants_synced: int = 0
    schedules_upgraded: int = 0

    def as_dict(self) -> dict:
        return {
            "restaurant_slug": self.restaurant_slug,
            "dry_run": self.dry_run,
            "overwrite_existing": self.overwrite_existing,
            "official_catalog_total": len(OFFICIAL_MENU_CATALOG),
            "categories_created": self.categories_created,
            "items_created": self.items_created,
            "items_upgraded_from_legacy": self.items_upgraded_from_legacy,
            "items_overwritten": self.items_overwritten,
            "items_preserved": self.items_preserved,
            "legacy_superseded_archived": self.legacy_superseded_archived,
            "legacy_superseded_removed": self.legacy_superseded_removed,
            "variants_synced": self.variants_synced,
            "schedules_upgraded": self.schedules_upgraded,
        }


def _apply_spec_to_item(item: MenuItem, spec: MenuItemSpec, category_id: int) -> int:
    knowledge = get_dish_knowledge(spec.slug)
    item.category_id = category_id
    item.slug = spec.slug
    item.name = spec.name
    item.description = spec.description
    item.food_type = spec.food_type
    item.price_paise = spec.price_paise
    item.spice_level = spec.spice_level
    item.spice_profile = spec.spice_profile
    item.is_chef_signature = spec.is_chef_signature
    item.image_url = _resolve_verified_image_url(spec.image_url)
    item.availability_status = "AVAILABLE"
    item.is_available = True
    item.is_archived = False
    item.dietary_verified = True
    item.meal_periods = json.dumps(list(spec.meal_periods))
    item.is_all_day = spec.is_all_day

    if knowledge:
        item.ingredients = json.dumps(list(knowledge.ingredients))
        item.allergens = json.dumps(list(knowledge.allergens))
        item.preparation_method = knowledge.preparation_method
        item.speciality = knowledge.speciality
        item.accompaniments = json.dumps(list(knowledge.accompaniments))
        item.serving_information = knowledge.serving_information
        item.nutrition_information = knowledge.nutrition_information
        item.ingredients_verified = knowledge.ingredients_verified
        item.info_audit_status = knowledge.info_audit_status if item.image_url else (
            "MANAGER_REVIEW_REQUIRED" if knowledge.info_audit_status == "MANAGER_REVIEW_REQUIRED" else "MISSING_IMAGE"
        )
        item.audit_notes = knowledge.audit_notes
        item.description_version = max(1, int(getattr(item, "description_version", 1) or 1))

    item.variants.clear()
    for idx, var in enumerate(spec.variants):
        item.variants.append(
            MenuItemVariant(
                label=var.label,
                price_paise=var.price_paise,
                is_default=var.is_default,
                is_available=True,
                display_order=idx,
            )
        )
    return len(spec.variants)


def _hydrate_missing_knowledge(item: MenuItem, spec: MenuItemSpec) -> None:
    """Safely fill empty legacy knowledge fields and missing variant options without altering manager edits."""
    knowledge = get_dish_knowledge(spec.slug)
    changed = False
    if not (item.description or "").strip() and spec.description:
        item.description = spec.description
        changed = True
    if (item.spice_profile or "").strip().lower() in {"", "not specified"} and spec.spice_profile and spec.spice_profile != "Not specified":
        item.spice_profile = spec.spice_profile
        changed = True
    if not item.image_url and spec.image_url:
        resolved_img = _resolve_verified_image_url(spec.image_url)
        if resolved_img:
            item.image_url = resolved_img
            changed = True
    if knowledge:
        if (item.ingredients or "[]") == "[]" and knowledge.ingredients:
            item.ingredients = json.dumps(list(knowledge.ingredients))
            item.ingredients_verified = knowledge.ingredients_verified
            changed = True
        if (item.allergens or "[]") == "[]" and knowledge.allergens:
            item.allergens = json.dumps(list(knowledge.allergens))
            changed = True
        if not (item.preparation_method or "").strip() and knowledge.preparation_method:
            item.preparation_method = knowledge.preparation_method
            changed = True
        if not (item.speciality or "").strip() and knowledge.speciality:
            item.speciality = knowledge.speciality
            changed = True
        if (item.accompaniments or "[]") == "[]" and knowledge.accompaniments:
            item.accompaniments = json.dumps(list(knowledge.accompaniments))
            changed = True
        if not (item.serving_information or "").strip() and knowledge.serving_information:
            item.serving_information = knowledge.serving_information
            changed = True
        if not (item.nutrition_information or "").strip() and knowledge.nutrition_information:
            item.nutrition_information = knowledge.nutrition_information
            changed = True
        target_status = knowledge.info_audit_status
        if not item.image_url and target_status == "COMPLETE":
            target_status = "MISSING_IMAGE"
        if (item.info_audit_status or "COMPLETE") != target_status and (
            not item.ingredients_verified or item.info_audit_status == "MISSING_IMAGE"
        ):
            item.info_audit_status = target_status
            if not (item.audit_notes or "").strip() or (item.audit_notes or "").startswith("Awaiting dish"):
                item.audit_notes = knowledge.audit_notes
            changed = True
        elif not item.image_url and (item.info_audit_status or "COMPLETE") == "COMPLETE":
            item.info_audit_status = "MISSING_IMAGE"
            item.audit_notes = knowledge.audit_notes or "Awaiting dish photograph upload."
            changed = True
    if not item.variants and spec.variants:
        for idx, var in enumerate(spec.variants):
            item.variants.append(
                MenuItemVariant(
                    label=var.label,
                    price_paise=var.price_paise,
                    is_default=var.is_default,
                    is_available=True,
                    display_order=idx,
                )
            )
        changed = True
    if changed:
        item.description_version = (item.description_version or 1) + 1


def _upgrade_legacy_default_schedule(db: Session, restaurant_id: int) -> int:
    periods = ensure_restaurant_meal_periods(db, restaurant_id)
    by_key = {p.period_key: p for p in periods}
    is_exact_legacy_defaults = all(
        by_key.get(k) is not None
        and by_key[k].start_minute == bounds[0]
        and by_key[k].end_minute == bounds[1]
        for k, bounds in LEGACY_DEFAULT_BOUNDS.items()
    )
    if not is_exact_legacy_defaults:
        return 0
    upgraded = 0
    for tmpl in DEFAULT_MEAL_PERIODS:
        row = by_key[tmpl["period_key"]]
        row.start_minute = tmpl["start_minute"]
        row.end_minute = tmpl["end_minute"]
        row.heading = tmpl["heading"]
        row.tagline = tmpl["tagline"]
        upgraded += 1
    return upgraded


def seed_demo(db: Session, *, dry_run: bool = False, overwrite_existing: bool = False) -> SeedReport:
    """Idempotently populate the demo restaurant, staff roles, categories, and official 88-dish catalogue."""
    report = SeedReport(restaurant_slug="demo-cafe", dry_run=dry_run, overwrite_existing=overwrite_existing)

    restaurant = db.query(Restaurant).filter_by(slug="demo-cafe").first()
    if not restaurant:
        if dry_run:
            # Cannot flush into readonly dry-run without restaurant; return summary cleanly.
            report.items_created = len(OFFICIAL_MENU_CATALOG)
            report.categories_created = len(OFFICIAL_CATEGORIES_SPEC)
            return report
        restaurant = Restaurant(
            name="DineFlow Demo Café",
            display_name="DineFlow Demo Café",
            slug="demo-cafe",
            tagline="Scan • Explore • Order",
            timezone="Asia/Kolkata",
        )
        db.add(restaurant)
        db.flush()

    report.schedules_upgraded = _upgrade_legacy_default_schedule(db, restaurant.id)

    if not db.query(RestaurantTaxConfig).filter_by(restaurant_id=restaurant.id).first():
        db.add(
            RestaurantTaxConfig(
                restaurant_id=restaurant.id,
                cgst_rate_bps=250,
                sgst_rate_bps=250,
                tax_inclusive=False,
                tax_label="Demo GST configuration — replace before live use",
            )
        )

    for number in range(1, 9):
        t_num = f"{number:02d}"
        if not db.query(DiningTable).filter_by(restaurant_id=restaurant.id, table_number=t_num).first():
            db.add(DiningTable(restaurant_id=restaurant.id, table_number=t_num, capacity=4))

    demo_password = hash_password("Dineflow@123")
    staff = [
        ("Demo Manager", "manager@dineflow.local", "MANAGER", False),
        ("Riya Cashier", "cashier@dineflow.local", "CASHIER", True),
        ("Aarav Waiter", "waiter@dineflow.local", "WAITER", True),
        ("Kitchen Display", "kitchen@dineflow.local", "KITCHEN", False),
    ]
    for name, email, role, on_duty in staff:
        if not db.query(StaffUser).filter_by(email=email).first():
            db.add(
                StaffUser(
                    restaurant_id=restaurant.id,
                    name=name,
                    email=email,
                    password_hash=demo_password,
                    role=role,
                    is_on_duty=on_duty,
                )
            )

    categories: dict[str, MenuCategory] = {}
    for cat_name, cat_food_type, order in OFFICIAL_CATEGORIES_SPEC:
        cat = (
            db.query(MenuCategory)
            .filter(
                MenuCategory.restaurant_id == restaurant.id,
                func.lower(MenuCategory.name) == cat_name.casefold(),
            )
            .first()
        )
        if not cat:
            cat = MenuCategory(
                restaurant_id=restaurant.id,
                name=cat_name,
                food_type=cat_food_type,
                display_order=order,
            )
            if not dry_run:
                db.add(cat)
                db.flush()
            report.categories_created += 1
        elif cat.food_type != cat_food_type or cat.display_order != order:
            cat.food_type = cat_food_type
            cat.display_order = order
        categories[cat_name] = cat

    # Retire superseded legacy demo items cleanly without breaking any historical orders/reviews.
    official_slugs = {spec.slug for spec in OFFICIAL_MENU_CATALOG}
    existing_items = db.query(MenuItem).filter_by(restaurant_id=restaurant.id).all()
    items_by_slug = {it.slug: it for it in existing_items if it.slug}
    items_by_name = {it.name: it for it in existing_items}

    for legacy_name in LEGACY_SUPERSEDED_NAMES:
        legacy = items_by_name.get(legacy_name)
        if not legacy or legacy.slug in official_slugs:
            continue
        has_refs = bool(
            db.query(OrderItem.id).filter_by(menu_item_id=legacy.id).first()
            or db.query(FoodReview.id).filter_by(menu_item_id=legacy.id).first()
        )
        if has_refs:
            if not legacy.is_archived:
                legacy.is_archived = True
                legacy.availability_status = "INACTIVE"
                legacy.is_available = False
                report.legacy_superseded_archived += 1
        else:
            if not dry_run:
                db.delete(legacy)
                items_by_name.pop(legacy.name, None)
                if legacy.slug:
                    items_by_slug.pop(legacy.slug, None)
            report.legacy_superseded_removed += 1

    # Deactivate or remove unused legacy categories outside the official 10-category taxonomy.
    official_cat_names = {cat_name for cat_name, _, _ in OFFICIAL_CATEGORIES_SPEC}
    extra_cats = (
        db.query(MenuCategory)
        .filter(MenuCategory.restaurant_id == restaurant.id, MenuCategory.name.notin_(official_cat_names))
        .all()
    )
    for extra_cat in extra_cats:
        has_cat_items = db.query(MenuItem.id).filter_by(category_id=extra_cat.id).first() is not None
        if not has_cat_items:
            if not dry_run:
                db.delete(extra_cat)
        elif extra_cat.is_active:
            extra_cat.is_active = False

    # Import / upgrade all 88 official items idempotently using stable slugs.
    for spec in OFFICIAL_MENU_CATALOG:
        cat_obj = categories[spec.category]
        existing = items_by_slug.get(spec.slug) or items_by_name.get(spec.name)

        if existing is None:
            report.items_created += 1
            if not dry_run:
                item = MenuItem(
                    restaurant_id=restaurant.id,
                    category_id=cat_obj.id,
                    slug=spec.slug,
                    name=spec.name,
                    chef_description="",
                    ingredients="[]",
                    allergens="[]",
                    average_rating=0,
                    review_count=0,
                    ingredients_verified=False,
                )
                report.variants_synced += _apply_spec_to_item(item, spec, cat_obj.id)
                db.add(item)
            else:
                report.variants_synced += len(spec.variants)
        elif not existing.slug:
            # First-time upgrade of a pre-slug legacy record (e.g. from older 13-item draft)
            report.items_upgraded_from_legacy += 1
            if not dry_run:
                report.variants_synced += _apply_spec_to_item(existing, spec, cat_obj.id)
        elif overwrite_existing:
            report.items_overwritten += 1
            if not dry_run:
                report.variants_synced += _apply_spec_to_item(existing, spec, cat_obj.id)
        else:
            # Preserve existing seeded items (never overwrite manager edits blindly); only fill empty knowledge slots.
            if not dry_run:
                _hydrate_missing_knowledge(existing, spec)
            report.items_preserved += 1

    if dry_run:
        db.rollback()
    else:
        db.commit()
    return report


if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    ensure_additive_columns(engine)
    session = SessionLocal()
    try:
        summary = seed_demo(session)
        print("DineFlow official menu seed completed:", json.dumps(summary.as_dict(), indent=2))
    finally:
        session.close()
