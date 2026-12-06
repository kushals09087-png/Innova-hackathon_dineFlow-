"""VoicePreferenceService: Validates and persists strictly independent System Language,
Voice Language, and 4-Profile Voice settings across Customers and Guest Sessions.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import Customer, GuestPreference
from ..schemas import CustomerVoicePreferencesUpdateIn
from .registry import LanguageCapabilityRegistry, STANDARD_VOICE_IDS, normalise_voice_profile_id

_LEGACY_VOICE_ALIASES = {"ANUSHKA", "ABHILASH", "KARTHIK", "VIDYA", "MANISHA", "ARYA", "HITHESH"}


def _validate_explicit_voice(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = raw.strip().upper().replace("-", "_").replace(" ", "_")
    if not cleaned:
        return "INDIAN_FEMALE"
    if cleaned in STANDARD_VOICE_IDS:
        return cleaned
    if cleaned in _LEGACY_VOICE_ALIASES or any(tag in cleaned for tag in ("FEMALE", "MALE", "NEERJA", "PRABHAT", "JENNY", "GUY", "SWARA", "MADHUR", "SAPNA", "GAGAN", "PALLAVI", "VALLUVAR", "SHRUTI", "MOHAN")):
        return normalise_voice_profile_id(cleaned)
    raise HTTPException(
        status_code=422,
        detail="Voice profile must be one of INDIAN_MALE, INDIAN_FEMALE, US_MALE, US_FEMALE.",
    )


class VoicePreferenceService:
    def __init__(self, registry: LanguageCapabilityRegistry | None = None) -> None:
        self.registry = registry or LanguageCapabilityRegistry()

    def serialize(
        self,
        record: Customer | GuestPreference,
        *,
        auto_switched: bool = False,
        switch_notice: str | None = None,
    ) -> dict:
        sys_lang = record.preferred_ui_language or "en-IN"
        voice_lang = record.preferred_narration_language or "en-IN"
        raw_voice = record.preferred_narration_voice or "INDIAN_FEMALE"
        resolved_voice, was_switched, msg = self.registry.resolve_voice_profile(voice_lang, raw_voice)
        updated_val = getattr(record, "preferences_updated_at", None) or getattr(record, "updated_at", None)
        return {
            "system_language": sys_lang,
            "voice_language": voice_lang,
            "voice_profile": resolved_voice,
            "ui_language": sys_lang,
            "voice_search_language": record.preferred_voice_search_language or "auto",
            "narration_language": voice_lang,
            "narration_voice": resolved_voice,
            "voice_auto_switched": auto_switched or was_switched,
            "switch_notice": switch_notice or msg,
            "updated_at": updated_val,
        }

    def _apply_updates(
        self,
        record: Customer | GuestPreference,
        payload: CustomerVoicePreferencesUpdateIn,
    ) -> tuple[bool, str | None]:
        # Strictly independent: system_language updates ONLY UI/text preference, NEVER voice_language or voice_profile.
        incoming_system = payload.system_language if payload.system_language is not None else payload.ui_language
        incoming_voice_lang = payload.voice_language if payload.voice_language is not None else payload.narration_language
        incoming_voice_prof = payload.voice_profile if payload.voice_profile is not None else payload.narration_voice

        if incoming_system is not None:
            if not self.registry.is_valid_language_code(incoming_system, allow_auto=False):
                raise HTTPException(status_code=422, detail="Unsupported system language code")
            record.preferred_ui_language = self.registry.get_spec(incoming_system).code

        if payload.voice_search_language is not None:
            raw_search = payload.voice_search_language.strip()
            if raw_search.lower() == "auto":
                record.preferred_voice_search_language = "auto"
            else:
                if not self.registry.is_valid_language_code(raw_search, allow_auto=False):
                    raise HTTPException(status_code=422, detail="Unsupported voice search language code")
                record.preferred_voice_search_language = self.registry.get_spec(raw_search).code

        if incoming_voice_lang is not None:
            if not self.registry.is_valid_language_code(incoming_voice_lang, allow_auto=False):
                raise HTTPException(status_code=422, detail="Unsupported voice language code")
            record.preferred_narration_language = self.registry.get_spec(incoming_voice_lang).code

        validated_prof = _validate_explicit_voice(incoming_voice_prof)
        requested_voice = (
            validated_prof
            if validated_prof is not None
            else normalise_voice_profile_id(record.preferred_narration_voice)
        )
        # Compatibility is evaluated STRICTLY against Voice Language (never System Language).
        target_voice_lang = record.preferred_narration_language or "en-IN"
        resolved_voice, auto_switched, switch_notice = self.registry.resolve_voice_profile(
            target_voice_lang, requested_voice
        )
        record.preferred_narration_voice = resolved_voice
        return auto_switched, switch_notice

    def update(
        self,
        db: Session,
        customer: Customer,
        payload: CustomerVoicePreferencesUpdateIn,
    ) -> dict:
        auto_switched, switch_notice = self._apply_updates(customer, payload)
        customer.preferences_updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(customer)
        return self.serialize(
            customer, auto_switched=auto_switched, switch_notice=switch_notice
        )

    def get_or_create_guest(self, db: Session, guest_token: str, restaurant_slug: str = "") -> GuestPreference:
        pref = db.query(GuestPreference).filter_by(guest_token=guest_token).first()
        if pref is None:
            pref = GuestPreference(
                guest_token=guest_token,
                restaurant_slug=(restaurant_slug or "")[:100],
            )
            db.add(pref)
            db.commit()
            db.refresh(pref)
        return pref

    def update_guest(
        self,
        db: Session,
        guest_token: str,
        payload: CustomerVoicePreferencesUpdateIn,
        restaurant_slug: str = "",
    ) -> dict:
        pref = self.get_or_create_guest(db, guest_token, restaurant_slug)
        if restaurant_slug:
            pref.restaurant_slug = restaurant_slug[:100]
        auto_switched, switch_notice = self._apply_updates(pref, payload)
        pref.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(pref)
        return self.serialize(
            pref, auto_switched=auto_switched, switch_notice=switch_notice
        )
