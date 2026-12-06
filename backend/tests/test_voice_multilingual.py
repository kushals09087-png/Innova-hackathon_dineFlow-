from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from sqlalchemy import create_engine, text

from app.config import Settings
from app.database import SessionLocal
from app.db_upgrade import ensure_additive_columns
from app.models import MenuCategory, MenuItem
from app.rate_limit import rate_limiter
from app.routers import voice as voice_router
from app.voice.narration import DishNarrationService
from app.voice.providers import SpeechRecognitionService, TextToSpeechService
from app.voice.registry import LanguageCapabilityRegistry, STANDARD_VOICE_IDS

CONSTITUTIONAL_22_CODES = {
    "as", "bn", "brx", "doi", "gu", "hi", "kn", "ks", "kok", "mai", "ml",
    "mni", "mr", "ne", "or", "pa", "sa", "sat", "sd", "ta", "te", "ur",
}


def _login_customer(client, identifier: str | None = None) -> dict[str, str]:
    ident = identifier or f"voice-cust-{uuid4().hex[:8]}@example.com"
    req = client.post("/api/auth/customer/request-otp", json={"name": "Voice Diner", "identifier": ident})
    assert req.status_code == 200
    otp = req.json()["debug_otp"]
    ver = client.post("/api/auth/customer/verify-otp", json={"identifier": ident, "code": otp})
    assert ver.status_code == 200
    return {"Authorization": f"Bearer {ver.json()['access_token']}"}


def test_capability_registry_covers_all_22_indian_languages_plus_english_honestly(client):
    res = client.get("/api/public/voice/capabilities")
    assert res.status_code == 200, res.text
    data = res.json()

    assert data["constitutional_indian_languages_count"] == 22
    codes = {lang["code"] for lang in data["languages"]}
    assert CONSTITUTIONAL_22_CODES.issubset(codes)
    assert {"en-IN", "en"}.issubset(codes)

    # Exactly 4 standardized voice profiles are exported
    profile_ids = [p["id"] for p in data["standard_voice_profiles"]]
    assert profile_ids == list(STANDARD_VOICE_IDS)

    edge_supported = {"en-IN", "en", "hi", "kn", "ta", "te", "ml", "mr", "bn", "gu", "ur", "ne"}
    by_code = {entry["code"]: entry for entry in data["languages"]}

    # Languages supported by configured Edge Neural TTS report active native synthesis honestly
    for code in edge_supported:
        entry = by_code[code]
        assert entry["tts"]["cloud_provider_active"] is True
        assert entry["tts"]["provider"] == "edge_neural"
        assert entry["supported_scripts"]
        if code in {"en-IN", "en"}:
            assert all(v["available"] is True for v in entry["tts"]["voices"])
        else:
            indian_voices = [v for v in entry["tts"]["voices"] if v["accent_group"] == "INDIAN"]
            us_voices = [v for v in entry["tts"]["voices"] if v["accent_group"] == "US"]
            assert all(v["available"] is True for v in indian_voices)
            assert all(v["available"] is False for v in us_voices)

    # Without an external Sarvam key configured, unconfigured languages (pa, or, sat, kok, as, etc.) remain honest
    for code in ("sat", "pa", "or", "kok", "as", "sa"):
        entry = by_code[code]
        assert entry["tts"]["cloud_provider_active"] is False
        assert entry["stt"]["cloud_provider_active"] is False
        assert entry["support_tier"] != "FULL_NEURAL_AND_UI"
        assert isinstance(entry["known_limitations"], list)

    # When Sarvam API key is configured in backend settings, cloud TTS/STT capabilities light up truthfully
    configured_settings = Settings(
        speech_stt_provider="sarvam",
        speech_tts_provider="sarvam",
        sarvam_api_key="test-sarvam-key-secret",
    )
    registry = LanguageCapabilityRegistry(configured_settings)
    hi_cap = registry.get_capability_entry("hi")
    pa_cap = registry.get_capability_entry("pa")
    sat_cap = registry.get_capability_entry("sat")
    assert hi_cap["tts"]["cloud_provider_active"] is True
    assert hi_cap["stt"]["cloud_provider_active"] is True
    assert pa_cap["tts"]["cloud_provider_active"] is True
    assert sat_cap["tts"]["cloud_provider_active"] is False  # Honest absence of TTS for Santali


