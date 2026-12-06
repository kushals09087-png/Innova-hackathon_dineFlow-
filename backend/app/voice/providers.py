"""Provider-independent SpeechRecognitionService & TextToSpeechService adapters.

Includes:
- EdgeNeuralTTSAdapter (default real multilingual neural voice synthesis via `edge-tts`
  covering English India/US and Indian languages with distinct Male/Female neural voices).
- SarvamSTTAdapter & SarvamTTSAdapter (cloud adapter activated when SARVAM_API_KEY is configured).
- Strict audio caching keyed by (restaurant_id, dish_id, content_hash, lang, voice_profile,
  provider, voice_id, speed) so stale English audio can never be served for another language.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import logging
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx

from ..config import Settings, settings
from .registry import LanguageCapabilityRegistry

logger = logging.getLogger("dineflow.voice.providers")

_SHARED_HTTP_CLIENT: httpx.AsyncClient | None = None


def _get_shared_http_client() -> httpx.AsyncClient:
    global _SHARED_HTTP_CLIENT
    if _SHARED_HTTP_CLIENT is None or _SHARED_HTTP_CLIENT.is_closed:
        _SHARED_HTTP_CLIENT = httpx.AsyncClient(
            timeout=httpx.Timeout(20.0, connect=5.0),
            limits=httpx.Limits(max_connections=32, max_keepalive_connections=16),
        )
    return _SHARED_HTTP_CLIENT


async def close_shared_http_client() -> None:
    global _SHARED_HTTP_CLIENT
    if _SHARED_HTTP_CLIENT is not None and not _SHARED_HTTP_CLIENT.is_closed:
        await _SHARED_HTTP_CLIENT.aclose()
    _SHARED_HTTP_CLIENT = None


def _write_audio_file(cache_root: Path, out_path: Path, audio_bytes: bytes) -> None:
    cache_root.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(f"{out_path.suffix}.tmp")
    tmp_path.write_bytes(audio_bytes)
    tmp_path.replace(out_path)

MAX_AUDIO_UPLOAD_BYTES = 4 * 1024 * 1024
ALLOWED_AUDIO_MIME_TYPES = frozenset(
    {"audio/webm", "audio/wav", "audio/x-wav", "audio/ogg", "audio/mpeg", "audio/mp4"}
)
_SAFE_CACHE_KEY_RE = re.compile(r"^[a-f0-9]{64}$")

_SARVAM_VOICE_BY_PROFILE = {
    "INDIAN_MALE": "abhilash",
    "INDIAN_FEMALE": "anushka",
    "US_MALE": "abhilash",
    "US_FEMALE": "anushka",
}


class SpeechProviderUnavailableError(RuntimeError):
    """Raised cleanly when no configured speech provider supports the requested language/voice."""


@dataclass(frozen=True)
class SpeechRecognitionResult:
    transcript: str
    detected_language: str
    provider: str
    raw_audio_retained: bool = False


@dataclass(frozen=True)
class SpeechSynthesisResult:
    cache_key: str
    audio_path: Path
    media_type: str
    file_ext: str
    provider: str
    voice_profile: str
    provider_voice_id: str
    from_cache: bool


class STTAdapter(Protocol):
    provider_id: str

    async def transcribe(
        self, audio_bytes: bytes, mime_type: str, language_bcp47: str
    ) -> SpeechRecognitionResult: ...


class TTSAdapter(Protocol):
    provider_id: str

    async def synthesize(
        self, text: str, voice_name: str, language_code: str, speed: float
    ) -> tuple[bytes, str, str]: ...


class EdgeNeuralTTSAdapter:
    """Real Neural TTS via Microsoft Edge Read Aloud neural voices (zero API key required)."""

    provider_id = "edge_neural"

    async def synthesize(
        self, text: str, voice_name: str, language_code: str, speed: float
    ) -> tuple[bytes, str, str]:
        _ = language_code
        try:
            import edge_tts
        except ImportError as exc:
            raise SpeechProviderUnavailableError("edge-tts package is not installed") from exc

        safe_speed = max(0.75, min(1.35, float(speed)))
        rate_pct = round((safe_speed - 1.0) * 100)
        rate_str = f"{rate_pct:+d}%"

        communicate = edge_tts.Communicate(text[:1200], voice_name, rate=rate_str)
        chunks: list[bytes] = []
        try:
            async with asyncio.timeout(15.0):
                async for msg in communicate.stream():
                    if msg.get("type") == "audio":
                        chunks.append(msg["data"])
        except Exception as exc:
            logger.warning("Edge Neural TTS synthesis failed for voice=%s: %s", voice_name, exc)
            raise SpeechProviderUnavailableError("Cloud voice synthesis temporarily unavailable.") from exc

        audio = b"".join(chunks)
        if not audio:
            raise SpeechProviderUnavailableError("Edge Neural TTS produced empty audio")
        return audio, "audio/mpeg", "mp3"


class SarvamSTTAdapter:
    """Sarvam AI STT adapter using secure backend environment API key."""

    provider_id = "sarvam"

    def __init__(self, runtime_settings: Settings) -> None:
        self._api_key = runtime_settings.sarvam_api_key.strip()
        self._base_url = runtime_settings.sarvam_base_url.rstrip("/")

    async def transcribe(
        self, audio_bytes: bytes, mime_type: str, language_bcp47: str
    ) -> SpeechRecognitionResult:
        if not self._api_key:
            raise SpeechProviderUnavailableError("SARVAM_API_KEY is not configured")
        ext = mime_type.split("/")[-1].replace("x-wav", "wav")
        client = _get_shared_http_client()
        files = {"file": (f"voice-query.{ext}", audio_bytes, mime_type)}
        data = {"language_code": language_bcp47 or "unknown", "model": "saarika:v2.5"}
        resp = await client.post(
            f"{self._base_url}/speech-to-text",
            headers={"api-subscription-key": self._api_key},
            files=files,
            data=data,
            timeout=18.0,
        )
        if resp.status_code != 200:
            raise SpeechProviderUnavailableError(f"STT provider returned HTTP {resp.status_code}")
        payload = resp.json()
        return SpeechRecognitionResult(
            transcript=str(payload.get("transcript") or "").strip(),
            detected_language=str(payload.get("language_code") or language_bcp47 or "auto"),
            provider=self.provider_id,
            raw_audio_retained=False,
        )


class SarvamTTSAdapter:
    """Sarvam AI Bulbul TTS adapter returning WAV audio bytes cleanly."""

    provider_id = "sarvam"

    def __init__(self, runtime_settings: Settings) -> None:
        self._api_key = runtime_settings.sarvam_api_key.strip()
        self._base_url = runtime_settings.sarvam_base_url.rstrip("/")

    async def synthesize(
        self, text: str, voice_name: str, language_code: str, speed: float
    ) -> tuple[bytes, str, str]:
        if not self._api_key:
            raise SpeechProviderUnavailableError("SARVAM_API_KEY is not configured")
        safe_voice = voice_name or "anushka"
        safe_speed = max(0.75, min(1.35, float(speed)))
        client = _get_shared_http_client()
        resp = await client.post(
            f"{self._base_url}/text-to-speech",
            headers={
                "api-subscription-key": self._api_key,
                "Content-Type": "application/json",
            },
            json={
                "inputs": [text[:1200]],
                "target_language_code": language_code,
                "speaker": safe_voice,
                "pace": safe_speed,
                "model": "bulbul:v2",
            },
            timeout=20.0,
        )
        if resp.status_code != 200:
            raise SpeechProviderUnavailableError(f"TTS provider returned HTTP {resp.status_code}")
        audios = resp.json().get("audios") or []
        if not audios:
            raise SpeechProviderUnavailableError("TTS provider returned an empty audio list")
        return base64.b64decode(audios[0]), "audio/wav", "wav"


def _synthesize_macos_offline_sync(text: str, voice_name: str, speed: float) -> tuple[bytes, str, str]:
    """Optional macOS local `say` + `afconvert` fallback ONLY for verified matching OS voices."""
    if not Path("/usr/bin/say").is_file() or not Path("/usr/bin/afconvert").is_file():
        raise SpeechProviderUnavailableError("Offline macOS speech tools unavailable")
    wpm = max(120, min(240, int(175 * float(speed))))
    with tempfile.TemporaryDirectory() as tmp:
        aiff_path = Path(tmp) / "out.aiff"
        wav_path = Path(tmp) / "out.wav"
        subprocess.run(
            ["/usr/bin/say", "-v", voice_name, "-r", str(wpm), "-o", str(aiff_path), text[:1000]],
            check=True,
            capture_output=True,
            timeout=15,
        )
        subprocess.run(
            ["/usr/bin/afconvert", "-f", "WAVE", "-d", "LEI16@22050", str(aiff_path), str(wav_path)],
            check=True,
            capture_output=True,
            timeout=10,
        )
        data = wav_path.read_bytes()
    if not data:
        raise SpeechProviderUnavailableError("Offline local speech generation produced empty audio")
    return data, "audio/wav", "wav"


class MacOSMatchingFallbackAdapter:
    """Offline macOS local synthesis ONLY when OS has a verified matching-locale voice."""

    provider_id = "macos_say_local"

    async def synthesize(
        self, text: str, voice_name: str, language_code: str, speed: float
    ) -> tuple[bytes, str, str]:
        _ = language_code
        try:
            return await asyncio.to_thread(_synthesize_macos_offline_sync, text, voice_name, speed)
        except Exception as exc:
            logger.warning("Local macOS TTS fallback unavailable for voice=%s: %s", voice_name, exc)
            raise SpeechProviderUnavailableError("Local offline voice synthesis unavailable right now.") from exc


class SpeechRecognitionService:
    """Handles transient voice search transcription without storing customer audio."""

    def __init__(
        self,
        runtime_settings: Settings = settings,
        registry: LanguageCapabilityRegistry | None = None,
    ) -> None:
        self.settings = runtime_settings
        self.registry = registry or LanguageCapabilityRegistry(runtime_settings)

    def _adapter(self) -> STTAdapter | None:
        if self.registry.sarvam_stt_enabled():
            return SarvamSTTAdapter(self.settings)
        return None

    async def transcribe_transient(
        self, audio_bytes: bytes, mime_type: str, language: str = "auto"
    ) -> SpeechRecognitionResult:
        if not audio_bytes:
            raise ValueError("Audio payload cannot be empty")
        if len(audio_bytes) > MAX_AUDIO_UPLOAD_BYTES:
            raise ValueError("Voice recording exceeds 4 MB limit")
        clean_mime = (mime_type or "").split(";")[0].strip().lower()
        if clean_mime not in ALLOWED_AUDIO_MIME_TYPES:
            raise ValueError("Unsupported audio format")

        adapter = self._adapter()
        if adapter is None:
            raise SpeechProviderUnavailableError(
                "No backend cloud speech recognition provider is configured. "
                "Use browser speech fallback or type directly into search."
            )

        target_bcp47 = "unknown"
        if language and language != "auto":
            spec = self.registry.get_spec(language)
            if not spec.sarvam_stt:
                raise SpeechProviderUnavailableError(
                    f"{spec.name_en} is not enabled on the configured STT provider."
                )
            target_bcp47 = spec.sarvam_code or spec.bcp47

        # Strictly transient in-memory transcription; zero audio files saved to disk.
        return await adapter.transcribe(audio_bytes, clean_mime, target_bcp47)


class TextToSpeechService:
    """Synthesizes reusable dish/preview audio keyed by restaurant, dish, hash, lang & voice."""

    def __init__(
        self,
        runtime_settings: Settings = settings,
        registry: LanguageCapabilityRegistry | None = None,
    ) -> None:
        self.settings = runtime_settings
        self.registry = registry or LanguageCapabilityRegistry(runtime_settings)
        configured_dir = Path(runtime_settings.voice_cache_dir)
        if configured_dir.is_absolute():
            self.cache_root = configured_dir.resolve()
        elif os.environ.get("VERCEL"):
            self.cache_root = Path("/tmp/dineflow_voice_cache")
        else:
            backend_root = Path(__file__).resolve().parents[2]
            self.cache_root = (backend_root / configured_dir).resolve()

    def get_cached_audio_file(self, cache_key: str) -> tuple[Path, str] | None:
        if not _SAFE_CACHE_KEY_RE.fullmatch(cache_key):
            return None
        for ext, mime in (("mp3", "audio/mpeg"), ("wav", "audio/wav")):
            target = (self.cache_root / f"{cache_key}.{ext}").resolve()
            if target.parent == self.cache_root and target.is_file():
                return target, mime
        return None

    async def synthesize_text(
        self,
        *,
        restaurant_id: int,
        menu_item_id: int,
        text: str,
        language_code: str,
        content_hash: str,
        voice_profile: str = "INDIAN_FEMALE",
        speed: float = 1.0,
    ) -> SpeechSynthesisResult:
        spec = self.registry.get_spec(language_code)
        resolved_profile, _, _ = self.registry.resolve_voice_profile(spec.code, voice_profile)

        # Select genuine provider & language-matched voice identifier (NEVER substitute US/English for Indic)
        provider: TTSAdapter | None = None
        provider_voice_id = ""
        target_locale = spec.bcp47

        if self.registry.sarvam_tts_enabled() and spec.sarvam_tts and spec.sarvam_code:
            provider = SarvamTTSAdapter(self.settings)
            provider_voice_id = _SARVAM_VOICE_BY_PROFILE[resolved_profile]
            target_locale = spec.sarvam_code
        elif self.registry.edge_neural_tts_enabled() and resolved_profile in spec.edge_voices:
            provider = EdgeNeuralTTSAdapter()
            provider_voice_id, target_locale = spec.edge_voices[resolved_profile]

        if provider is None:
            raise SpeechProviderUnavailableError(
                f"Real audio synthesis for {spec.name_en} ({resolved_profile.replace('_', ' ').title()}) "
                "requires configuring SARVAM_API_KEY in backend settings."
            )

        cache_identity = (
            f"r:{restaurant_id}:d:{menu_item_id}:h:{content_hash}:"
            f"lang:{spec.code}:prof:{resolved_profile}:prov:{provider.provider_id}:"
            f"vid:{provider_voice_id}:spd:{speed:.2f}"
        )
        cache_key = hashlib.sha256(cache_identity.encode("utf-8")).hexdigest()

        existing = self.get_cached_audio_file(cache_key)
        if existing is not None:
            path, mime = existing
            return SpeechSynthesisResult(
                cache_key=cache_key,
                audio_path=path,
                media_type=mime,
                file_ext=path.suffix.lstrip("."),
                provider=provider.provider_id,
                voice_profile=resolved_profile,
                provider_voice_id=provider_voice_id,
                from_cache=True,
            )

        try:
            audio_bytes, media_type, file_ext = await provider.synthesize(
                text=text,
                voice_name=provider_voice_id,
                language_code=target_locale,
                speed=speed,
            )
        except SpeechProviderUnavailableError:
            # Offline resilience ONLY when macOS actually has an installed matching voice for that exact language
            if resolved_profile in spec.macos_voices:
                os_voice, os_locale = spec.macos_voices[resolved_profile]
                local_adapter = MacOSMatchingFallbackAdapter()
                audio_bytes, media_type, file_ext = await local_adapter.synthesize(
                    text=text, voice_name=os_voice, language_code=os_locale, speed=speed
                )
                provider = local_adapter
                provider_voice_id = os_voice
            else:
                raise

        out_path = (self.cache_root / f"{cache_key}.{file_ext}").resolve()
        await asyncio.to_thread(_write_audio_file, self.cache_root, out_path, audio_bytes)
        return SpeechSynthesisResult(
            cache_key=cache_key,
            audio_path=out_path,
            media_type=media_type,
            file_ext=file_ext,
            provider=provider.provider_id,
            voice_profile=resolved_profile,
            provider_voice_id=provider_voice_id,
            from_cache=False,
        )
