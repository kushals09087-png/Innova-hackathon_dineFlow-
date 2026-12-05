"""CLI importer for DineFlow's official 88-dish catalogue with dry-run & report output.

Usage:
  cd backend
  .venv/bin/python -m scripts.import_menu --dry-run
  .venv/bin/python -m scripts.import_menu
  .venv/bin/python -m scripts.import_menu --overwrite
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import Base, SessionLocal, engine
from app.db_upgrade import ensure_additive_columns
from app.seed import seed_demo


def main() -> int:
    parser = argparse.ArgumentParser(description="Import/verify DineFlow official menu catalog (idempotent by slug).")
    parser.add_argument("--dry-run", action="store_true", help="Report planned changes without modifying the database.")
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Explicitly reset existing slug-matched catalogue items to official source specs.",
    )
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    ensure_additive_columns(engine)
    db = SessionLocal()
    try:
        report = seed_demo(db, dry_run=args.dry_run, overwrite_existing=args.overwrite)
        print(json.dumps(report.as_dict(), indent=2))
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