def test_customer_voice_preferences_persistence_and_rbac(client, staff_tokens, tmp_path):
    assert client.get("/api/customer/voice-preferences").status_code == 401
    assert client.get(
        "/api/customer/voice-preferences",
        headers={"Authorization": f"Bearer {staff_tokens['MANAGER']}"},
    ).status_code == 403

    cust_headers = _login_customer(client)
    initial = client.get("/api/customer/voice-preferences", headers=cust_headers)
    assert initial.status_code == 200
    assert initial.json()["ui_language"] == "en-IN"
    assert initial.json()["voice_search_language"] == "auto"
    assert initial.json()["narration_voice"] == "INDIAN_FEMALE"

    bad = client.put(
        "/api/customer/voice-preferences",
        headers=cust_headers,
        json={"ui_language": "xx-BAD"},
    )
    assert bad.status_code == 422

    # English accepts US_MALE without auto-switching
    us_english = client.put(
        "/api/customer/voice-preferences",
        headers=cust_headers,
        json={
            "ui_language": "en-IN",
            "voice_search_language": "en-IN",
            "narration_language": "en-IN",
            "narration_voice": "US_MALE",
        },
    )
    assert us_english.status_code == 200
    assert us_english.json()["narration_voice"] == "US_MALE"
    assert us_english.json()["voice_auto_switched"] is False

    # Selecting Kannada while US_MALE is active auto-switches safely to INDIAN_MALE
    updated = client.put(
        "/api/customer/voice-preferences",
        headers=cust_headers,
        json={
            "ui_language": "kn",
            "voice_search_language": "kn",
            "narration_language": "kn",
            "narration_voice": "US_MALE",
        },
    )
    assert updated.status_code == 200
    payload = updated.json()
    assert payload["ui_language"] == "kn"
    assert payload["voice_search_language"] == "kn"
    assert payload["narration_language"] == "kn"
    assert payload["narration_voice"] == "INDIAN_MALE"
    assert payload["voice_auto_switched"] is True
    assert "Indian Male" in (payload["switch_notice"] or "")

    # Selecting Hindi with US_FEMALE auto-switches safely to INDIAN_FEMALE
    hi_updated = client.put(
        "/api/customer/voice-preferences",
        headers=cust_headers,
        json={"narration_language": "hi", "narration_voice": "US_FEMALE"},
    )
    assert hi_updated.status_code == 200
    assert hi_updated.json()["narration_voice"] == "INDIAN_FEMALE"
    assert hi_updated.json()["voice_auto_switched"] is True

    reloaded = client.get("/api/customer/voice-preferences", headers=cust_headers).json()
    assert reloaded["ui_language"] == "kn"
    assert reloaded["narration_language"] == "hi"
    assert reloaded["narration_voice"] == "INDIAN_FEMALE"

    # Legacy SQLite customer table auto-upgrade preserves rows & adds preference columns
    db_file = tmp_path / "legacy_cust.db"
    eng = create_engine(f"sqlite:///{db_file}")
    with eng.begin() as conn:
        conn.execute(text(
            "CREATE TABLE customers (id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, email VARCHAR(255), phone VARCHAR(32), created_at DATETIME NOT NULL)"
        ))
        conn.execute(text(
            "INSERT INTO customers VALUES (1, 'Legacy Guest', 'legacy@example.com', NULL, '2026-01-01 09:00:00')"
        ))
    applied = ensure_additive_columns(eng)
    assert "customers.preferred_ui_language" in applied
    with eng.begin() as conn:
        row = conn.execute(text("SELECT name, preferred_ui_language FROM customers WHERE id = 1")).fetchone()
        assert row == ("Legacy Guest", "en-IN")
    eng.dispose()


