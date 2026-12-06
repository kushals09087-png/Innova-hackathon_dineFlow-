from __future__ import annotations

import hashlib
import json
from urllib.parse import quote
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import MenuCategory, MenuItem, Restaurant
from ..rate_limit import client_ip, rate_limiter
from ..response_cache import compute_etag, etag_matches
from ..voice.multilingual_search import MultilingualSearchService
from ..voice.narration import DishNarrationService
from ..voice.providers import (
    SpeechProviderUnavailableError,
    SpeechRecognitionService,
    TextToSpeechService,
)
from ..voice.registry import LanguageCapabilityRegistry
from ..voice.translator import get_voice_preview_text
from .public import serialise_public_menu_item

router = APIRouter(prefix="/public", tags=["voice and multilingual discovery"])

_registry = LanguageCapabilityRegistry()
_search_service = MultilingualSearchService()
_narration_service = DishNarrationService(_registry)
_stt_service = SpeechRecognitionService(registry=_registry)
_tts_service = TextToSpeechService(registry=_registry)


_CAPABILITIES_CACHE: tuple[str, dict] | None = None


@router.get("/voice/capabilities")
def get_voice_capabilities(if_none_match: str | None = Header(default=None)):
    global _CAPABILITIES_CACHE
    if _CAPABILITIES_CACHE is None:
        encoded = jsonable_encoder(_registry.export_capabilities_matrix())
        etag = compute_etag(json.dumps(encoded, sort_keys=True, separators=(",", ":")))
        _CAPABILITIES_CACHE = (etag, encoded)
    etag, encoded = _CAPABILITIES_CACHE
    headers = {"ETag": etag, "Cache-Control": "public, max-age=300"}
    if etag_matches(if_none_match, etag):
        return Response(status_code=304, headers=headers)
    return JSONResponse(content=encoded, headers=headers)


@router.get("/voice/preview")
async def preview_voice_sample(
    request: Request,
    lang: str = Query(default="en-IN", max_length=16),
    voice_profile: str = Query(default="INDIAN_FEMALE", max_length=40),
    speed: float = Query(default=1.0, ge=0.75, le=1.35),
):
    rate_limiter.check(f"voice-preview:{client_ip(request)}", limit=40, window_seconds=60)
    spec = _registry.get_spec(lang)
    resolved_profile, was_switched, switch_notice = _registry.resolve_voice_profile(
        spec.code, voice_profile
    )
    sample_text = get_voice_preview_text(spec.code)
    cap = _registry.get_capability_entry(spec.code)
    sample_hash = hashlib.sha256(f"preview:{spec.code}:{sample_text}".encode("utf-8")).hexdigest()

    audio_url: str | None = None
    tts_mode = "transcript_only"
    tts_provider = cap["tts"]["provider"]
    quality_notice: str | None = None

    try:
        synth = await _tts_service.synthesize_text(
            restaurant_id=0,
            menu_item_id=0,
            text=sample_text,
            language_code=spec.code,
            content_hash=sample_hash,
            voice_profile=resolved_profile,
            speed=speed,
        )
        audio_url = (
            f"/api/public/voice/tts-audio/{synth.cache_key}"
            f"?kind=preview&lang={quote(spec.code)}&vp={quote(resolved_profile)}&speed={speed:.2f}"
        )
        tts_mode = "cloud_audio"
        tts_provider = synth.provider
    except SpeechProviderUnavailableError as exc:
        tts_mode = "transcript_only"
        quality_notice = str(exc)

    return {
        "language_code": spec.code,
        "language_name": spec.name_en,
        "bcp47": spec.bcp47,
        "voice_profile": resolved_profile,
        "voice_auto_switched": was_switched,
        "voice_switch_notice": switch_notice,
        "transcript": sample_text,
        "tts_mode": tts_mode,
        "tts_provider": tts_provider,
        "audio_url": audio_url,
        "quality_notice": quality_notice,
    }


