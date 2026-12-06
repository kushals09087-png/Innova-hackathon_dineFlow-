"""Asynchronous Voice Pre-Generation & Background Cache Warmer.

Pre-warms preview samples and core/signature restaurant menu items across major active
spoken languages so first-tap audio playback hits local disk/HTTP cache in ~10 ms
instead of waiting seconds on remote TTS WebSockets.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging

from sqlalchemy.orm import selectinload

from ..database import SessionLocal
from ..models import MenuCategory, MenuItem
from .narration import DishNarrationService
from .providers import SpeechProviderUnavailableError, TextToSpeechService
from .registry import LanguageCapabilityRegistry
from .translator import get_voice_preview_text

logger = logging.getLogger("dineflow.voice.prewarm")

DEFAULT_PREWARM_LANGS = ("en-IN", "hi", "kn", "ta", "te")
DEFAULT_PREWARM_PROFILES = ("INDIAN_FEMALE", "INDIAN_MALE")
PRIORITY_PREWARM_SLUGS = (
    "tea",
    "coffee",
    "lemon-tea",
    "boost-horlicks",
    "masala-dosa",
    "idli-sambar-2-pcs",
    "davanagere-benne-dose",
    "paneer-tikka",
    "paneer-butter-masala",
    "hyderabadi-chicken-dum-biryani",
    "chicken-65",
    "butter-chicken",
    "gulab-jamun-2-pcs",
    "sizzling-brownie-with-ice-cream",
    "fresh-lime-soda-sweet-salt",
    "sweet-mango-lassi",
    "vada",
    "set-dosa",
)


async def prewarm_voice_previews(
    *,
    registry: LanguageCapabilityRegistry | None = None,
    tts_service: TextToSpeechService | None = None,
    langs: tuple[str, ...] = DEFAULT_PREWARM_LANGS,
    concurrency: int = 3,
) -> dict:
    reg = registry or LanguageCapabilityRegistry()
    tts = tts_service or TextToSpeechService(registry=reg)
    sem = asyncio.Semaphore(max(1, concurrency))
    stats = {"warmed": 0, "skipped_cached": 0, "failed": 0}

    async def _warm_one(lang: str, profile: str) -> None:
        spec = reg.get_spec(lang)
        resolved, _, _ = reg.resolve_voice_profile(spec.code, profile)
        txt = get_voice_preview_text(spec.code)
        h = hashlib.sha256(f"preview:{spec.code}:{txt}".encode("utf-8")).hexdigest()
        async with sem:
            try:
                res = await tts.synthesize_text(
                    restaurant_id=0,
                    menu_item_id=0,
                    text=txt,
                    language_code=spec.code,
                    content_hash=h,
                    voice_profile=resolved,
                    speed=1.0,
                )
                if res.from_cache:
                    stats["skipped_cached"] += 1
                else:
                    stats["warmed"] += 1
            except SpeechProviderUnavailableError:
                stats["failed"] += 1

    tasks = []
    for lg in langs:
        for prof in DEFAULT_PREWARM_PROFILES:
            tasks.append(_warm_one(lg, prof))
        if lg.lower().startswith("en"):
            tasks.append(_warm_one("en", "US_FEMALE"))
            tasks.append(_warm_one("en", "US_MALE"))

    await asyncio.gather(*tasks)
    return stats


async def prewarm_dish_narrations(
    restaurant_id: int,
    menu_item_id: int,
    *,
    langs: tuple[str, ...] = DEFAULT_PREWARM_LANGS,
    profiles: tuple[str, ...] = ("INDIAN_FEMALE",),
    tts_service: TextToSpeechService | None = None,
    narration_service: DishNarrationService | None = None,
    concurrency: int = 3,
) -> dict:
    nar = narration_service or DishNarrationService()
    tts = tts_service or TextToSpeechService(registry=nar.registry)
    nar.invalidate_dish(menu_item_id)

    def _fetch_item() -> MenuItem | None:
        with SessionLocal() as db:
            return (
                db.query(MenuItem)
                .options(selectinload(MenuItem.variants))
                .filter(
                    MenuItem.id == menu_item_id,
                    MenuItem.restaurant_id == restaurant_id,
                    MenuItem.is_archived.is_(False),
                )
                .first()
            )

    item = await asyncio.to_thread(_fetch_item)
    if item is None:
        return {"warmed": 0, "skipped_cached": 0, "failed": 0}

    sem = asyncio.Semaphore(max(1, concurrency))
    stats = {"warmed": 0, "skipped_cached": 0, "failed": 0}

    async def _synth(lg: str, prof: str, var_id: int | None = None) -> None:
        script = nar.build_narration(
            item,
            requested_lang=lg,
            requested_voice_profile=prof,
            variant_id=var_id,
        )
        async with sem:
            try:
                res = await tts.synthesize_text(
                    restaurant_id=item.restaurant_id,
                    menu_item_id=item.id,
                    text=script.transcript,
                    language_code=script.language_code,
                    content_hash=script.content_hash,
                    voice_profile=script.voice_profile,
                    speed=1.0,
                )
                if res.from_cache:
                    stats["skipped_cached"] += 1
                else:
                    stats["warmed"] += 1
            except SpeechProviderUnavailableError:
                stats["failed"] += 1

    variant_targets = [None, *[v.id for v in (item.variants or [])]]
    await asyncio.gather(
        *[_synth(lg, prof, vid) for vid in variant_targets for lg in langs for prof in profiles]
    )
    return stats


async def prewarm_priority_catalog_audio(
    *,
    all_items: bool = False,
    langs: tuple[str, ...] = DEFAULT_PREWARM_LANGS,
    profiles: tuple[str, ...] = ("INDIAN_FEMALE",),
    concurrency: int = 4,
) -> dict:
    """Warm previews + signature/popular restaurant dishes into persistent voice_cache."""
    nar = DishNarrationService()
    tts = TextToSpeechService(registry=nar.registry)
    preview_stats = await prewarm_voice_previews(registry=nar.registry, tts_service=tts, langs=langs, concurrency=concurrency)

    def _load_items() -> list[MenuItem]:
        with SessionLocal() as db:
            q = (
                db.query(MenuItem)
                .options(selectinload(MenuItem.variants))
                .join(MenuCategory, MenuCategory.id == MenuItem.category_id)
                .filter(
                    MenuItem.is_archived.is_(False),
                    MenuItem.dietary_verified.is_(True),
                    MenuItem.availability_status.in_(["AVAILABLE", "OUT_OF_STOCK"]),
                    MenuCategory.is_active.is_(True),
                )
            )
            if not all_items:
                q = q.filter(
                    (MenuItem.is_chef_signature.is_(True))
                    | (MenuItem.slug.in_(PRIORITY_PREWARM_SLUGS))
                )
            return q.order_by(MenuItem.id.asc()).all()

    items = await asyncio.to_thread(_load_items)
    sem = asyncio.Semaphore(max(1, concurrency))
    dish_stats = {"dishes": len(items), "warmed": 0, "skipped_cached": 0, "failed": 0}

    async def _synth_item(item: MenuItem, lg: str, prof: str, var_id: int | None = None) -> None:
        script = nar.build_narration(
            item,
            requested_lang=lg,
            requested_voice_profile=prof,
            variant_id=var_id,
        )
        async with sem:
            try:
                res = await tts.synthesize_text(
                    restaurant_id=item.restaurant_id,
                    menu_item_id=item.id,
                    text=script.transcript,
                    language_code=script.language_code,
                    content_hash=script.content_hash,
                    voice_profile=script.voice_profile,
                    speed=1.0,
                )
                if res.from_cache:
                    dish_stats["skipped_cached"] += 1
                else:
                    dish_stats["warmed"] += 1
            except SpeechProviderUnavailableError:
                dish_stats["failed"] += 1

    tasks = []
    for item in items:
        var_targets = [None, *[v.id for v in (item.variants or [])]]
        for vid in var_targets:
            for lg in langs:
                for prof in profiles:
                    tasks.append(_synth_item(item, lg, prof, vid))
    await asyncio.gather(*tasks)
    logger.info("Voice prewarm complete: previews=%s dishes=%s", preview_stats, dish_stats)
    return {"previews": preview_stats, "dishes": dish_stats}


def schedule_dish_revalidation(restaurant_id: int, menu_item_id: int) -> None:
    """Schedule non-blocking regeneration of updated dish audio after Manager/Cashier edit."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(prewarm_dish_narrations(restaurant_id, menu_item_id))
    except RuntimeError:
        # Sync call outside an active event loop; next request regenerates seamlessly via content_hash.
        return