def test_multilingual_database_menu_search_across_indian_scripts_and_variants(client, published_demo_menu):
    cases = [
        ("ಮಸಾಲೆ ದೋಸೆ", "kn", "Masala Dosa"),
        ("ನನಗೆ ಬಟರ್ ಚಿಕನ್ ಬೇಕು", "kn", "Butter Chicken"),
        ("मुझे पनीर बटर मसाला चाहिए", "hi", "Paneer Butter Masala"),
        ("சிக்கன் பிரியாணி", "ta", "Hyderabadi Chicken Dum Biryani"),
        ("ఇడ్లీ", "te", "Idli Sambar (2 Pcs)"),
        ("রসমালাই", "bn", "Rasmalai (2 Pcs)"),
        ("वड़ा पाव", "mr", "Vada Pav"),
        ("ગુલાબ જાંબુ", "gu", "Gulab Jamun (2 Pcs)"),
        ("ਆਲੂ ਪਰਾਂਠਾ", "pa", "Aloo Paratha"),
        ("چکن بریانی", "ur", "Hyderabadi Chicken Dum Biryani"),
        ("benne dose", "auto", "Davanagere Benne Dose"),
        ("i want biriyani please", "auto", "Hyderabadi Chicken Dum Biryani"),
        ("chhaas", "auto", "Masala Chaas (Buttermilk)"),
    ]
    for q, lang, expected_name in cases:
        res = client.get("/api/public/restaurants/demo-cafe/menu/search", params={"q": q, "lang": lang})
        assert res.status_code == 200, f"Failed query {q}: {res.text}"
        names = [m["item"]["name"] for m in res.json()["matches"]]
        assert expected_name in names, f"Expected {expected_name} in {names} for query {q}"

    # Non-existent dish must return zero results — never hallucinate dishes
    empty = client.get("/api/public/restaurants/demo-cafe/menu/search", params={"q": "quinoa lasagna taco"})
    assert empty.status_code == 200
    assert empty.json()["total_matches"] == 0
    assert empty.json()["matches"] == []


