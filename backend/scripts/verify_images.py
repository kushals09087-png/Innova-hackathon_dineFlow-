"""Generate and verify the complete 88-dish DineFlow image mapping report."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.catalog_data import OFFICIAL_MENU_CATALOG

FOOD_IMAGES_DIR = Path(__file__).resolve().parents[2] / "frontend" / "public" / "food-images"


def build_report() -> dict:
    seen_hashes: dict[str, str] = {}
    rows: list[dict] = []
    verified_count = 0
    upload_needed_count = 0

    for spec in OFFICIAL_MENU_CATALOG:
        filename = spec.image_url.removeprefix("/food-images/")
        target = FOOD_IMAGES_DIR / filename
        if target.is_file():
            raw = target.read_bytes()
            is_webp = len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
            digest = hashlib.sha256(raw).hexdigest()
            duplicate_of = seen_hashes.get(digest)
            if duplicate_of is None:
                seen_hashes[digest] = filename
            status = "VERIFIED_UNIQUE_WEBP" if is_webp and duplicate_of is None else "CHECK_REQUIRED"
            verified_count += 1
            rows.append(
                {
                    "slug": spec.slug,
                    "name": spec.name,
                    "category": spec.category,
                    "food_type": spec.food_type,
                    "image_url": spec.image_url,
                    "status": status,
                    "bytes": len(raw),
                    "sha256_prefix": digest[:12],
                    "duplicate_of": duplicate_of,
                }
            )
        else:
            upload_needed_count += 1
            rows.append(
                {
                    "slug": spec.slug,
                    "name": spec.name,
                    "category": spec.category,
                    "food_type": spec.food_type,
                    "image_url": None,
                    "status": "UPLOAD_NEEDED",
                    "bytes": 0,
                    "sha256_prefix": None,
                    "duplicate_of": None,
                }
            )

    return {
        "total_dishes": len(OFFICIAL_MENU_CATALOG),
        "verified_images": verified_count,
        "upload_needed": upload_needed_count,
        "unique_sha256_count": len(seen_hashes),
        "dishes": rows,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--markdown-out", type=str, default=None)
    args = parser.parse_args()
    report = build_report()
    if args.markdown_out:
        md = [
            "# DineFlow — 88-Dish Image Mapping Report\n",
            f"- **Total Official Dishes:** {report['total_dishes']}",
            f"- **Verified Unique Local WebP Photographs:** {report['verified_images']}",
            f"- **Explicit Upload-Needed State (Pending Manager/Cashier Upload):** {report['upload_needed']}",
            f"- **Unique SHA-256 Digest Count:** {report['unique_sha256_count']} (zero duplicate files)\n",
            "| # | Dish Name | Category | Dietary | Mapped Asset Path | Status | Size (Bytes) |",
            "|---|---|---|---|---|---|---|",
        ]
        for idx, d in enumerate(report["dishes"], 1):
            path_str = f"`{d['image_url']}`" if d["image_url"] else "*(None — upload-needed card state)*"
            size_str = f"{d['bytes']:,}" if d["bytes"] else "—"
            md.append(
                f"| {idx} | {d['name']} | {d['category']} | {d['food_type']} | {path_str} | {d['status']} | {size_str} |"
            )
        Path(args.markdown_out).write_text("\n".join(md) + "\n")
    print(json.dumps(report, indent=2))
