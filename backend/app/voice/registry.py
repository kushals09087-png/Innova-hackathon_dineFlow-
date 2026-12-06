"""LanguageCapabilityRegistry: Standardized 4 voice profiles and genuine
language-to-locale/voice mappings across English & Indian languages.

Enforces:
- Exactly four standard voice profile IDs:
  1. INDIAN_MALE  ("Indian Male")
  2. INDIAN_FEMALE ("Indian Female")
  3. US_MALE      ("US Male")
  4. US_FEMALE    ("US Female")
- Automatic safe adjustment when switching from US English voices to Indian languages
  (US_MALE -> INDIAN_MALE, US_FEMALE -> INDIAN_FEMALE), never speaking Indian text
  through an English-only US voice.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from ..config import Settings, settings

STANDARD_VOICE_IDS = ("INDIAN_MALE", "INDIAN_FEMALE", "US_MALE", "US_FEMALE")


@dataclass(frozen=True)
class VoiceProfileSpec:
    id: str
    label: str
    accent_group: str  # INDIAN | US
    gender: str        # male | female


STANDARD_VOICE_PROFILES: tuple[VoiceProfileSpec, ...] = (
    VoiceProfileSpec(id="INDIAN_MALE", label="Indian Male", accent_group="INDIAN", gender="male"),
    VoiceProfileSpec(id="INDIAN_FEMALE", label="Indian Female", accent_group="INDIAN", gender="female"),
    VoiceProfileSpec(id="US_MALE", label="US Male", accent_group="US", gender="male"),
    VoiceProfileSpec(id="US_FEMALE", label="US Female", accent_group="US", gender="female"),
)


@dataclass(frozen=True)
class _BaseLanguageSpec:
    code: str
    ui_code: str
    bcp47: str
    name_en: str
    native_name: str
    is_english: bool
    is_constitutional_indian: bool
    supported_scripts: tuple[str, ...]
    interface_status: str  # FULL | PARTIAL
    edge_voices: dict[str, tuple[str, str]]  # profile_id -> (edge_voice_name, edge_locale)
    sarvam_code: str | None
    sarvam_stt: bool
    sarvam_tts: bool
    macos_voices: dict[str, tuple[str, str]]  # profile_id -> (voice_name, locale)
    browser_stt_possible: bool
    supports_mixed_english_search: bool
    pronunciation_status: str
    notes: str


# Prioritized 14 languages + full extensible list for all 22 Constitutional Indian Languages
_LANGUAGE_SPECS: tuple[_BaseLanguageSpec, ...] = (
    _BaseLanguageSpec(
        code="en-IN",
        ui_code="en",
        bcp47="en-IN",
        name_en="English (India)",
        native_name="English (India)",
        is_english=True,
        is_constitutional_indian=False,
        supported_scripts=("Latin",),
        interface_status="FULL",
        edge_voices={
            "INDIAN_MALE": ("en-IN-PrabhatNeural", "en-IN"),
            "INDIAN_FEMALE": ("en-IN-NeerjaNeural", "en-IN"),
            "US_MALE": ("en-US-GuyNeural", "en-US"),
            "US_FEMALE": ("en-US-JennyNeural", "en-US"),
        },
        sarvam_code="en-IN",
        sarvam_stt=True,
        sarvam_tts=True,
        macos_voices={
            "INDIAN_MALE": ("Rishi", "en_IN"),
            "INDIAN_FEMALE": ("Tara", "en_IN"),
            "US_MALE": ("Albert", "en_US"),
            "US_FEMALE": ("Samantha", "en_US"),
        },
        browser_stt_possible=True,
        supports_mixed_english_search=True,
        pronunciation_status="NEURAL_VOICE_READY",
        notes="Supports Indian Male/Female (en-IN) and US Male/Female (en-US) voices.",
    ),
    _BaseLanguageSpec(
        code="en",
        ui_code="en",
        bcp47="en-US",
        name_en="English",
        native_name="English",
        is_english=True,
        is_constitutional_indian=False,
        supported_scripts=("Latin",),
        interface_status="FULL",
        edge_voices={
            "INDIAN_MALE": ("en-IN-PrabhatNeural", "en-IN"),
            "INDIAN_FEMALE": ("en-IN-NeerjaNeural", "en-IN"),
            "US_MALE": ("en-US-GuyNeural", "en-US"),
            "US_FEMALE": ("en-US-JennyNeural", "en-US"),
        },
        sarvam_code="en-IN",
        sarvam_stt=True,
        sarvam_tts=True,
        macos_voices={
            "INDIAN_MALE": ("Rishi", "en_IN"),
            "INDIAN_FEMALE": ("Tara", "en_IN"),
            "US_MALE": ("Albert", "en_US"),
            "US_FEMALE": ("Samantha", "en_US"),
        },
        browser_stt_possible=True,
        supports_mixed_english_search=True,
        pronunciation_status="NEURAL_VOICE_READY",
        notes="Supports Indian Male/Female and US Male/Female English voices.",
    ),
    _BaseLanguageSpec(
        code="hi",
        ui_code="hi",
        bcp47="hi-IN",
        name_en="Hindi",
        native_name="हिन्दी",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Devanagari", "Latin transliteration"),
        interface_status="FULL",
        edge_voices={
            "INDIAN_MALE": ("hi-IN-MadhurNeural", "hi-IN"),
            "INDIAN_FEMALE": ("hi-IN-SwaraNeural", "hi-IN"),
        },
        sarvam_code="hi-IN",
        sarvam_stt=True,
        sarvam_tts=True,
        macos_voices={"INDIAN_MALE": ("Lekha", "hi_IN"), "INDIAN_FEMALE": ("Lekha", "hi_IN")},
        browser_stt_possible=True,
        supports_mixed_english_search=True,
        pronunciation_status="NEURAL_VOICE_READY",
        notes="Speaks natural everyday Hindi using Indian Male (hi-IN-MadhurNeural) and Indian Female (hi-IN-SwaraNeural) voices.",
    ),
    _BaseLanguageSpec(
        code="kn",
        ui_code="kn",
        bcp47="kn-IN",
        name_en="Kannada",
        native_name="ಕನ್ನಡ",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Kannada", "Latin transliteration"),
        interface_status="FULL",
        edge_voices={
            "INDIAN_MALE": ("kn-IN-GaganNeural", "kn-IN"),
            "INDIAN_FEMALE": ("kn-IN-SapnaNeural", "kn-IN"),
        },
        sarvam_code="kn-IN",
        sarvam_stt=True,
        sarvam_tts=True,
        macos_voices={"INDIAN_MALE": ("Soumya", "kn_IN"), "INDIAN_FEMALE": ("Soumya", "kn_IN")},
        browser_stt_possible=True,
        supports_mixed_english_search=True,
        pronunciation_status="NEURAL_VOICE_READY",
        notes="Speaks clear everyday Kannada using Indian Male (kn-IN-GaganNeural) and Indian Female (kn-IN-SapnaNeural) voices.",
    ),
    _BaseLanguageSpec(
        code="ta",
        ui_code="ta",
        bcp47="ta-IN",
        name_en="Tamil",
        native_name="தமிழ்",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Tamil", "Latin transliteration"),
        interface_status="FULL",
        edge_voices={
            "INDIAN_MALE": ("ta-IN-ValluvarNeural", "ta-IN"),
            "INDIAN_FEMALE": ("ta-IN-PallaviNeural", "ta-IN"),
        },
        sarvam_code="ta-IN",
        sarvam_stt=True,
        sarvam_tts=True,
        macos_voices={"INDIAN_MALE": ("Vani", "ta_IN"), "INDIAN_FEMALE": ("Vani", "ta_IN")},
        browser_stt_possible=True,
        supports_mixed_english_search=True,
        pronunciation_status="NEURAL_VOICE_READY",
        notes="Speaks clear Tamil using Indian Male (ta-IN-ValluvarNeural) and Indian Female (ta-IN-PallaviNeural) voices.",
    ),
    _BaseLanguageSpec(
        code="te",
        ui_code="te",
        bcp47="te-IN",
        name_en="Telugu",
        native_name="తెలుగు",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Telugu", "Latin transliteration"),
        interface_status="FULL",
        edge_voices={
            "INDIAN_MALE": ("te-IN-MohanNeural", "te-IN"),
            "INDIAN_FEMALE": ("te-IN-ShrutiNeural", "te-IN"),
        },
        sarvam_code="te-IN",
        sarvam_stt=True,
        sarvam_tts=True,
        macos_voices={"INDIAN_MALE": ("Geeta", "te_IN"), "INDIAN_FEMALE": ("Geeta", "te_IN")},
        browser_stt_possible=True,
        supports_mixed_english_search=True,
        pronunciation_status="NEURAL_VOICE_READY",
        notes="Speaks everyday Telugu using Indian Male (te-IN-MohanNeural) and Indian Female (te-IN-ShrutiNeural) voices.",
    ),
    _BaseLanguageSpec(
        code="ml",
        ui_code="ml",
        bcp47="ml-IN",
        name_en="Malayalam",
        native_name="മലയാളം",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Malayalam", "Latin transliteration"),
        interface_status="FULL",
        edge_voices={
            "INDIAN_MALE": ("ml-IN-MidhunNeural", "ml-IN"),
            "INDIAN_FEMALE": ("ml-IN-SobhanaNeural", "ml-IN"),
        },
        sarvam_code="ml-IN",
        sarvam_stt=True,
        sarvam_tts=True,
        macos_voices={},
        browser_stt_possible=True,
        supports_mixed_english_search=True,
        pronunciation_status="NEURAL_VOICE_READY",
        notes="Speaks Malayalam using Indian Male (ml-IN-MidhunNeural) and Indian Female (ml-IN-SobhanaNeural) voices.",
    ),
    _BaseLanguageSpec(
        code="mr",
        ui_code="mr",
        bcp47="mr-IN",
        name_en="Marathi",
        native_name="मराठी",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Devanagari", "Latin transliteration"),
        interface_status="FULL",
        edge_voices={
            "INDIAN_MALE": ("mr-IN-ManoharNeural", "mr-IN"),
            "INDIAN_FEMALE": ("mr-IN-AarohiNeural", "mr-IN"),
        },
        sarvam_code="mr-IN",
        sarvam_stt=True,
        sarvam_tts=True,
        macos_voices={},
        browser_stt_possible=True,
        supports_mixed_english_search=True,
        pronunciation_status="NEURAL_VOICE_READY",
        notes="Speaks Marathi using Indian Male (mr-IN-ManoharNeural) and Indian Female (mr-IN-AarohiNeural) voices.",
    ),
    _BaseLanguageSpec(
        code="bn",
        ui_code="bn",
        bcp47="bn-IN",
        name_en="Bengali",
        native_name="বাংলা",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Bengali", "Latin transliteration"),
        interface_status="FULL",
        edge_voices={
            "INDIAN_MALE": ("bn-IN-BashkarNeural", "bn-IN"),
            "INDIAN_FEMALE": ("bn-IN-TanishaaNeural", "bn-IN"),
        },
        sarvam_code="bn-IN",
        sarvam_stt=True,
        sarvam_tts=True,
        macos_voices={"INDIAN_MALE": ("Piya", "bn_IN"), "INDIAN_FEMALE": ("Piya", "bn_IN")},
        browser_stt_possible=True,
        supports_mixed_english_search=True,
        pronunciation_status="NEURAL_VOICE_READY",
        notes="Speaks Bengali using Indian Male (bn-IN-BashkarNeural) and Indian Female (bn-IN-TanishaaNeural) voices.",
    ),
    _BaseLanguageSpec(
        code="gu",
        ui_code="gu",
        bcp47="gu-IN",
        name_en="Gujarati",
        native_name="ગુજરાતી",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Gujarati", "Latin transliteration"),
        interface_status="FULL",
        edge_voices={
            "INDIAN_MALE": ("gu-IN-NiranjanNeural", "gu-IN"),
            "INDIAN_FEMALE": ("gu-IN-DhwaniNeural", "gu-IN"),
        },
        sarvam_code="gu-IN",
        sarvam_stt=True,
        sarvam_tts=True,
        macos_voices={},
        browser_stt_possible=True,
        supports_mixed_english_search=True,
        pronunciation_status="NEURAL_VOICE_READY",
        notes="Speaks Gujarati using Indian Male (gu-IN-NiranjanNeural) and Indian Female (gu-IN-DhwaniNeural) voices.",
    ),
    _BaseLanguageSpec(
        code="ur",
        ui_code="ur",
        bcp47="ur-IN",
        name_en="Urdu",
        native_name="اُردُو",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Perso-Arabic Nasta'liq", "Latin transliteration"),
        interface_status="FULL",
        edge_voices={
            "INDIAN_MALE": ("ur-IN-SalmanNeural", "ur-IN"),
            "INDIAN_FEMALE": ("ur-IN-GulNeural", "ur-IN"),
        },
        sarvam_code="ur-IN",
        sarvam_stt=True,
        sarvam_tts=False,
        macos_voices={},
        browser_stt_possible=True,
        supports_mixed_english_search=True,
        pronunciation_status="NEURAL_VOICE_READY",
        notes="Speaks Urdu using Indian Male (ur-IN-SalmanNeural) and Indian Female (ur-IN-GulNeural) voices.",
    ),
    _BaseLanguageSpec(
        code="pa",
        ui_code="en",
        bcp47="pa-IN",
        name_en="Punjabi",
        native_name="ਪੰਜਾਬੀ",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Gurmukhi", "Shahmukhi", "Latin transliteration"),
        interface_status="PARTIAL",
        edge_voices={},
        sarvam_code="pa-IN",
        sarvam_stt=True,
        sarvam_tts=True,
        macos_voices={},
        browser_stt_possible=True,
        supports_mixed_english_search=True,
        pronunciation_status="AWAITING_PROVIDER_KEY",
        notes="Gurmukhi & transliterated search and Punjabi narration scripts are ready; neural audio requires configuring SARVAM_API_KEY.",
    ),
    _BaseLanguageSpec(
        code="or",
        ui_code="en",
        bcp47="or-IN",
        name_en="Odia",
        native_name="ଓଡ଼ିଆ",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Odia", "Latin transliteration"),
        interface_status="PARTIAL",
        edge_voices={},
        sarvam_code="od-IN",
        sarvam_stt=True,
        sarvam_tts=True,
        macos_voices={},
        browser_stt_possible=False,
        supports_mixed_english_search=True,
        pronunciation_status="AWAITING_PROVIDER_KEY",
        notes="Odia script search and localized dish scripts are ready; neural audio requires configuring SARVAM_API_KEY.",
    ),
    _BaseLanguageSpec(
        code="as",
        ui_code="en",
        bcp47="as-IN",
        name_en="Assamese",
        native_name="অসমীয়া",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Bengali-Assamese", "Latin transliteration"),
        interface_status="PARTIAL",
        edge_voices={},
        sarvam_code="as-IN",
        sarvam_stt=True,
        sarvam_tts=False,
        macos_voices={},
        browser_stt_possible=False,
        supports_mixed_english_search=True,
        pronunciation_status="AWAITING_PROVIDER_SUPPORT",
        notes="Assamese dish search supported; dedicated neural TTS voice awaits provider availability.",
    ),
    _BaseLanguageSpec(
        code="kok",
        ui_code="en",
        bcp47="kok-IN",
        name_en="Konkani",
        native_name="कोंकणी",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Devanagari", "Kannada", "Latin"),
        interface_status="PARTIAL",
        edge_voices={},
        sarvam_code="kok-IN",
        sarvam_stt=True,
        sarvam_tts=False,
        macos_voices={},
        browser_stt_possible=False,
        supports_mixed_english_search=True,
        pronunciation_status="AWAITING_PROVIDER_SUPPORT",
        notes="Konkani multi-script search supported; dedicated neural TTS voice awaits provider availability.",
    ),
    _BaseLanguageSpec(
        code="ne",
        ui_code="en",
        bcp47="ne-NP",
        name_en="Nepali",
        native_name="नेपाली",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Devanagari", "Latin transliteration"),
        interface_status="PARTIAL",
        edge_voices={
            "INDIAN_MALE": ("ne-NP-SagarNeural", "ne-NP"),
            "INDIAN_FEMALE": ("ne-NP-HemkalaNeural", "ne-NP"),
        },
        sarvam_code="ne-IN",
        sarvam_stt=True,
        sarvam_tts=False,
        macos_voices={},
        browser_stt_possible=True,
        supports_mixed_english_search=True,
        pronunciation_status="NEURAL_VOICE_READY",
        notes="Nepali Devanagari search and neural speech voices enabled via Edge Neural.",
    ),
    _BaseLanguageSpec(
        code="brx",
        ui_code="en",
        bcp47="brx-IN",
        name_en="Bodo",
        native_name="बड़ो",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Devanagari", "Latin transliteration"),
        interface_status="PARTIAL",
        edge_voices={},
        sarvam_code="brx-IN",
        sarvam_stt=True,
        sarvam_tts=False,
        macos_voices={},
        browser_stt_possible=False,
        supports_mixed_english_search=True,
        pronunciation_status="AWAITING_PROVIDER_SUPPORT",
        notes="Devanagari & transliterated search supported; neural TTS awaits provider availability.",
    ),
    _BaseLanguageSpec(
        code="doi",
        ui_code="en",
        bcp47="doi-IN",
        name_en="Dogri",
        native_name="डोगरी",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Devanagari", "Latin transliteration"),
        interface_status="PARTIAL",
        edge_voices={},
        sarvam_code="doi-IN",
        sarvam_stt=True,
        sarvam_tts=False,
        macos_voices={},
        browser_stt_possible=False,
        supports_mixed_english_search=True,
        pronunciation_status="AWAITING_PROVIDER_SUPPORT",
        notes="Devanagari & transliterated search supported; neural TTS awaits provider availability.",
    ),
    _BaseLanguageSpec(
        code="ks",
        ui_code="en",
        bcp47="ks-IN",
        name_en="Kashmiri",
        native_name="کٲشُر / कॉशुर",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Perso-Arabic", "Devanagari", "Latin transliteration"),
        interface_status="PARTIAL",
        edge_voices={},
        sarvam_code="ks-IN",
        sarvam_stt=True,
        sarvam_tts=False,
        macos_voices={},
        browser_stt_possible=False,
        supports_mixed_english_search=True,
        pronunciation_status="AWAITING_PROVIDER_SUPPORT",
        notes="Search & readable text supported; neural TTS awaits provider availability.",
    ),
    _BaseLanguageSpec(
        code="mai",
        ui_code="en",
        bcp47="mai-IN",
        name_en="Maithili",
        native_name="मैथिली",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Devanagari", "Tirhuta", "Latin transliteration"),
        interface_status="PARTIAL",
        edge_voices={},
        sarvam_code="mai-IN",
        sarvam_stt=True,
        sarvam_tts=False,
        macos_voices={},
        browser_stt_possible=False,
        supports_mixed_english_search=True,
        pronunciation_status="AWAITING_PROVIDER_SUPPORT",
        notes="Devanagari search & text fallback enabled; neural TTS awaits provider availability.",
    ),
    _BaseLanguageSpec(
        code="mni",
        ui_code="en",
        bcp47="mni-IN",
        name_en="Manipuri (Meitei)",
        native_name="মৈতৈলোন্ / ꯃꯩꯇꯩꯂꯣꯟ",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Meitei Mayek", "Bengali", "Latin transliteration"),
        interface_status="PARTIAL",
        edge_voices={},
        sarvam_code="mni-IN",
        sarvam_stt=True,
        sarvam_tts=False,
        macos_voices={},
        browser_stt_possible=False,
        supports_mixed_english_search=True,
        pronunciation_status="AWAITING_PROVIDER_SUPPORT",
        notes="Search & text fallback enabled; Meitei speech synthesis awaits provider availability.",
    ),
    _BaseLanguageSpec(
        code="sa",
        ui_code="en",
        bcp47="sa-IN",
        name_en="Sanskrit",
        native_name="संस्कृतम्",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Devanagari", "Latin transliteration"),
        interface_status="PARTIAL",
        edge_voices={},
        sarvam_code="sa-IN",
        sarvam_stt=True,
        sarvam_tts=False,
        macos_voices={},
        browser_stt_possible=False,
        supports_mixed_english_search=True,
        pronunciation_status="AWAITING_PROVIDER_SUPPORT",
        notes="Search & Devanagari text fallback supported; neural TTS awaits provider availability.",
    ),
    _BaseLanguageSpec(
        code="sat",
        ui_code="en",
        bcp47="sat-IN",
        name_en="Santali",
        native_name="ᱥᱟᱱᱛᱟᱲᱤ",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Ol Chiki", "Devanagari", "Latin transliteration"),
        interface_status="PARTIAL",
        edge_voices={},
        sarvam_code="sat-IN",
        sarvam_stt=True,
        sarvam_tts=False,
        macos_voices={},
        browser_stt_possible=False,
        supports_mixed_english_search=True,
        pronunciation_status="AWAITING_PROVIDER_SUPPORT",
        notes="Search & text fallback supported; Santali TTS awaits provider availability.",
    ),
    _BaseLanguageSpec(
        code="sd",
        ui_code="en",
        bcp47="sd-IN",
        name_en="Sindhi",
        native_name="سنڌي / सिन्धी",
        is_english=False,
        is_constitutional_indian=True,
        supported_scripts=("Perso-Arabic", "Devanagari", "Latin transliteration"),
        interface_status="PARTIAL",
        edge_voices={},
        sarvam_code="sd-IN",
        sarvam_stt=True,
        sarvam_tts=False,
        macos_voices={},
        browser_stt_possible=False,
        supports_mixed_english_search=True,
        pronunciation_status="AWAITING_PROVIDER_SUPPORT",
        notes="Search & text fallback supported; Sindhi TTS awaits provider availability.",
    ),
)

_LEGACY_VOICE_ALIASES: dict[str, str] = {
    "anushka": "INDIAN_FEMALE",
    "manisha": "INDIAN_FEMALE",
    "vidya": "INDIAN_FEMALE",
    "arya": "INDIAN_FEMALE",
    "abhilash": "INDIAN_MALE",
    "karun": "INDIAN_MALE",
    "hitesh": "INDIAN_MALE",
    "indian female": "INDIAN_FEMALE",
    "indian male": "INDIAN_MALE",
    "us female": "US_FEMALE",
    "us male": "US_MALE",
}


def normalise_voice_profile_id(raw: str | None) -> str:
    cleaned = (raw or "").strip()
    if not cleaned:
        return "INDIAN_FEMALE"
    upper = cleaned.upper().replace(" ", "_")
    if upper in STANDARD_VOICE_IDS:
        return upper
    lowered = cleaned.lower()
    if lowered in _LEGACY_VOICE_ALIASES:
        return _LEGACY_VOICE_ALIASES[lowered]
    return "INDIAN_FEMALE"


class LanguageCapabilityRegistry:
    """Computes real, inspectable capability matrices and resolves the 4 voice profiles."""

    def __init__(self, runtime_settings: Settings = settings) -> None:
        self._settings = runtime_settings
        self._by_code: dict[str, _BaseLanguageSpec] = {spec.code: spec for spec in _LANGUAGE_SPECS}

    def is_valid_language_code(self, code: str, *, allow_auto: bool = False) -> bool:
        cleaned = (code or "").strip()
        if allow_auto and cleaned == "auto":
            return True
        if cleaned in self._by_code:
            return True
        lowered = cleaned.lower()
        return any(
            k.lower() == lowered or spec.bcp47.lower() == lowered
            for k, spec in self._by_code.items()
        )

    def get_spec(self, code: str) -> _BaseLanguageSpec:
        cleaned = (code or "").strip()
        if cleaned in self._by_code:
            return self._by_code[cleaned]
        lowered = cleaned.lower()
        for key, spec in self._by_code.items():
            if key.lower() == lowered or spec.bcp47.lower() == lowered:
                return spec
        prefix = lowered.split("-")[0]
        if prefix in self._by_code:
            return self._by_code[prefix]
        return self._by_code["en-IN"]

    def sarvam_stt_enabled(self) -> bool:
        return (
            self._settings.speech_stt_provider.strip().lower() == "sarvam"
            and bool(self._settings.sarvam_api_key.strip())
        )

    def sarvam_tts_enabled(self) -> bool:
        return (
            self._settings.speech_tts_provider.strip().lower() == "sarvam"
            and bool(self._settings.sarvam_api_key.strip())
        )

    def edge_neural_tts_enabled(self) -> bool:
        return self._settings.speech_tts_provider.strip().lower() == "edge_neural"

    def active_tts_provider_name(self) -> str:
        val = self._settings.speech_tts_provider.strip().lower()
        if val == "sarvam" and not self.sarvam_tts_enabled():
            return "disabled_missing_key"
        return val

    def allowed_voice_profiles_for_language(self, language_code: str) -> list[VoiceProfileSpec]:
        spec = self.get_spec(language_code)
        if spec.is_english:
            return list(STANDARD_VOICE_PROFILES)
        return [p for p in STANDARD_VOICE_PROFILES if p.accent_group == "INDIAN"]

    def resolve_voice_profile(
        self, language_code: str, requested_profile: str | None
    ) -> tuple[str, bool, str | None]:
        """Resolve one of the 4 profiles safely, auto-switching US -> Indian on Indian languages."""
        spec = self.get_spec(language_code)
        norm_profile = normalise_voice_profile_id(requested_profile)

        if spec.is_english:
            return norm_profile, False, None

        if norm_profile == "US_MALE":
            return (
                "INDIAN_MALE",
                True,
                f"Voice automatically adjusted from US Male to Indian Male for {spec.name_en}.",
            )
        if norm_profile == "US_FEMALE":
            return (
                "INDIAN_FEMALE",
                True,
                f"Voice automatically adjusted from US Female to Indian Female for {spec.name_en}.",
            )
        return norm_profile, False, None

    def get_capability_entry(self, code: str) -> dict:
        spec = self.get_spec(code)
        cloud_sarvam_stt = self.sarvam_stt_enabled() and spec.sarvam_stt
        cloud_sarvam_tts = self.sarvam_tts_enabled() and spec.sarvam_tts
        edge_tts_ready = self.edge_neural_tts_enabled() and bool(spec.edge_voices)
        tts_active = cloud_sarvam_tts or edge_tts_ready
        browser_stt = spec.browser_stt_possible and (self._settings.speech_stt_provider.strip().lower() in {"browser_fallback", "sarvam"})

        allowed_profiles = self.allowed_voice_profiles_for_language(spec.code)
        voice_entries = []
        for prof in STANDARD_VOICE_PROFILES:
            enabled_for_lang = prof in allowed_profiles and (
                (cloud_sarvam_tts and prof.accent_group == "INDIAN")
                or (edge_tts_ready and prof.id in spec.edge_voices)
                or (not tts_active and spec.is_english)
            )
            voice_entries.append({
                "id": prof.id,
                "label": prof.label,
                "accent_group": prof.accent_group,
                "gender": prof.gender,
                "available": prof in allowed_profiles and tts_active,
                "disabled_reason": (
                    None
                    if prof in allowed_profiles and tts_active
                    else (
                        f"Disabled for {spec.name_en}; only Indian Male and Indian Female speak Indian languages."
                        if prof not in allowed_profiles
                        else f"Neural audio for {spec.name_en} awaits cloud provider key."
                    )
                ),
            })
            _ = enabled_for_lang

        if tts_active and spec.interface_status == "FULL":
            support_tier = "FULL_NEURAL_AND_UI"
        elif tts_active or spec.interface_status == "FULL" or browser_stt:
            support_tier = "PARTIALLY_SUPPORTED"
        else:
            support_tier = "SEARCH_AND_TRANSCRIPT_ONLY"

        limitations: list[str] = []
        if not cloud_sarvam_stt:
            if browser_stt:
                limitations.append("Voice search uses browser SpeechRecognition when supported, with instant text search always ready.")
            else:
                limitations.append("Voice search falls back cleanly to multilingual editable text search.")
        if not tts_active:
            limitations.append(
                f"No English fallback will play for {spec.name_en}; configure SARVAM_API_KEY for cloud synthesis or view grounded text script."
            )

        provider_label = "sarvam" if cloud_sarvam_tts else ("edge_neural" if edge_tts_ready else "none")

        return {
            "code": spec.code,
            "ui_code": spec.ui_code,
            "bcp47": spec.bcp47,
            "name_en": spec.name_en,
            "native_name": spec.native_name,
            "is_english": spec.is_english,
            "is_constitutional_indian": spec.is_constitutional_indian,
            "supported_scripts": list(spec.supported_scripts),
            "interface_status": spec.interface_status,
            "stt": {
                "cloud_provider_active": cloud_sarvam_stt,
                "provider": "sarvam" if cloud_sarvam_stt else ("browser_web_speech_fallback" if browser_stt else "none"),
                "browser_fallback_possible": browser_stt,
                "supports_mixed_english": spec.supports_mixed_english_search,
            },
            "tts": {
                "cloud_provider_active": tts_active,
                "provider": provider_label,
                "browser_fallback_possible": spec.is_english,
                "voices": voice_entries,
            },
            "pronunciation_verification_status": spec.pronunciation_status if tts_active else "AWAITING_PROVIDER_SUPPORT",
            "support_tier": support_tier,
            "known_limitations": limitations,
            "notes": spec.notes,
        }

    def export_capabilities_matrix(self) -> dict:
        languages = [self.get_capability_entry(spec.code) for spec in _LANGUAGE_SPECS]
        constitutional_count = sum(1 for spec in _LANGUAGE_SPECS if spec.is_constitutional_indian)
        return {
            "stt_provider_configured": self._settings.speech_stt_provider,
            "tts_provider_configured": self.active_tts_provider_name(),
            "cloud_speech_active": self.sarvam_tts_enabled() or self.edge_neural_tts_enabled(),
            "standard_voice_profiles": [asdict(v) for v in STANDARD_VOICE_PROFILES],
            "total_languages": len(languages),
            "constitutional_indian_languages_count": constitutional_count,
            "auto_detect_supported": True,
            "languages": languages,
        }