def test_grounded_dish_narration_accuracy_fallbacks_and_cache_invalidation(client, staff_tokens, published_demo_menu, tmp_path):
    masala_dosa = published_demo_menu["Masala Dosa"]
    orig_cache_root = voice_router._tts_service.cache_root
    voice_router._tts_service.cache_root = tmp_path / "router_voice_cache"

    try:
        with patch(
            "app.voice.providers.EdgeNeuralTTSAdapter.synthesize",
            new=AsyncMock(return_value=(b"ID3_FAKE_MP3_STREAM_DATA", "audio/mpeg", "mp3")),
        ):
            # English narration preserves authentic name and real fields and uses Edge Neural cloud_audio
            en_res = client.get(
                f"/api/public/restaurants/demo-cafe/menu/items/{masala_dosa['id']}/narration",
                params={"lang": "en-IN", "voice_profile": "US_MALE"},
            )
            assert en_res.status_code == 200
            en_data = en_res.json()
            assert "Masala Dosa" in en_data["transcript"]
            assert en_data["tts_mode"] == "cloud_audio"
            assert en_data["tts_provider"] == "edge_neural"
            assert en_data["voice_profile"] == "US_MALE"
            assert en_data["voice_auto_switched"] is False
            assert en_data["uses_fallback_framing"] is False
            assert en_data["audio_url"].startswith("/api/public/voice/tts-audio/")

            # Hindi narration translates full dish explanation & auto-switches US_MALE -> INDIAN_MALE
            hi_res = client.get(
                f"/api/public/restaurants/demo-cafe/menu/items/{masala_dosa['id']}/narration",
                params={"lang": "hi", "voice_profile": "US_MALE"},
            )
            assert hi_res.status_code == 200
            hi_data = hi_res.json()
            assert "Masala Dosa" in hi_data["transcript"]
            assert "शाकाहारी" in hi_data["transcript"]
            assert "Crispy golden crepe" not in hi_data["transcript"]
            assert hi_data["voice_profile"] == "INDIAN_MALE"
            assert hi_data["voice_auto_switched"] is True
            assert hi_data["tts_mode"] == "cloud_audio"
            assert hi_data["content_hash"] != en_data["content_hash"]

            # Lower-resource language (Santali) reports honest fallback cleanly without English audio
            sat_res = client.get(
                f"/api/public/restaurants/demo-cafe/menu/items/{masala_dosa['id']}/narration",
                params={"lang": "sat"},
            )
            assert sat_res.status_code == 200
            sat_data = sat_res.json()
            assert sat_data["tts_mode"] == "transcript_only"
            assert sat_data["audio_url"] is None
            assert sat_data["uses_fallback_framing"] is True
            assert sat_data["quality_notice"] is not None

            # Grounding check: omitted spice / ingredients / allergens are NEVER fabricated
            mgr_headers = {"Authorization": f"Bearer {staff_tokens['MANAGER']}"}
            mgr_items = client.get("/api/manager/menu", headers=mgr_headers).json()["items"]
            upma = next(it for it in mgr_items if it["name"] == "Upma")
            upma_nar = client.get(
                f"/api/public/restaurants/demo-cafe/menu/items/{upma['id']}/narration",
                params={"lang": "en-IN"},
            ).json()
            assert "Verified ingredients include" not in upma_nar["transcript"]
            assert "Allergen notice" not in upma_nar["transcript"]
            assert "Spice level" not in upma_nar["transcript"]

            # Content-hash invalidation: updating price via Manager immediately invalidates old content_hash
            hash_before = upma_nar["content_hash"]
            patch_res = client.patch(
                f"/api/manager/menu/items/{upma['id']}",
                headers=mgr_headers,
                json={"price_paise": (upma["price_paise"] or 6000) + 1000},
            )
            assert patch_res.status_code == 200
            upma_after = client.get(
                f"/api/public/restaurants/demo-cafe/menu/items/{upma['id']}/narration",
                params={"lang": "en-IN"},
            ).json()
            assert upma_after["content_hash"] != hash_before
    finally:
        voice_router._tts_service.cache_root = orig_cache_root

    # Strict multi-key TTS cache identity (restaurant, dish, hash, lang, voice_profile, provider, voice_id, speed)
    tts_settings = Settings(
        speech_tts_provider="sarvam",
        sarvam_api_key="test-key",
        voice_cache_dir=str(tmp_path / "voice_cache"),
    )
    tts = TextToSpeechService(runtime_settings=tts_settings)
    with patch(
        "app.voice.providers.SarvamTTSAdapter.synthesize",
        new=AsyncMock(return_value=(b"RIFF_FAKE_WAV", "audio/wav", "wav")),
    ):
        s1 = asyncio.run(tts.synthesize_text(
            restaurant_id=1,
            menu_item_id=masala_dosa["id"],
            text="Masala Dosa",
            language_code="kn",
            content_hash="hash-v1",
            voice_profile="INDIAN_FEMALE",
            speed=1.0,
        ))
        assert s1.from_cache is False
        assert s1.audio_path.is_file()
        assert s1.media_type == "audio/wav"

        s2 = asyncio.run(tts.synthesize_text(
            restaurant_id=1,
            menu_item_id=masala_dosa["id"],
            text="Masala Dosa",
            language_code="kn",
            content_hash="hash-v1",
            voice_profile="INDIAN_FEMALE",
            speed=1.0,
        ))
        assert s2.from_cache is True
        assert s2.cache_key == s1.cache_key

        # Changing voice profile or language MUST miss old cache cleanly (zero cross-language contamination)
        s_male = asyncio.run(tts.synthesize_text(
            restaurant_id=1,
            menu_item_id=masala_dosa["id"],
            text="Masala Dosa",
            language_code="kn",
            content_hash="hash-v1",
            voice_profile="INDIAN_MALE",
            speed=1.0,
        ))
        assert s_male.cache_key != s1.cache_key

        s_hi = asyncio.run(tts.synthesize_text(
            restaurant_id=1,
            menu_item_id=masala_dosa["id"],
            text="Masala Dosa",
            language_code="hi",
            content_hash="hash-v1",
            voice_profile="INDIAN_FEMALE",
            speed=1.0,
        ))
        assert s_hi.cache_key != s1.cache_key


def test_voice_stt_privacy_and_mime_validation(client, tmp_path):
    # Without backend cloud STT key configured, /api/public/voice/stt fails honestly with 503
    bad_mime = client.post(
        "/api/public/voice/stt",
        files={"audio": ("clip.png", b"not-audio", "image/png")},
        data={"language": "auto"},
    )
    assert bad_mime.status_code == 422

    no_provider = client.post(
        "/api/public/voice/stt",
        files={"audio": ("query.wav", b"RIFF0000WAVEfmt ", "audio/wav")},
        data={"language": "kn"},
    )
    assert no_provider.status_code == 503

    # Verify SpeechRecognitionService retains zero customer audio files on disk even when active
    stt_settings = Settings(
        speech_stt_provider="sarvam",
        sarvam_api_key="test-key",
        voice_cache_dir=str(tmp_path / "no_stt_files"),
    )
    stt = SpeechRecognitionService(runtime_settings=stt_settings)
    with patch("app.voice.providers.SarvamSTTAdapter.transcribe", new=AsyncMock(return_value=type("R", (), {
        "transcript": "Masala Dosa",
        "detected_language": "kn-IN",
        "provider": "sarvam",
        "raw_audio_retained": False,
    })())):
        res = asyncio.run(stt.transcribe_transient(b"RIFF0000", "audio/wav", "kn"))
        assert res.transcript == "Masala Dosa"
        assert res.raw_audio_retained is False
        assert not (tmp_path / "no_stt_files").exists()


