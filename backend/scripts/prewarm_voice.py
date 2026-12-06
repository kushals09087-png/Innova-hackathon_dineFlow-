"""CLI helper to pre-warm DineFlow audio narration files into backend voice_cache.

Usage:
    cd backend
    .venv/bin/python -m scripts.prewarm_voice           # signature + priority items
    .venv/bin/python -m scripts.prewarm_voice --all     # full 88-dish catalogue
"""
from __future__ import annotations

import argparse
import asyncio
import json

from app.database import Base, engine
from app.db_upgrade import ensure_additive_columns
from app.voice.prewarm import prewarm_priority_catalog_audio


def main() -> None:
    parser = argparse.ArgumentParser(description="Pre-generate cached DineFlow multilingual voice files")
    parser.add_argument("--all", action="store_true", help="Pre-warm all active dishes instead of priority dishes only")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    ensure_additive_columns(engine)
    result = asyncio.run(prewarm_priority_catalog_audio(all_items=args.all))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
