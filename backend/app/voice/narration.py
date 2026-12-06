"""DishNarrationService: Builds warm, natural, accurate food and beverage narration
scripts strictly from persisted database `MenuItem` records, structured food knowledge,
and active customer variant selections across English and Indian languages.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from ..catalog_knowledge import get_dish_knowledge, get_variant_knowledge
from ..models import MenuItem
from .registry import LanguageCapabilityRegistry
from .translator import localize_verified_description, translate_term

_BEVERAGE_SLUGS = frozenset({
    "tea", "coffee", "lemon-tea", "boost-horlicks",
    "fresh-lime-soda-sweet-salt", "masala-lemonade-shikanji",
    "classic-virgin-mojito", "blue-lagoon-mojito", "watermelon-mint-mojito",
    "green-apple-cooler", "peach-iced-tea", "lemon-iced-tea",
    "sweet-mango-lassi", "masala-chaas-buttermilk", "cold-coffee-with-ice-cream",
    "oreo-belgian-chocolate-shake", "fresh-seasonal-fruit-juice", "soft-drinks-mineral-water",
})

_SPICE_LABELS: dict[str, dict[int, str]] = {
    "en": {1: "mild", 2: "mild-medium", 3: "medium spice", 4: "spicy", 5: "spicy hot"},
    "hi": {1: "हल्का मसालेदार", 2: "हल्का-मध्यम तीखा", 3: "मध्यम तीखा", 4: "काफी तीखा", 5: "अत्यधिक तीखा"},
    "kn": {1: "ಸೌಮ್ಯ ಖಾರ", 2: "ಸೌಮ್ಯ-ಮಧ್ಯಮ ಖಾರ", 3: "ಮಧ್ಯಮ ಖಾರ", 4: "ಹೆಚ್ಚು ಖಾರ", 5: "ಅತಿ ಖಾರ"},
    "ta": {1: "மிதமான காரம்", 2: "மித-நடுத்தர காரம்", 3: "நடுத்தர காரம்", 4: "அதிக காரம்", 5: "மிக அதிக காரம்"},
    "te": {1: "తేలికపాటి కారం", 2: "తేలిక-మధ్యస్థ కారం", 3: "మధ్యస్థ కారం", 4: "ఎక్కువ కారం", 5: "చాలా కారం"},
    "ml": {1: "മിതമായ എരിവ്", 2: "ലഘു എരിവ്", 3: "ഇടത്തരം എരിവ്", 4: "കൂടുതൽ എരിവ്", 5: "അതികഠിനമായ എരിവ്"},
    "mr": {1: "सौम्य तिखट", 2: "सौम्य-मध्यम तिखट", 3: "मध्यम तिखट", 4: "खूप तिखट", 5: "अतिशय तिखट"},
    "bn": {1: "হালকা ঝাল", 2: "হালকা-মাঝারি ঝাল", 3: "মাঝারি ঝাল", 4: "বেশি ঝাল", 5: "অতিরিক্ত ঝাল"},
    "gu": {1: "હળવું તીખું", 2: "હળવું-મધ્યમ તીખું", 3: "મધ્યમ તીખું", 4: "વધુ તીખું", 5: "ખૂબ તીખું"},
    "ur": {1: "ہلکا مسالے دار", 2: "ہلکا درمیانہ مسالہ", 3: "درمیانہ مسالہ", 4: "زیادہ تیکھا", 5: "بہت تیکھا"},
    "pa": {1: "ਹਲਕਾ ਤਿੱਖਾ", 2: "ਹਲਕਾ ਦਰਮਿਆਨਾ ਤਿੱਖਾ", 3: "ਦਰਮਿਆਨਾ ਤਿੱਖਾ", 4: "ਜ਼ਿਆਦਾ ਤਿੱਖਾ", 5: "ਬਹੁਤ ਤਿੱਖਾ"},
    "or": {1: "ସାମାନ୍ୟ ରାଗ", 2: "ସାମାନ୍ୟ-ମଧ୍ୟମ ରାଗ", 3: "ମଧ୍ୟମ ରାଗ", 4: "ଅଧିକ ରାଗ", 5: "ଅତ୍ୟଧିକ ରାଗ"},
    "ne": {1: "हल्का पिरो", 2: "हल्का मध्यम पिरो", 3: "मध्यम पिरो", 4: "धेरै पिरो", 5: "अति पिरो"},
}

_FOOD_FRAMING: dict[str, dict[str, str]] = {
    "en": {"VEG": "vegetarian dish", "NON_VEG": "non-vegetarian dish"},
    "hi": {"VEG": "शाकाहारी व्यंजन है", "NON_VEG": "मांसाहारी व्यंजन है"},
    "kn": {"VEG": "ಸಸ್ಯಾಹಾರಿ ಖಾದ್ಯವಾಗಿದೆ", "NON_VEG": "ಮಾಂಸಾಹಾರಿ ಖಾದ್ಯವಾಗಿದೆ"},
    "ta": {"VEG": "சைவ உணவாகும்", "NON_VEG": "அசைவ உணவாகும்"},
    "te": {"VEG": "శాకాహార వంటకం", "NON_VEG": "మాంసాహార వంటకం"},
    "ml": {"VEG": "സസ്യാഹാര വിഭവമാണ്", "NON_VEG": "മാംസാഹാര വിഭവമാണ്"},
    "mr": {"VEG": "शाकाहारी पदार्थ आहे", "NON_VEG": "मांसाहारी पदार्थ आहे"},
    "bn": {"VEG": "নিরামিষ পদ", "NON_VEG": "আমিষ পদ"},
    "gu": {"VEG": "શાકાહારી વાનગી છે", "NON_VEG": "માંસાહારી વાનગી છે"},
    "ur": {"VEG": "سبزی خور کھانا ہے", "NON_VEG": "نان ویج کھانا ہے"},
    "pa": {"VEG": "ਸ਼ਾਕਾਹਾਰੀ ਪਕਵਾਨ ਹੈ", "NON_VEG": "ਮਾਸਾਹਾਰੀ ਪਕਵਾਨ ਹੈ"},
    "or": {"VEG": "ଶାକାହାରୀ ବ୍ୟଞ୍ଜନ", "NON_VEG": "ଆମିଷ ବ୍ୟଞ୍ଜନ"},
    "ne": {"VEG": "शाकाहारी परिकार हो", "NON_VEG": "मांसाहारी परिकार हो"},
}

_PHRASE_TEMPLATES: dict[str, dict[str, str]] = {
    "en": {
        "key_items": "Prepared with {items}.",
        "allergens": "Contains allergens: {allergens}; confirm dietary needs with staff.",
        "confirm_recipe": "Ask our staff to confirm recipe additions or allergies.",
        "price": "Priced at {rupees} rupees.",
        "option_price": "{variant} option is priced at {rupees} rupees.",
        "variants": "Options available: {variants}.",
        "unavailable": "Please note, this item is currently unavailable.",
    },
    "hi": {
        "key_items": "इसमें मुख्य रूप से {items} शामिल हैं।",
        "allergens": "एलर्जी जानकारी: इसमें {allergens} हैं; विशेष आहार हेतु स्टाफ से पूछें।",
        "confirm_recipe": "कृपया अतिरिक्त सामग्री या एलर्जी की जानकारी स्टाफ से कन्फर्म करें।",
        "price": "कीमत {rupees} रुपये है।",
        "option_price": "{variant} विकल्प की कीमत {rupees} रुपये है।",
        "variants": "उपलब्ध विकल्प: {variants}।",
        "unavailable": "कृपया ध्यान दें, यह आइटम अभी उपलब्ध नहीं है।",
    },
    "kn": {
        "key_items": "ಇದರಲ್ಲಿ ಮುಖ್ಯವಾಗಿ {items} ಬಳಸಲಾಗಿದೆ.",
        "allergens": "ಅಲರ್ಜಿ ಮಾಹಿತಿ: ಇದರಲ್ಲಿ {allergens} ಇವೆ; ಹೆಚ್ಚುವರಿ ಮಾಹಿತಿಗೆ ಸಿಬ್ಬಂದಿಯನ್ನು ಕೇಳಿ.",
        "confirm_recipe": "ದಯವಿಟ್ಟು ಹೆಚ್ಚುವರಿ ಪದಾರ್ಥಗಳು ಅಥವಾ ಅಲರ್ಜಿ ಮಾಹಿತಿಯನ್ನು ಸಿಬ್ಬಂದಿಯೊಂದಿಗೆ ಖಚಿತಪಡಿಸಿಕೊಳ್ಳಿ.",
        "price": "ಬೆಲೆ {rupees} ರೂಪಾಯಿ.",
        "option_price": "{variant} ಆಯ್ಕೆಯ ಬೆಲೆ {rupees} ರೂಪಾಯಿ.",
        "variants": "ಲಭ್ಯವಿರುವ ಆಯ್ಕೆಗಳು: {variants}.",
        "unavailable": "ದಯವಿಟ್ಟು ಗಮನಿಸಿ, ಇದು ಪ್ರಸ್ತುತ ಲಭ್ಯವಿಲ್ಲ.",
    },
    "ta": {
        "key_items": "இதில் முக்கியமாக {items} உள்ளன.",
        "allergens": "ஒவ்வாமை தகவல்: இதில் {allergens} உள்ளன; பணியாளர்களிடம் உறுதிப்படுத்தவும்.",
        "confirm_recipe": "கூடுதல் பொருட்கள் மற்றும் ஒவ்வாமை குறித்து பணியாளர்களிடம் கேட்கவும்.",
        "price": "விலை {rupees} ரூபாய்.",
        "option_price": "{variant} விலை {rupees} ரூபாய்.",
        "variants": "கிடைக்கும் வகைகள்: {variants}.",
        "unavailable": "தற்போது இது கிடைக்கவில்லை.",
    },
    "te": {
        "key_items": "ఇందులో ప్రధానంగా {items} ఉంటాయి.",
        "allergens": "అలర్జీ సమాచారం: ఇందులో {allergens} ఉన్నాయి; సిబ్బందిని అడిగి నిర్ధారించుకోండి.",
        "confirm_recipe": "అదనపు పదార్థాలు లేదా అలర్జీ వివరాలను సిబ్బందితో నిర్ధారించుకోండి.",
        "price": "ధర {rupees} రూపాయలు.",
        "option_price": "{variant} ఎంపిక ధర {rupees} రూపాయలు.",
        "variants": "అందుబాటులో ఉన్న ఎంపికలు: {variants}.",
        "unavailable": "ప్రస్తుతం ఇది అందుబాటులో లేదు.",
    },
    "ml": {
        "key_items": "ഇതിൽ {items} അടങ്ങിയിട്ടുണ്ട്.",
        "allergens": "അലർജി വിവരം: ഇതിൽ {allergens} ഉണ്ട്.",
        "confirm_recipe": "ചേരുവകളെക്കുറിച്ചുള്ള കൂടുതൽ വിവരങ്ങൾക്ക് ജീവനക്കാരോട് ചോദിക്കുക.",
        "price": "വില {rupees} രൂപയാണ്.",
        "option_price": "{variant} വില {rupees} രൂപയാണ്.",
        "variants": "ലഭ്യമായവ: {variants}.",
        "unavailable": "ഇത് ഇപ്പോൾ ലഭ്യമല്ല.",
    },
    "mr": {
        "key_items": "यामध्ये {items} आहेत.",
        "allergens": "अॅलर्जी माहिती: यामध्ये {allergens} आहेत.",
        "confirm_recipe": "रेसिपी आणि अॅलर्जीबद्दल कर्मचाऱ्यांकडून खात्री करा.",
        "price": "किंमत {rupees} रुपये आहे.",
        "option_price": "{variant} पर्यायाची किंमत {rupees} रुपये आहे.",
        "variants": "उपलब्ध पर्याय: {variants}.",
        "unavailable": "हा पदार्थ सध्या उपलब्ध नाही.",
    },
    "bn": {
        "key_items": "এতে মূলত {items} রয়েছে।",
        "allergens": "অ্যালার্জি তথ্য: এতে {allergens} আছে।",
        "confirm_recipe": "অতিরিক্ত উপাদান সম্পর্কে কর্মীদের কাছ থেকে জেনে নিন।",
        "price": "দাম {rupees} টাকা।",
        "option_price": "{variant} বিকল্পের দাম {rupees} টাকা।",
        "variants": "উপলব্ধ বিকল্প: {variants}।",
        "unavailable": "এটি বর্তমানে উপলব্ধ নয়।",
    },
    "gu": {
        "key_items": "તેમાં {items} છે.",
        "allergens": "એલર્જી માહિતી: તેમાં {allergens} છે.",
        "confirm_recipe": "વધુ વિગતો માટે સ્ટાફ સાથે પુષ્ટિ કરો.",
        "price": "કિંમત {rupees} રૂપિયા છે.",
        "option_price": "{variant} વિકલ્પની કિંમત {rupees} રૂપિયા છે.",
        "variants": "ઉપલબ્ध વિકલ્પો: {variants}.",
        "unavailable": "હાલમાં ઉપલબ્ધ નથી.",
    },
    "ur": {
        "key_items": "اس میں بنیادی طور پر {items} شامل ہیں۔",
        "allergens": "الرجی معلومات: اس میں {allergens} شامل ہیں۔",
        "confirm_recipe": "مزید اجزاء کے لیے براہ کرم عملے سے تصدیق کریں۔",
        "price": "قیمت {rupees} روپے ہے۔",
        "option_price": "{variant} کی قیمت {rupees} روپے ہے۔",
        "variants": "دستیاب انتخاب: {variants}۔",
        "unavailable": "فی الحال دستیاب نہیں ہے۔",
    },
    "pa": {
        "key_items": "ਇਸ ਵਿੱਚ {items} ਸ਼ਾਮਲ ਹਨ।",
        "allergens": "ਐਲਰਜੀ ਜਾਣਕਾਰੀ: ਇਸ ਵਿੱਚ {allergens} ਹਨ।",
        "confirm_recipe": "ਕਿਰਪਾ ਕਰਕੇ ਸਟਾਫ਼ ਤੋਂ ਪੁਸ਼ਟੀ ਕਰੋ।",
        "price": "ਕੀਮਤ {rupees} ਰੁਪਏ ਹੈ।",
        "option_price": "{variant} ਦੀ ਕੀਮਤ {rupees} ਰੁਪਏ ਹੈ।",
        "variants": "ਉਪਲਬਧ ਵਿਕਲਪ: {variants}।",
        "unavailable": "ਇਹ ਫਿਲਹਾਲ ਉਪਲਬਧ ਨਹੀਂ ਹੈ।",
    },
    "or": {
        "key_items": "ଏଥିରେ {items} ଅଛି।",
        "allergens": "ଆଲର୍ଜି ସୂଚନା: ଏଥିରେ {allergens} ଅଛି।",
        "confirm_recipe": "ଦୟାକରି ଷ୍ଟାଫ୍‌ଙ୍କଠାରୁ ନିଶ୍ଚିତ କରନ୍ତୁ।",
        "price": "ମୂଲ୍ୟ {rupees} ଟଙ୍କା।",
        "option_price": "{variant} ମୂଲ୍ୟ {rupees} ଟଙ୍କା।",
        "variants": "ଉପଲବ୍ଧ ବିକଳ୍ପ: {variants}।",
        "unavailable": "ଏହା ବର୍ତ୍ତମାନ ଉପଲବ୍ଧ ନାହିଁ।",
    },
    "ne": {
        "key_items": "यसमा {items} समावेश छन्।",
        "allergens": "एलर्जी जानकारी: यसमा {allergens} छन्।",
        "confirm_recipe": "थप जानकारीको लागि कृपया कर्मचारीसँग सोध्नुहोस्।",
        "price": "मूल्य {rupees} रुपैयाँ छ।",
        "option_price": "{variant} विकल्पको मूल्य {rupees} रुपैयाँ छ।",
        "variants": "उपलब्ध विकल्पहरू: {variants}।",
        "unavailable": "यो हाल उपलब्ध छैन।",
    },
}


def _parse_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x).strip() for x in parsed if str(x).strip()]
    except Exception:
        pass
    return []


def _format_rupees(paise: int) -> str:
    if paise % 100 == 0:
        return str(paise // 100)
    return f"{paise / 100:.2f}"


def _end_punct(lang_key: str) -> str:
    return "।" if lang_key in {"hi", "or", "pa", "bn", "ur"} else "."


@dataclass(frozen=True)
class NarrationScript:
    restaurant_id: int
    menu_item_id: int
    language_code: str
    language_name: str
    bcp47: str
    voice_profile: str
    voice_auto_switched: bool
    voice_switch_notice: str | None
    transcript: str
    uses_fallback_framing: bool
    fallback_reason: str | None
    content_hash: str
    variant_id: int | None = None
    variant_label: str = ""


class DishNarrationService:
    """Composes concise, natural, grounded multilingual dish & beverage narration scripts."""

    def __init__(self, registry: LanguageCapabilityRegistry | None = None) -> None:
        self.registry = registry or LanguageCapabilityRegistry()
        self._script_cache: dict[tuple, NarrationScript] = {}

    def invalidate_dish(self, menu_item_id: int) -> None:
        stale = [k for k in self._script_cache if k[1] == menu_item_id]
        for k in stale:
            self._script_cache.pop(k, None)

    def build_narration(
        self,
        item: MenuItem,
        requested_lang: str,
        requested_voice_profile: str = "INDIAN_FEMALE",
        variant_id: int | None = None,
    ) -> NarrationScript:
        spec = self.registry.get_spec(requested_lang)
        resolved_profile, was_switched, switch_notice = self.registry.resolve_voice_profile(
            spec.code, requested_voice_profile
        )

        variants = sorted(
            [v for v in (item.variants or [])],
            key=lambda v: v.display_order,
        )
        active_variant = None
        if variant_id is not None:
            active_variant = next((v for v in variants if v.id == variant_id), None)

        variants_sig = tuple(
            (v.id, v.label, v.price_paise, v.is_available, v.display_order)
            for v in variants
        )
        desc_version = int(getattr(item, "description_version", 1) or 1)
        cache_key = (
            item.restaurant_id,
            item.id,
            active_variant.id if active_variant else None,
            desc_version,
            item.name,
            item.description,
            item.chef_description,
            item.food_type,
            item.price_paise,
            item.spice_level,
            item.spice_profile,
            item.ingredients,
            bool(item.ingredients_verified),
            item.allergens,
            getattr(item, "preparation_method", ""),
            getattr(item, "speciality", ""),
            getattr(item, "accompaniments", "[]"),
            getattr(item, "serving_information", ""),
            getattr(item, "nutrition_information", ""),
            item.availability_status,
            bool(item.is_available),
            variants_sig,
            spec.code,
            resolved_profile,
        )
        cached = self._script_cache.get(cache_key)
        if cached is not None:
            return NarrationScript(
                restaurant_id=cached.restaurant_id,
                menu_item_id=cached.menu_item_id,
                language_code=cached.language_code,
                language_name=cached.language_name,
                bcp47=cached.bcp47,
                voice_profile=resolved_profile,
                voice_auto_switched=was_switched,
                voice_switch_notice=switch_notice,
                transcript=cached.transcript,
                uses_fallback_framing=cached.uses_fallback_framing,
                fallback_reason=cached.fallback_reason,
                content_hash=cached.content_hash,
                variant_id=cached.variant_id,
                variant_label=cached.variant_label,
            )

        lang_key = spec.code.split("-")[0]
        if lang_key not in _PHRASE_TEMPLATES:
            lang_key = "en"
            uses_fallback_framing = not spec.is_english
            fallback_reason = (
                f"Natural spoken translations for {spec.name_en} are not yet enabled; "
                "showing verified details in clear English framing."
                if uses_fallback_framing
                else None
            )
        else:
            uses_fallback_framing = False
            fallback_reason = None

        templates = _PHRASE_TEMPLATES[lang_key]
        food_frame_map = _FOOD_FRAMING[lang_key]
        spice_map = _SPICE_LABELS[lang_key]
        end_mark = _end_punct(lang_key)

        slug = item.slug or ""
        base_knowledge = get_dish_knowledge(slug)
        var_knowledge = (
            get_variant_knowledge(slug, active_variant.label)
            if active_variant is not None
            else None
        )

        # Determine true item category kind: NEVER describe beverages as "a vegetarian dish"
        is_beverage = (
            (var_knowledge.item_kind == "BEVERAGE" if var_knowledge else False)
            or (base_knowledge.kind == "BEVERAGE" if base_knowledge else False)
            or (slug in _BEVERAGE_SLUGS)
        )

        parts: list[str] = []

        # 1. Opening identification + natural summary of what it is & tastes like
        title_name = (
            f"{item.name} ({translate_term(active_variant.label, lang_key)})"
            if active_variant
            else item.name
        )
        source_summary = var_knowledge.summary if var_knowledge else item.description
        localized_summary = localize_verified_description(source_summary, lang_key)

        if is_beverage:
            if localized_summary:
                if localized_summary.endswith((".", "।", "!", "?")):
                    parts.append(f"{title_name}. {localized_summary}")
                else:
                    parts.append(f"{title_name}. {localized_summary}{end_mark}")
            else:
                parts.append(f"{title_name}{end_mark}")
        else:
            diet_word = food_frame_map.get(item.food_type, "")
            if localized_summary and diet_word:
                if lang_key == "en":
                    clean_sum = localized_summary.rstrip(".!?")
                    clean_low = clean_sum[0].lower() + clean_sum[1:] if len(clean_sum) > 1 else clean_sum
                    parts.append(f"{title_name} is a {diet_word}: {clean_low}.")
                else:
                    parts.append(f"{title_name} ({diet_word.rstrip('.')}). {localized_summary}")
            elif localized_summary:
                parts.append(f"{title_name}. {localized_summary}")
            elif diet_word:
                parts.append(f"{title_name} — {diet_word}{end_mark}")
            else:
                parts.append(f"{title_name}{end_mark}")

        # 2. Chef note (English only so Indic speech isn't mixed with raw English)
        if lang_key == "en":
            chef_note = (item.chef_description or "").strip()
            if chef_note:
                parts.append(chef_note if chef_note.endswith((".", "!", "?")) else f"{chef_note}.")

        # 3. Verified ingredients or concise recipe confirmation prompt
        raw_ings = list(var_knowledge.ingredients) if var_knowledge else _parse_list(item.ingredients)
        if item.ingredients_verified and raw_ings:
            localized_ings = [translate_term(ing, lang_key) for ing in raw_ings[:5]]
            parts.append(templates["key_items"].format(items=", ".join(localized_ings)))
        elif not item.ingredients_verified:
            # Grounded, honest notice instead of guessing milk/sugar/oil additions
            parts.append(templates["confirm_recipe"])

        # 4. Verified spice rating ONLY when recorded
        if item.spice_level is not None and item.spice_level in spice_map and not is_beverage:
            spice_word = spice_map[item.spice_level]
            if lang_key == "en":
                parts.append(f"Prepared at {spice_word} heat.")
            elif lang_key == "hi":
                parts.append(f"यह स्वाद में {spice_word} है।")
            elif lang_key == "kn":
                parts.append(f"ರುಚಿಯಲ್ಲಿ ಇದು {spice_word} ಆಗಿದೆ.")
            elif lang_key == "ta":
                parts.append(f"சுவையில் இது {spice_word}.")
            elif lang_key == "te":
                parts.append(f"రుచిలో ఇది {spice_word}.")
            else:
                parts.append(f"{spice_word}{end_mark}")

        # 5. Confirmed allergens ONLY when verified and recorded on dish/variant
        raw_allergens = list(var_knowledge.allergens) if var_knowledge else _parse_list(item.allergens)
        if item.ingredients_verified and raw_allergens:
            localized_all = [translate_term(al, lang_key) for al in raw_allergens]
            parts.append(templates["allergens"].format(allergens=", ".join(localized_all)))

        # 6. Current Price / Selected Variant Price
        avail_variants = [v for v in variants if v.is_available and v.price_paise is not None]
        if active_variant is not None:
            v_price = active_variant.price_paise if active_variant.price_paise is not None else item.price_paise
            if v_price is not None:
                parts.append(
                    templates["option_price"].format(
                        variant=translate_term(active_variant.label, lang_key),
                        rupees=_format_rupees(v_price),
                    )
                )
        elif avail_variants:
            var_text = ", ".join(
                f"{translate_term(v.label, lang_key)} {_format_rupees(v.price_paise)}"
                for v in avail_variants
            )
            parts.append(templates["variants"].format(variants=var_text))
        elif item.price_paise is not None:
            parts.append(templates["price"].format(rupees=_format_rupees(item.price_paise)))

        # 7. Availability check
        var_unavailable = bool(active_variant and not active_variant.is_available)
        if not item.is_available or item.availability_status != "AVAILABLE" or var_unavailable:
            parts.append(templates["unavailable"])

        transcript = " ".join(p.strip() for p in parts if p and p.strip())

        content_payload = {
            "restaurant_id": item.restaurant_id,
            "id": item.id,
            "variant_id": active_variant.id if active_variant else None,
            "variant_label": active_variant.label if active_variant else "",
            "description_version": desc_version,
            "name": item.name,
            "description": item.description,
            "chef_description": item.chef_description,
            "food_type": item.food_type,
            "price_paise": item.price_paise,
            "spice_level": item.spice_level,
            "spice_profile": item.spice_profile,
            "ingredients": raw_ings,
            "ingredients_verified": bool(item.ingredients_verified),
            "allergens": raw_allergens,
            "variants": variants_sig,
            "availability": item.availability_status,
            "is_available": bool(item.is_available),
            "lang": spec.code,
            "voice_profile": resolved_profile,
            "transcript": transcript,
        }
        content_hash = hashlib.sha256(
            json.dumps(content_payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()

        script = NarrationScript(
            restaurant_id=item.restaurant_id,
            menu_item_id=item.id,
            language_code=spec.code,
            language_name=spec.name_en,
            bcp47=spec.bcp47,
            voice_profile=resolved_profile,
            voice_auto_switched=was_switched,
            voice_switch_notice=switch_notice,
            transcript=transcript,
            uses_fallback_framing=uses_fallback_framing,
            fallback_reason=fallback_reason,
            content_hash=content_hash,
            variant_id=active_variant.id if active_variant else None,
            variant_label=active_variant.label if active_variant else "",
        )
        if len(self._script_cache) > 3000:
            self._script_cache.clear()
        self._script_cache[cache_key] = script
        return script