def test_7_core_dishes_across_5_languages_and_live_voice_preview(client, staff_tokens, tmp_path):
    """End-to-end verification across 7 signature dishes x 5 languages + Voice Preview."""
    orig_cache_root = voice_router._tts_service.cache_root
    voice_router._tts_service.cache_root = tmp_path / "live_voice_cache"

    target_dishes = [
        "Masala Dosa",
        "Idli Sambar (2 Pcs)",
        "Paneer Butter Masala",
        "Hyderabadi Chicken Dum Biryani",
        "Chicken 65",
        "Gulab Jamun (2 Pcs)",
        "Fresh Lime Soda (Sweet / Salt)",
    ]
    script_ranges = {
        "hi": ("\u0900", "\u097f"),
        "kn": ("\u0c80", "\u0cff"),
        "ta": ("\u0b80", "\u0bff"),
        "te": ("\u0c00", "\u0c7f"),
    }

    try:
        # 1. Verify Voice Preview endpoint across all 5 languages + US_MALE auto-switch
        for lang, profile, expect_switched, expected_resolved in [
            ("en-IN", "US_FEMALE", False, "US_FEMALE"),
            ("hi", "INDIAN_MALE", False, "INDIAN_MALE"),
            ("kn", "US_MALE", True, "INDIAN_MALE"),
            ("ta", "INDIAN_FEMALE", False, "INDIAN_FEMALE"),
            ("te", "INDIAN_FEMALE", False, "INDIAN_FEMALE"),
        ]:
            prev = client.get(
                "/api/public/voice/preview",
                params={"lang": lang, "voice_profile": profile},
            )
            assert prev.status_code == 200, prev.text
            pdata = prev.json()
            assert pdata["voice_auto_switched"] is expect_switched
            assert pdata["voice_profile"] == expected_resolved
            assert pdata["tts_mode"] == "cloud_audio", pdata
            assert pdata["tts_provider"] == "edge_neural"
            assert pdata["audio_url"]
            audio_resp = client.get(pdata["audio_url"])
            assert audio_resp.status_code == 200
            assert audio_resp.headers["content-type"].startswith("audio/mpeg")
            assert len(audio_resp.content) > 3000

        # 2. Fetch all 7 official catalog dishes and verify ALL 35 (7 x 5) transcripts + representative live MP3 synthesis across every dish & every language
        mgr_headers = {"Authorization": f"Bearer {staff_tokens['MANAGER']}"}
        items = client.get("/api/manager/menu", headers=mgr_headers).json()["items"]
        items_by_name = {item["name"]: item for item in items}
        for dish_name in target_dishes:
            assert dish_name in items_by_name, f"Missing core dish {dish_name}"

        live_matrix_pairs = {
            ("Masala Dosa", "kn"),
            ("Idli Sambar (2 Pcs)", "ta"),
            ("Paneer Butter Masala", "hi"),
            ("Hyderabadi Chicken Dum Biryani", "te"),
            ("Chicken 65", "en-IN"),
            ("Gulab Jamun (2 Pcs)", "hi"),
            ("Fresh Lime Soda (Sweet / Salt)", "kn"),
        }

        seen_keys: set[str] = set()
        for dish_name in target_dishes:
            item_id = items_by_name[dish_name]["id"]
            for lang in ("en-IN", "hi", "kn", "ta", "te"):
                if (dish_name, lang) in live_matrix_pairs:
                    res = client.get(
                        f"/api/public/restaurants/demo-cafe/menu/items/{item_id}/narration",
                        params={"lang": lang, "voice_profile": "INDIAN_FEMALE"},
                    )
                else:
                    with patch(
                        "app.voice.providers.EdgeNeuralTTSAdapter.synthesize",
                        new=AsyncMock(return_value=(b"ID3_MATRIX_MP3_" + lang.encode("utf-8"), "audio/mpeg", "mp3")),
                    ):
                        res = client.get(
                            f"/api/public/restaurants/demo-cafe/menu/items/{item_id}/narration",
                            params={"lang": lang, "voice_profile": "INDIAN_FEMALE"},
                        )
                assert res.status_code == 200, f"{dish_name} ({lang}) failed: {res.text}"
                data = res.json()
                assert data["dish_name"] == dish_name
                assert data["tts_mode"] == "cloud_audio", f"{dish_name} ({lang}): {data}"
                assert data["tts_provider"] == "edge_neural"
                assert data["audio_url"] and data["audio_url"] not in seen_keys
                seen_keys.add(data["audio_url"])

                if lang in script_ranges:
                    lo, hi_c = script_ranges[lang]
                    assert any(lo <= ch <= hi_c for ch in data["transcript"]), (
                        f"Expected {lang} script in {dish_name}: {data['transcript']}"
                    )
                    for eng_leak in (
                        "Verified ingredients include",
                        "Allergen notice:",
                        "Spice level is",
                        "The price is",
                    ):
                        assert eng_leak not in data["transcript"]

                stream = client.get(data["audio_url"])
                assert stream.status_code == 200
                assert stream.headers["content-type"].startswith("audio/mpeg")
                if (dish_name, lang) in live_matrix_pairs:
                    assert len(stream.content) > 3000
    finally:
        voice_router._tts_service.cache_root = orig_cache_root