@router.get("/restaurants/{slug}/menu/search")
def search_restaurant_menu(
    request: Request,
    slug: str,
    q: str = Query(default="", max_length=200),
    lang: str = Query(default="auto", max_length=16),
    display_lang: str | None = Query(default=None, max_length=16),
    food_type: str | None = Query(default=None, pattern="^(VEG|NON_VEG)$"),
    available_only: bool = Query(default=False),
    respect_active_period: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"menu-search:{client_ip(request)}", limit=90, window_seconds=60)
    result = _search_service.search_menu(
        db=db,
        restaurant_slug=slug,
        query=q,
        lang=lang,
        food_type=food_type,
        respect_active_period=respect_active_period,
        available_only=available_only,
    )
    if result["restaurant"] is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    target_display_lang = display_lang or (lang if lang != "auto" else "en-IN")
    return {
        "query": result["query"],
        "lang": result["lang"],
        "normalized_tokens": result["normalized_tokens"],
        "total_matches": len(result["matches"]),
        "matches": [
            {
                "item": serialise_public_menu_item(match["item"], lang=target_display_lang).model_dump(),
                "category_name": match["category_name"],
                "relevance_score": match["relevance_score"],
                "match_reason": match["match_reason"],
            }
            for match in result["matches"]
        ],
    }


