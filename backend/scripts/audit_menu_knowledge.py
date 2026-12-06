"""Comprehensive Menu Food Knowledge & Asset Completeness Audit Generator.

Inspects all persisted MenuItem records (and defaults against OFFICIAL_MENU_CATALOG)
to verify:
- descriptions (never stub/empty)
- structured preparation method, speciality, accompaniments, serving info, nutrition info
- verified vs unverified ingredients & allergens
- image presence on disk under frontend/public/food-images
- selectable variants and info_audit_status flags

Run from backend/:
    .venv/bin/python -m scripts.audit_menu_knowledge --markdown-out ../FOOD_COMPLETENESS_AUDIT.md
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from sqlalchemy.orm import selectinload

from . import __name__ as _pkg  # noqa: F401
from app.catalog_data import OFFICIAL_MENU_CATALOG
from app.database import SessionLocal
from app.models import MenuItem, Restaurant

PUBLIC_DIR = Path(__file__).resolve().parents[2] / "frontend" / "public"

_FORBIDDEN_CLAIMS = (
    "boosts immunity",
    "controls diabetes",
    "weight loss",
    "burn fat",
    "cures",
    "guaranteed allergen-free",
    "100% allergen free",
)


def _parse_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x).strip() for x in parsed if str(x).strip()]
    except Exception:
        pass
    return []


def run_audit(markdown_out: Path | None = None) -> dict:
    with SessionLocal() as db:
        restaurant = db.query(Restaurant).order_by(Restaurant.id.asc()).first()
        if not restaurant:
            raise RuntimeError("No restaurant record found in database.")
        items = (
            db.query(MenuItem)
            .options(selectinload(MenuItem.variants))
            .filter(MenuItem.restaurant_id == restaurant.id, MenuItem.is_archived.is_(False))
            .order_by(MenuItem.id.asc())
            .all()
        )

        rows: list[dict] = []
        status_counts: Counter[str] = Counter()
        gaps: list[str] = []

        for item in items:
            ingredients = _parse_list(item.ingredients)
            allergens = _parse_list(item.allergens)
            accompaniments = _parse_list(item.accompaniments)
            rel_img = (item.image_url or "").lstrip("/")
            img_exists = bool(rel_img and (PUBLIC_DIR / rel_img).is_file())

            item_flags: list[str] = []
            if not (item.description or "").strip():
                item_flags.append("MISSING_DESCRIPTION")
            if not (item.preparation_method or "").strip():
                item_flags.append("MISSING_PREPARATION_METHOD")
            if not (item.speciality or "").strip():
                item_flags.append("MISSING_SPECIALITY")
            if not (item.serving_information or "").strip():
                item_flags.append("MISSING_SERVING_INFO")
            if not (item.nutrition_information or "").strip():
                item_flags.append("MISSING_NUTRITION_INFO")
            if not ingredients:
                item_flags.append("MISSING_INGREDIENTS")
            if not item.ingredients_verified:
                item_flags.append("INGREDIENTS_UNVERIFIED")
            if item.spice_level is None and (not item.spice_profile or item.spice_profile == "Not specified"):
                item_flags.append("SPICE_UNSPECIFIED")
            if not img_exists:
                item_flags.append("MISSING_IMAGE")

            combined_text = " ".join([
                item.description or "",
                item.chef_description or "",
                item.preparation_method or "",
                item.speciality or "",
                item.serving_information or "",
                item.nutrition_information or "",
                item.audit_notes or "",
            ]).lower()
            for bad in _FORBIDDEN_CLAIMS:
                if bad in combined_text:
                    item_flags.append(f"FORBIDDEN_CLAIM:{bad}")

            audit_status = item.info_audit_status or "COMPLETE"
            if not img_exists and audit_status == "COMPLETE":
                audit_status = "MISSING_IMAGE"
            status_counts[audit_status] += 1

            if item_flags:
                gaps.append(f"{item.name} ({item.slug}): {', '.join(item_flags)}")

            rows.append({
                "id": item.id,
                "slug": item.slug,
                "name": item.name,
                "food_type": item.food_type,
                "price_paise": item.price_paise,
                "variant_count": len(item.variants or []),
                "ingredients_count": len(ingredients),
                "allergens_count": len(allergens),
                "accompaniments_count": len(accompaniments),
                "ingredients_verified": bool(item.ingredients_verified),
                "image_present": img_exists,
                "info_audit_status": audit_status,
                "flags": item_flags,
            })

    summary = {
        "restaurant": restaurant.name,
        "total_active_items": len(rows),
        "expected_catalog_items": len(OFFICIAL_MENU_CATALOG),
        "status_counts": dict(status_counts),
        "images_present": sum(1 for r in rows if r["image_present"]),
        "images_missing": [r["name"] for r in rows if not r["image_present"]],
        "ingredients_verified_count": sum(1 for r in rows if r["ingredients_verified"]),
        "ingredients_unverified_items": [r["name"] for r in rows if not r["ingredients_verified"]],
        "gaps_count": len(gaps),
    }

    if markdown_out:
        lines = [
            "# DineFlow Food Information Completeness Audit Report",
            "",
            f"- **Restaurant**: {summary['restaurant']}",
            f"- **Active Catalogue Items Audited**: {summary['total_active_items']} / {summary['expected_catalog_items']}",
            f"- **Images Present on Disk**: {summary['images_present']} / {summary['total_active_items']}",
            f"- **Ingredients Verified in Source Menu**: {summary['ingredients_verified_count']} / {summary['total_active_items']}",
            f"- **Audit Status Breakdown**: {json.dumps(summary['status_counts'], ensure_ascii=False)}",
            "",
            "## Missing Images (`UPLOAD_NEEDED`)",
            "",
        ]
        if summary["images_missing"]:
            for name in summary["images_missing"]:
                lines.append(f"- {name}")
        else:
            lines.append("- None — all menu items have verified food images on disk.")
        lines.extend([
            "",
            "## Items Requiring Kitchen / Manager Ingredient Confirmation",
            "",
        ])
        for name in summary["ingredients_unverified_items"]:
            lines.append(f"- {name} (`INGREDIENTS_UNVERIFIED` / `MANAGER_REVIEW_REQUIRED`: house additions not explicitly detailed in source menu)")
        lines.extend([
            "",
            "## Full Per-Item Audit Table",
            "",
            "| # | Dish Name | Dietary | Price (Rs) | Variants | Image | Ingredients | Audit Status | Notes / Gaps |",
            "|---:|---|---|---:|---:|---|---|---|---|",
        ])
        for idx, r in enumerate(rows, start=1):
            rupees = f"{r['price_paise'] // 100}" if r["price_paise"] is not None else "TBC"
            img_label = "Present" if r["image_present"] else "UPLOAD_NEEDED"
            ing_label = f"{r['ingredients_count']} ({'Verified' if r['ingredients_verified'] else 'Base only'})"
            flags_str = ", ".join(r["flags"]) if r["flags"] else "None"
            lines.append(
                f"| {idx} | {r['name']} | {r['food_type']} | {rupees} | {r['variant_count']} | {img_label} | {ing_label} | `{r['info_audit_status']}` | {flags_str} |"
            )
        markdown_out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--markdown-out", type=Path, default=None)
    args = parser.parse_args()
    result = run_audit(markdown_out=args.markdown_out)
    print(json.dumps(result, indent=2, ensure_ascii=False))