def test_system_and_voice_language_complete_separation_and_guest_isolation(
    client, staff_tokens, published_demo_menu
):
    # 1. Guest session independence across separate tab tokens (token_a vs token_b)
    token_a = f"guest-tab-a-{uuid4().hex[:12]}"
    token_b = f"guest-tab-b-{uuid4().hex[:12]}"

    # Set Guest A: System=en-IN, Voice=kn, Profile=INDIAN_MALE
    res_a = client.put(
        "/api/public/guest-preferences?restaurant_slug=demo-cafe",
        headers={"X-Guest-Token": token_a},
        json={
            "system_language": "en-IN",
            "voice_language": "kn",
            "voice_profile": "INDIAN_MALE",
        },
    )
    assert res_a.status_code == 200, res_a.text
    pa = res_a.json()
    assert pa["system_language"] == "en-IN"
    assert pa["voice_language"] == "kn"
    assert pa["voice_profile"] == "INDIAN_MALE"

    # Set Guest B: System=hi, Voice=ta, Profile=INDIAN_FEMALE (must NEVER affect Guest A)
    res_b = client.put(
        "/api/public/guest-preferences?restaurant_slug=demo-cafe",
        headers={"X-Guest-Token": token_b},
        json={
            "system_language": "hi",
            "voice_language": "ta",
            "voice_profile": "INDIAN_FEMALE",
        },
    )
    assert res_b.status_code == 200, res_b.text
    pb = res_b.json()
    assert pb["system_language"] == "hi"
    assert pb["voice_language"] == "ta"

    # Confirm Guest A stayed intact
    check_a = client.get("/api/public/guest-preferences", headers={"X-Guest-Token": token_a})
    assert check_a.status_code == 200
    assert check_a.json()["system_language"] == "en-IN"
    assert check_a.json()["voice_language"] == "kn"
    assert check_a.json()["voice_profile"] == "INDIAN_MALE"

    # Updating ONLY system_language on Guest A preserves voice_language='kn' and voice_profile='INDIAN_MALE'
    only_sys = client.put(
        "/api/public/guest-preferences",
        headers={"X-Guest-Token": token_a},
        json={"system_language": "hi"},
    )
    assert only_sys.status_code == 200
    assert only_sys.json()["system_language"] == "hi"
    assert only_sys.json()["voice_language"] == "kn"
    assert only_sys.json()["voice_profile"] == "INDIAN_MALE"

    # Unknown voice profiles are rejected strictly with 422
    invalid_voice = client.put(
        "/api/public/guest-preferences",
        headers={"X-Guest-Token": token_a},
        json={"voice_language": "kn", "voice_profile": "NONEXISTENT_VOICE"},
    )
    assert invalid_voice.status_code == 422

    # Selecting an incompatible US voice profile on an Indian Voice Language (kn) auto-switches safely to INDIAN_FEMALE
    compat_voice = client.put(
        "/api/public/guest-preferences",
        headers={"X-Guest-Token": token_a},
        json={"voice_language": "kn", "voice_profile": "US_FEMALE"},
    )
    assert compat_voice.status_code == 200
    cdata = compat_voice.json()
    assert cdata["voice_profile"] == "INDIAN_FEMALE"
    assert cdata["voice_auto_switched"] is True
    assert cdata["switch_notice"]

    # 2. Logged-in customer independence across all 9 System + Voice combinations
    cust_headers = _login_customer(client)
    combos = [
        ("en-IN", "kn"),
        ("en-IN", "hi"),
        ("en-IN", "ta"),
        ("en-IN", "te"),
        ("kn", "en-IN"),
        ("hi", "kn"),
        ("ta", "te"),
        ("te", "hi"),
        ("en-IN", "en-IN"),
    ]
    script_check = {
        "kn": ("\u0c80", "\u0cff"),
        "hi": ("\u0900", "\u097f"),
        "ta": ("\u0b80", "\u0bff"),
        "te": ("\u0c00", "\u0c7f"),
    }

    mgr_headers = {"Authorization": f"Bearer {staff_tokens['MANAGER']}"}
    paneer_id = next(
        it["id"]
        for it in client.get("/api/manager/menu", headers=mgr_headers).json()["items"]
        if it["name"] == "Paneer Tikka"
    )

    with patch(
        "app.voice.providers.EdgeNeuralTTSAdapter.synthesize",
        new=AsyncMock(return_value=(b"ID3_COMBO_MP3", "audio/mpeg", "mp3")),
    ):
        for sys_lang, voice_lang in combos:
            upd = client.put(
                "/api/customer/voice-preferences",
                headers=cust_headers,
                json={"system_language": sys_lang, "voice_language": voice_lang},
            )
            assert upd.status_code == 200, upd.text
            persisted = client.get("/api/customer/voice-preferences", headers=cust_headers).json()
            assert persisted["system_language"] == sys_lang
            assert persisted["voice_language"] == voice_lang

            # Menu payload honors System Language (not Voice Language)
            menu_resp = client.get(f"/api/public/restaurants/demo-cafe/menu?lang={sys_lang}")
            assert menu_resp.status_code == 200
            menu_item = next(i for i in menu_resp.json()["items"] if i["id"] == paneer_id)
            if sys_lang in script_check:
                lo, hi_c = script_check[sys_lang]
                assert any(lo <= ch <= hi_c for ch in menu_item["description"]), (
                    f"Menu description not localized for sys={sys_lang}: {menu_item['description']}"
                )

            # Narration honors Voice Language (not System Language)
            nar_resp = client.get(
                f"/api/public/restaurants/demo-cafe/menu/items/{paneer_id}/narration",
                params={"lang": voice_lang, "voice_profile": "INDIAN_FEMALE"},
            )
            assert nar_resp.status_code == 200
            ndata = nar_resp.json()
            assert ndata["language_code"] == voice_lang
            if voice_lang in script_check:
                lo, hi_c = script_check[voice_lang]
                assert any(lo <= ch <= hi_c for ch in ndata["transcript"]), (
                    f"Narration transcript ignored voice={voice_lang}: {ndata['transcript']}"
                )