@router.get("/restaurants/{slug}/menu/items/{menu_item_id}/narration")
async def get_dish_narration(
    request: Request,
    slug: str,
    menu_item_id: int,
    lang: str = Query(default="en-IN", max_length=16),
    voice_profile: str | None = Query(default=None, max_length=40),
    voice_id: str = Query(default="", max_length=80),
    speed: float = Query(default=1.0, ge=0.75, le=1.35),
    variant_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"voice-narration:{client_ip(request)}", limit=90, window_seconds=60)
    restaurant = db.query(Restaurant).filter(
        Restaurant.slug == slug, Restaurant.is_active.is_(True)
    ).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    item = (
        db.query(MenuItem)
        .options(selectinload(MenuItem.variants))
        .join(MenuCategory, MenuCategory.id == MenuItem.category_id)
        .filter(
            MenuItem.id == menu_item_id,
            MenuItem.restaurant_id == restaurant.id,
            MenuItem.is_archived.is_(False),
            MenuItem.availability_status.in_(["AVAILABLE", "OUT_OF_STOCK"]),
            MenuItem.food_type.in_(["VEG", "NON_VEG"]),
            MenuItem.dietary_verified.is_(True),
            MenuCategory.is_active.is_(True),
        )
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")

    requested_profile = voice_profile or voice_id or "INDIAN_FEMALE"
    script = _narration_service.build_narration(
        item,
        requested_lang=lang,
        requested_voice_profile=requested_profile,
        variant_id=variant_id,
    )
    cap = _registry.get_capability_entry(script.language_code)

    audio_url: str | None = None
    tts_mode = "transcript_only"
    tts_provider = cap["tts"]["provider"]
    quality_notice: str | None = None

    try:
        synth = await _tts_service.synthesize_text(
            restaurant_id=restaurant.id,
            menu_item_id=item.id,
            text=script.transcript,
            language_code=script.language_code,
            content_hash=script.content_hash,
            voice_profile=script.voice_profile,
            speed=speed,
        )
        variant_part = f"&variant_id={script.variant_id}" if script.variant_id else ""
        audio_url = (
            f"/api/public/voice/tts-audio/{synth.cache_key}"
            f"?kind=item&slug={quote(slug)}&item_id={item.id}"
            f"&lang={quote(script.language_code)}&vp={quote(script.voice_profile)}"
            f"&speed={speed:.2f}{variant_part}"
        )
        tts_mode = "cloud_audio"
        tts_provider = synth.provider
    except SpeechProviderUnavailableError as exc:
        if cap["tts"]["browser_fallback_possible"] and script.language_code in {"en", "en-IN", "en-US"}:
            tts_mode = "browser_matching_voice"
            quality_notice = "Using browser matching English voice fallback."
        else:
            tts_mode = "transcript_only"
            quality_notice = str(exc)

    if script.fallback_reason:
        quality_notice = script.fallback_reason

    return {
        "restaurant_id": restaurant.id,
        "menu_item_id": item.id,
        "variant_id": script.variant_id,
        "variant_label": script.variant_label,
        "description_version": int(getattr(item, "description_version", 1) or 1),
        "dish_name": item.name,
        "language_code": script.language_code,
        "language_name": script.language_name,
        "bcp47": script.bcp47,
        "voice_profile": script.voice_profile,
        "voice_auto_switched": script.voice_auto_switched,
        "voice_switch_notice": script.voice_switch_notice,
        "transcript": script.transcript,
        "content_hash": script.content_hash,
        "tts_mode": tts_mode,
        "tts_provider": tts_provider,
        "audio_url": audio_url,
        "voices": cap["tts"]["voices"],
        "pronunciation_verification_status": cap["pronunciation_verification_status"],
        "uses_fallback_framing": script.uses_fallback_framing,
        "quality_notice": quality_notice,
    }


@router.get("/voice/tts-audio/{cache_key}")
async def get_cached_narration_audio(
    cache_key: str,
    kind: str | None = Query(default=None, max_length=16),
    slug: str | None = Query(default=None, max_length=120),
    item_id: int | None = Query(default=None, gt=0),
    lang: str = Query(default="en-IN", max_length=16),
    vp: str = Query(default="INDIAN_FEMALE", max_length=40),
    speed: float = Query(default=1.0, ge=0.75, le=1.35),
    variant_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    cached = _tts_service.get_cached_audio_file(cache_key)
    if cached is not None:
        target, media_type = cached
        return FileResponse(
            path=target,
            media_type=media_type,
            headers={"Cache-Control": "public, max-age=31536000, immutable"},
        )

    # Serverless multi-instance fallback: re-synthesize if another Fluid instance populated the key.
    try:
        if kind == "preview":
            spec = _registry.get_spec(lang)
            resolved_profile, _, _ = _registry.resolve_voice_profile(spec.code, vp)
            sample_text = get_voice_preview_text(spec.code)
            sample_hash = hashlib.sha256(f"preview:{spec.code}:{sample_text}".encode("utf-8")).hexdigest()
            synth = await _tts_service.synthesize_text(
                restaurant_id=0,
                menu_item_id=0,
                text=sample_text,
                language_code=spec.code,
                content_hash=sample_hash,
                voice_profile=resolved_profile,
                speed=speed,
            )
            if synth.cache_key == cache_key:
                return FileResponse(
                    path=synth.audio_path,
                    media_type=synth.media_type,
                    headers={"Cache-Control": "public, max-age=31536000, immutable"},
                )
        elif kind == "item" and slug and item_id:
            restaurant = db.query(Restaurant).filter(
                Restaurant.slug == slug, Restaurant.is_active.is_(True)
            ).first()
            item = (
                db.query(MenuItem)
                .options(selectinload(MenuItem.variants))
                .filter_by(id=item_id, restaurant_id=restaurant.id, is_archived=False)
                .first()
                if restaurant
                else None
            )
            if restaurant and item:
                script = _narration_service.build_narration(
                    item,
                    requested_lang=lang,
                    requested_voice_profile=vp,
                    variant_id=variant_id,
                )
                synth = await _tts_service.synthesize_text(
                    restaurant_id=restaurant.id,
                    menu_item_id=item.id,
                    text=script.transcript,
                    language_code=script.language_code,
                    content_hash=script.content_hash,
                    voice_profile=script.voice_profile,
                    speed=speed,
                )
                if synth.cache_key == cache_key:
                    return FileResponse(
                        path=synth.audio_path,
                        media_type=synth.media_type,
                        headers={"Cache-Control": "public, max-age=31536000, immutable"},
                    )
    except SpeechProviderUnavailableError:
        pass

    raise HTTPException(status_code=404, detail="Cached narration audio not found")


@router.post("/voice/stt")
async def transcribe_voice_search(
    request: Request,
    audio: UploadFile = File(...),
    language: str = Form(default="auto"),
):
    rate_limiter.check(f"voice-stt:{client_ip(request)}", limit=30, window_seconds=60)
    raw = await audio.read(4 * 1024 * 1024 + 1)
    try:
        result = await _stt_service.transcribe_transient(
            audio_bytes=raw,
            mime_type=audio.content_type or "",
            language=language,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SpeechProviderUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {
        "transcript": result.transcript,
        "detected_language": result.detected_language,
        "provider": result.provider,
        "raw_audio_retained": False,
    }
