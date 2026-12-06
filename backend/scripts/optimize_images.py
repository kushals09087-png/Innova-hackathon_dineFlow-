"""Generate responsive WebP thumbnails (360x270) and optimized detail photos (720x540).

Uses Pillow if available on the host Python interpreter (macOS Anaconda Python 3.13 includes
PIL with libwebp). Preserves aspect ratio cleanly (4:3 center-fit) without degrading visual clarity.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from PIL import Image, ImageOps


def optimize_food_images(food_dir: Path, *, dry_run: bool = False) -> dict:
    thumbs_dir = food_dir / "thumbs"
    if not dry_run:
        thumbs_dir.mkdir(parents=True, exist_ok=True)

    webp_files = sorted(p for p in food_dir.glob("*.webp") if p.is_file())
    before_bytes = 0
    after_detail_bytes = 0
    after_thumb_bytes = 0
    processed = 0

    for path in webp_files:
        orig_sz = path.stat().st_size
        before_bytes += orig_sz

        with Image.open(path) as img:
            rgb = ImageOps.exif_transpose(img).convert("RGB")
            detail_img = ImageOps.fit(rgb, (720, 540), method=Image.Resampling.LANCZOS)
            thumb_img = ImageOps.fit(rgb, (360, 270), method=Image.Resampling.LANCZOS)

            if not dry_run:
                tmp_detail = path.with_suffix(".tmp.webp")
                detail_img.save(tmp_detail, format="WEBP", quality=82, method=6)
                # Keep whichever is smaller between already-optimized file and freshly saved 720x540 WebP
                if tmp_detail.stat().st_size < orig_sz or rgb.size != (720, 540):
                    tmp_detail.replace(path)
                else:
                    tmp_detail.unlink(missing_ok=True)

                thumb_path = thumbs_dir / path.name
                thumb_img.save(thumb_path, format="WEBP", quality=78, method=6)
                after_detail_bytes += path.stat().st_size
                after_thumb_bytes += thumb_path.stat().st_size
            processed += 1

    return {
        "files_processed": processed,
        "before_total_bytes": before_bytes,
        "after_detail_total_bytes": after_detail_bytes,
        "after_thumb_total_bytes": after_thumb_bytes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Optimize DineFlow food WebP photography")
    parser.add_argument(
        "--dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "frontend" / "public" / "food-images",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    summary = optimize_food_images(args.dir, dry_run=args.dry_run)
    print(summary)


if __name__ == "__main__":
    main()