def test_all_official_catalog_descriptions_fully_translated():
    from app.catalog_data import OFFICIAL_MENU_CATALOG
    from app.voice.translator import _CANONICAL_DESCRIPTIONS, localize_verified_description

    unique_descriptions = sorted({item.description for item in OFFICIAL_MENU_CATALOG if item.description})
    assert len(unique_descriptions) >= 75

    script_ranges = {
        "hi": ("\u0900", "\u097f"),
        "kn": ("\u0c80", "\u0cff"),
        "ta": ("\u0b80", "\u0bff"),
        "te": ("\u0c00", "\u0c7f"),
        "ml": ("\u0d00", "\u0d7f"),
        "mr": ("\u0900", "\u097f"),
        "bn": ("\u0980", "\u09ff"),
        "gu": ("\u0a80", "\u0aff"),
        "ur": ("\u0600", "\u06ff"),
    }

    for desc in unique_descriptions:
        assert desc in _CANONICAL_DESCRIPTIONS, f"Missing canonical translations map for: {desc}"
        for lang, (lo, hi_c) in script_ranges.items():
            translated = localize_verified_description(desc, lang)
            assert any(lo <= ch <= hi_c for ch in translated), (
                f"Expected {lang} script for '{desc}', got: {translated}"
            )


def test_tea_coffee_lemon_tea_and_variant_aware_narration(client, staff_tokens, published_demo_menu):
    from unittest.mock import AsyncMock, patch

    mgr_headers = {"Authorization": f"Bearer {staff_tokens['MANAGER']}"}
    mgr_items = client.get("/api/manager/menu", headers=mgr_headers).json()["items"]
    by_name = {item["name"]: item for item in mgr_items}

    # 1. Tea, Coffee, Lemon Tea NEVER narrated merely as "vegetarian dish" and never fabricate milk/sugar
    for name, expected_word, expected_rupees in (
        ("Tea", "tea", "25"),
        ("Coffee", "coffee", "25"),
        ("Lemon Tea", "lemon", "30"),
    ):
        item = by_name[name]
        with patch(
            "app.voice.providers.EdgeNeuralTTSAdapter.synthesize",
            new=AsyncMock(return_value=(b"ID3_BEV_MP3", "audio/mpeg", "mp3")),
        ):
            en_res = client.get(
                f"/api/public/restaurants/demo-cafe/menu/items/{item['id']}/narration",
                params={"lang": "en-IN", "voice_profile": "INDIAN_FEMALE"},
            )
            hi_res = client.get(
                f"/api/public/restaurants/demo-cafe/menu/items/{item['id']}/narration",
                params={"lang": "hi", "voice_profile": "INDIAN_FEMALE"},
            )
        assert en_res.status_code == 200
        assert hi_res.status_code == 200
        en_text = en_res.json()["transcript"]
        hi_text = hi_res.json()["transcript"]
        assert "vegetarian dish" not in en_text.lower()
        assert expected_word in en_text.lower()
        assert expected_rupees in en_text
        assert "boosts immunity" not in en_text.lower()
        assert "controls diabetes" not in en_text.lower()
        assert any("\u0900" <= c <= "\u097f" for c in hi_text)

    # 2. Variant-aware narration switches description + price + hash on variant selection
    variant_checks = [
        ("Boost / Horlicks", "Boost", "Horlicks", ("chocolate", "25"), ("malted", "25")),
        ("Soft Drinks / Mineral Water", "Soft Drinks (300 ml)", "Mineral Water (1 L)", ("45",), ("water", "25")),
        ("Tandoori Chicken (Half / Full)", "Half", "Full", ("320",), ("580",)),
        ("Egg Puff / Chicken Roll", "Egg Puff", "Chicken Roll", ("pastry", "130"), ("flatbread", "130")),
    ]
    for dish_name, lbl_a, lbl_b, expect_a, expect_b in variant_checks:
        dish = by_name[dish_name]
        v_a = next(v for v in dish["variants"] if v["label"] == lbl_a)
        v_b = next(v for v in dish["variants"] if v["label"] == lbl_b)
        with patch(
            "app.voice.providers.EdgeNeuralTTSAdapter.synthesize",
            new=AsyncMock(return_value=(b"ID3_VAR_MP3", "audio/mpeg", "mp3")),
        ):
            res_a = client.get(
                f"/api/public/restaurants/demo-cafe/menu/items/{dish['id']}/narration",
                params={"lang": "en-IN", "variant_id": v_a["id"]},
            ).json()
            res_b = client.get(
                f"/api/public/restaurants/demo-cafe/menu/items/{dish['id']}/narration",
                params={"lang": "en-IN", "variant_id": v_b["id"]},
            ).json()
        assert res_a["variant_id"] == v_a["id"]
        assert res_b["variant_id"] == v_b["id"]
        assert res_a["content_hash"] != res_b["content_hash"]
        assert res_a["transcript"] != res_b["transcript"]
        for tok in expect_a:
            assert tok in res_a["transcript"].lower(), f"{dish_name} {lbl_a}: {res_a['transcript']}"
        for tok in expect_b:
            assert tok in res_b["transcript"].lower(), f"{dish_name} {lbl_b}: {res_b['transcript']}"


