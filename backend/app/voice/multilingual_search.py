"""MultilingualSearchService: Real database menu search supporting Indian scripts,
transliterations, phonetic variants, culinary aliases, and code-mixed speech.

Always searches persisted `MenuItem` records scoped to the restaurant and
never invents dishes when no record matches.
"""
from __future__ import annotations

import json
import re
import unicodedata

from sqlalchemy.orm import Session, selectinload

from ..meal_periods import parse_meal_periods_json, resolve_menu_window
from ..models import MenuCategory, MenuItem, Restaurant

_PUNCT_RE = re.compile(r"[^\w\s\u0900-\u0DFF\u0600-\u06FF\u1C50-\u1C7F\uABC0-\uABFF]+", re.UNICODE)

# Spoken conversational filler words stripped from code-mixed voice transcripts
_FILLER_TOKENS: set[str] = {
    "i", "want", "please", "give", "me", "show", "find", "search", "for", "order",
    "would", "like", "have", "get", "some", "one", "two", "plate", "plates", "dish",
    "food", "menu", "something", "spicy", "nanage", "nanu", "beku", "kodi", "torsi",
    "ನನಗೆ", "ಬೇಕು", "ಕೊಡಿ", "ತೋರಿಸಿ", "ಆರ್ಡರ್", "ಒಂದು",
    "mujhe", "chahiye", "dikhao", "do", "dena", "batao", "laao", "ek", "khana",
    "मुझे", "चाहिए", "दिखाओ", "बताओ", "दो", "देना", "एक",
    "enakku", "venum", "kudu", "kaatu", "எனக்கு", "வேண்டும்", "காட்டு", "கொடு",
    "naaku", "kaavali", "ivvandi", "నాకు", "కావాలి", "ఇవ్వండి",
    "enikku", "venam", "tharu", "എനിക്ക്", "വേണം",
    "malai", "ahe", "hava", "मला", "पाहिजे", "दया",
    "amake", "chai", "daw", "আমাকে", "চাই", "দাও",
    "mane", "joiye", "મને", "જોઈએ",
    "mainu", "chahida", "ਮੈਨੂੰ", "ਚਾਹੀਦਾ",
    "mote", "darkar", "ମୋତେ", "ଦରକାର",
}

# Canonical token normalization for Indian transliteration & regional culinary synonyms
_PHONETIC_EQUIVALENTS: tuple[tuple[str, str], ...] = (
    ("biriyani", "biryani"),
    ("briyani", "biryani"),
    ("birani", "biryani"),
    ("biryani", "biryani"),
    ("dosai", "dosa"),
    ("dhosa", "dosa"),
    ("dhose", "dosa"),
    ("dose", "dosa"),
    ("masale", "masala"),
    ("masalaa", "masala"),
    ("wada", "vada"),
    ("vadai", "vada"),
    ("vade", "vada"),
    ("iddli", "idli"),
    ("idly", "idli"),
    ("itali", "idli"),
    ("sambhar", "sambar"),
    ("saambar", "sambar"),
    ("panir", "paneer"),
    ("ponir", "paneer"),
    ("parota", "paratha"),
    ("parotta", "paratha"),
    ("parotha", "paratha"),
    ("paratha", "paratha"),
    ("makkhan", "butter"),
    ("makhan", "butter"),
    ("benne", "butter"),
    ("vennai", "butter"),
    ("chai", "tea"),
    ("chaha", "tea"),
    ("chaya", "tea"),
    ("chay", "tea"),
    ("kaapi", "coffee"),
    ("kapi", "coffee"),
    ("kofi", "coffee"),
    ("chhash", "chaas"),
    ("chhaas", "chaas"),
    ("buttermilk", "chaas"),
    ("majjige", "chaas"),
    ("mor", "chaas"),
    ("lassy", "lassi"),
    ("paani", "pani"),
    ("neeru", "water"),
    ("tanni", "water"),
    ("jalam", "water"),
    ("jol", "water"),
    ("chawal", "rice"),
    ("bhat", "rice"),
    ("bhaat", "rice"),
    ("anna", "rice"),
    ("sadham", "rice"),
    ("murgi", "chicken"),
    ("koli", "chicken"),
    ("kozhi", "chicken"),
    ("kodi", "chicken"),
    ("gosht", "mutton"),
    ("aadu", "mutton"),
    ("mamsam", "mutton"),
    ("machli", "fish"),
    ("machh", "fish"),
    ("meenu", "fish"),
    ("meen", "fish"),
    ("jhinga", "prawn"),
    ("chemmeen", "prawn"),
    ("erall", "prawn"),
    ("anda", "egg"),
    ("motte", "egg"),
    ("muttai", "egg"),
    ("guddu", "egg"),
    ("dim", "egg"),
    ("aalu", "aloo"),
    ("batata", "aloo"),
    ("urulai", "aloo"),
    ("gobhi", "gobi"),
    ("kaaju", "kaju"),
    ("khichdi", "bath"),
    ("uppittu", "upma"),
    ("uppumaavu", "upma"),
    ("avalakki", "poha"),
    ("kanda", "onion"),
    ("pyaaz", "onion"),
    ("ullagadda", "onion"),
    ("kesari", "kesaribath"),
    ("shira", "kesaribath"),
    ("sheera", "kesaribath"),
    ("jamoon", "gulab jamun"),
    ("khaali", "khali"),
    ("nimbu", "lime"),
    ("limbu", "lime"),
    ("shikanji", "lemonade"),
)

# Multi-script Indic culinary keyword map -> English search tokens matching catalogue slugs/names
_INDIC_TO_EN_TERMS: dict[str, str] = {
    # Kannada
    "ಮಸಾಲೆ ದೋಸೆ": "masala dosa",
    "ಮಸಾಲ ದೋಸೆ": "masala dosa",
    "ದೋಸೆ": "dosa",
    "ಬೆಣ್ಣೆ ದೋಸೆ": "benne dose",
    "ದಾವಣಗೆರೆ ಬೆಣ್ಣೆ ದೋಸೆ": "davanagere benne dose",
    "ಸೆಟ್ ದೋಸೆ": "set dosa",
    "ಖಾಲಿ ದೋಸೆ": "khali dosa",
    "ಇಡ್ಲಿ": "idli",
    "ಇಡ್ಲಿ ಸಾಂಬಾರ್": "idli sambar",
    "ವಡೆ": "vada",
    "ಉಪ್ಪಿಟ್ಟು": "upma",
    "ಕೇಸರಿಬಾತ್": "kesaribath",
    "ಚೌ ಚೌ ಬಾತ್": "chow chow bath",
    "ಪಲಾವ್": "pulav rice bath",
    "ಪೋಹಾ": "kanda poha",
    "ಆಲೂ ಪರೋಟ": "aloo paratha",
    "ಪನೀರ್": "paneer",
    "ಪನೀರ್ ಬಟರ್ ಮಸಾಲ": "paneer butter masala",
    "ಪನೀರ್ ಟಿಕ್ಕಾ": "paneer tikka",
    "ಬಟರ್ ಚಿಕನ್": "butter chicken",
    "ಚಿಕನ್ ಬಿರಿಯಾನಿ": "chicken dum biryani",
    "ಬಿರಿಯಾನಿ": "biryani",
    "ಮಟನ್ ಬಿರಿಯಾನಿ": "mutton dum biryani",
    "ಮೊಟ್ಟೆ ಬಿರಿಯಾನಿ": "egg biryani",
    "ಚಹಾ": "tea",
    "ಟೀ": "tea",
    "ಕಾಫಿ": "coffee",
    "ನಿಂಬೆ ಚಹಾ": "lemon tea",
    "ಗುಲಾಬ್ ಜಾಮೂನ್": "gulab jamun",
    "ರಸಮಲೈ": "rasmalai",
    "ಮಜ್ಜಿಗೆ": "chaas buttermilk",
    "ಲಸ್ಸಿ": "lassi",
    "ತಾಲಿ": "thali",
    "ಬಟರ್ ನಾನ್": "butter naan",
    "ರೋಟಿ": "roti",
    "ಸಮೋಸಾ": "samosa",
    "ಪಾನಿ ಪುರಿ": "pani puri",
    "ಗೋಬಿ ಮಂಚೂರಿಯನ್": "gobi manchurian",
    "ನೀರು": "mineral water",
    # Hindi / Marathi / Nepali / Devanagari languages
    "मसाला डोसा": "masala dosa",
    "डोसा": "dosa",
    "इडली": "idli",
    "इडली सांभर": "idli sambar",
    "वड़ा": "vada",
    "वड़ा पाव": "vada pav",
    "पाव भाजी": "pav bhaji",
    "पोहा": "kanda poha",
    "कांदा पोहा": "kanda poha",
    "उपमा": "upma",
    "आलू पराठा": "aloo paratha",
    "पनीर": "paneer",
    "पनीर बटर मसाला": "paneer butter masala",
    "पनीर टिक्का": "paneer tikka",
    "बटर चिकन": "butter chicken",
    "चिकन बिरयानी": "chicken dum biryani",
    "बिरयानी": "biryani",
    "मटन बिरयानी": "mutton dum biryani",
    "तंदूरी चिकन": "tandoori chicken",
    "बटर नान": "butter naan",
    "गार्लिक नान": "garlic naan",
    "रोटी": "roti",
    "थाली": "thali",
    "समोसा": "samosa",
    "पानी पूरी": "pani puri",
    "दही पूरी": "dahi puri",
    "चाय": "tea",
    "कॉफी": "coffee",
    "लस्सी": "lassi",
    "छाछ": "chaas",
    "गुलाब जामुन": "gulab jamun",
    "रसमलाई": "rasmalai",
    "गाजर का हलवा": "gajar ka halwa",
    "कुल्फी": "kulfi",
    "पानी": "mineral water",
    # Tamil
    "மசாலா தோசை": "masala dosa",
    "தோசை": "dosa",
    "இட்லி": "idli",
    "வடை": "vada",
    "பூரி": "puri",
    "பிரியாணி": "biryani",
    "சிக்கன் பிரியாணி": "chicken dum biryani",
    "பட்டர் சிக்கன்": "butter chicken",
    "பன்னீர்": "paneer",
    "பன்னீர் பட்டர் மசாலா": "paneer butter masala",
    "டீ": "tea",
    "தேநீர்": "tea",
    "காபி": "coffee",
    "குலாப் ஜாமுன்": "gulab jamun",
    "மோர்": "chaas",
    "தண்ணீர்": "mineral water",
    # Telugu
    "మసాలా దోస": "masala dosa",
    "దోస": "dosa",
    "ఇడ్లీ": "idli",
    "వడ": "vada",
    "ఉప్మా": "upma",
    "బిర్యానీ": "biryani",
    "చికెన్ బిర్యానీ": "chicken dum biryani",
    "మటన్ బిర్యానీ": "mutton dum biryani",
    "పనీర్": "paneer",
    "పనీర్ బటర్ మసాలా": "paneer butter masala",
    "బటర్ చికెన్": "butter chicken",
    "టీ": "tea",
    "కాఫీ": "coffee",
    "గులాబ్ జామూన్": "gulab jamun",
    "మజ్జిగ": "chaas",
    "నీళ్లు": "mineral water",
    # Malayalam
    "മസാല ദോശ": "masala dosa",
    "ദോശ": "dosa",
    "ഇഡ്ഡലി": "idli",
    "വട": "vada",
    "ബിരിയാണി": "biryani",
    "ചിക്കൻ ബിരിയാണി": "chicken dum biryani",
    "പനീർ": "paneer",
    "ബട്ടർ ചിക്കൻ": "butter chicken",
    "ചായ": "tea",
    "കാപ്പി": "coffee",
    "ഗുലാബ് ജാമുൻ": "gulab jamun",
    # Bengali & Assamese
    "মসলা ধোসা": "masala dosa",
    "ধোসা": "dosa",
    "ইডলি": "idli",
    "বিরিয়ানি": "biryani",
    "চিকেন বিরিয়ানি": "chicken dum biryani",
    "পনির": "paneer",
    "পনির বাটার মসালা": "paneer butter masala",
    "বাটার চিকেন": "butter chicken",
    "চা": "tea",
    "কফি": "coffee",
    "গুলাব জামুন": "gulab jamun",
    "রসমালাই": "rasmalai",
    "লস্যি": "lassi",
    # Gujarati
    "મસાલા ઢોસા": "masala dosa",
    "ઢોસા": "dosa",
    "ઇડલી": "idli",
    "બિરયાની": "biryani",
    "પનીર": "paneer",
    "બટર ચિકન": "butter chicken",
    "ચા": "tea",
    "કોફી": "coffee",
    "છાશ": "chaas",
    "ગુલાબ જાંબુ": "gulab jamun",
    # Punjabi
    "ਮਸਾਲਾ ਡੋਸਾ": "masala dosa",
    "ਪਨੀਰ": "paneer",
    "ਪਨੀਰ ਬਟਰ ਮਸਾਲਾ": "paneer butter masala",
    "ਬਟਰ ਚਿਕਨ": "butter chicken",
    "ਬਿਰਯਾਨੀ": "biryani",
    "ਚਾਹ": "tea",
    "ਲੱਸੀ": "lassi",
    "ਗੁਲਾਬ ਜਾਮੁਨ": "gulab jamun",
    "ਆਲੂ ਪਰਾਂਠਾ": "aloo paratha",
    # Odia
    "ମସାଲା ଦୋସା": "masala dosa",
    "ଇଡଲି": "idli",
    "ବିରିୟାନୀ": "biryani",
    "ପନୀର": "paneer",
    "ଚାହା": "tea",
    "ଗୁଲାବ ଜାମୁନ": "gulab jamun",
    # Urdu
    "مسالہ دوسہ": "masala dosa",
    "بریانی": "biryani",
    "چکن بریانی": "chicken dum biryani",
    "پنیر": "paneer",
    "بٹر چکن": "butter chicken",
    "چائے": "tea",
    "گلوب جامن": "gulab jamun",
    "گلاب جامن": "gulab jamun",
}


def _normalise_text(raw: str) -> str:
    text = unicodedata.normalize("NFKC", (raw or "").strip().lower())
    text = _PUNCT_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def expand_multilingual_query(raw_query: str) -> tuple[str, list[str], bool]:
    """Return normalized English+Indic query tokens plus whether multilingual alias expansion triggered."""
    norm = _normalise_text(raw_query)
    if not norm:
        return "", [], False

    alias_matched = False
    expanded_phrases: list[str] = [norm]

    # Longest Indic phrases first so compound names like "ಮಸಾಲೆ ದೋಸೆ" resolve cleanly
    for indic_phrase, en_equiv in sorted(_INDIC_TO_EN_TERMS.items(), key=lambda kv: len(kv[0]), reverse=True):
        if indic_phrase in norm:
            expanded_phrases.append(en_equiv)
            alias_matched = True

    tokens: list[str] = []
    for phrase in expanded_phrases:
        for tok in phrase.split():
            if tok in _FILLER_TOKENS:
                continue
            mapped = tok
            for src, dst in _PHONETIC_EQUIVALENTS:
                if tok == src:
                    mapped = dst
                    if dst != tok:
                        alias_matched = True
                    break
            tokens.extend(mapped.split())
            if tok not in tokens:
                tokens.append(tok)

    # Deduplicate while preserving order
    unique_tokens: list[str] = []
    for tok in tokens:
        if tok and tok not in unique_tokens:
            unique_tokens.append(tok)
    return norm, unique_tokens, alias_matched


class MultilingualSearchService:
    """Searches active restaurant `MenuItem` records without fabricating results."""

    def search_menu(
        self,
        db: Session,
        restaurant_slug: str,
        query: str,
        *,
        lang: str = "auto",
        food_type: str | None = None,
        respect_active_period: bool = False,
        available_only: bool = False,
    ) -> dict:
        restaurant = db.query(Restaurant).filter(
            Restaurant.slug == restaurant_slug, Restaurant.is_active.is_(True)
        ).first()
        if not restaurant:
            return {"restaurant": None, "query": query, "normalized_tokens": [], "matches": []}

        window = resolve_menu_window(db, restaurant)
        active_key = window.active_period.period_key if window.active_period else None

        hide_unavailable = bool(available_only or restaurant.hide_unavailable_items)
        allowed_statuses = ["AVAILABLE"] if hide_unavailable else ["AVAILABLE", "OUT_OF_STOCK"]

        stmt = (
            db.query(MenuItem, MenuCategory.name.label("cat_name"))
            .options(selectinload(MenuItem.variants))
            .join(MenuCategory, MenuCategory.id == MenuItem.category_id)
            .filter(
                MenuItem.restaurant_id == restaurant.id,
                MenuItem.is_archived.is_(False),
                MenuItem.availability_status.in_(allowed_statuses),
                MenuItem.food_type.in_(["VEG", "NON_VEG"]),
                MenuItem.dietary_verified.is_(True),
                MenuCategory.is_active.is_(True),
            )
        )
        if food_type in {"VEG", "NON_VEG"}:
            stmt = stmt.filter(MenuItem.food_type == food_type)
        if available_only:
            stmt = stmt.filter(MenuItem.price_paise.is_not(None))

        rows = stmt.order_by(MenuCategory.display_order, MenuItem.id).all()
        norm_query, query_tokens, alias_triggered = expand_multilingual_query(query)

        scored: list[tuple[int, str, MenuItem, str]] = []
        for item, cat_name in rows:
            if respect_active_period and not item.is_all_day:
                periods = parse_meal_periods_json(item.meal_periods)
                if not active_key or active_key not in periods:
                    continue

            if not query_tokens and not norm_query:
                scored.append((1, "all_menu", item, cat_name))
                continue

            item_name_norm = _normalise_text(item.name)
            slug_norm = _normalise_text((item.slug or "").replace("-", " "))
            desc_norm = _normalise_text(item.description)
            chef_norm = _normalise_text(item.chef_description)
            cat_norm = _normalise_text(cat_name)
            variants_norm = " ".join(_normalise_text(v.label) for v in (item.variants or []))
            try:
                ingredients_list = json.loads(item.ingredients or "[]")
            except Exception:
                ingredients_list = []
            ing_norm = _normalise_text(" ".join(ingredients_list) if isinstance(ingredients_list, list) else "")

            score = 0
            reason = ""

            if norm_query and norm_query in item_name_norm:
                score += 100
                reason = "exact_name"
            elif norm_query and norm_query in slug_norm:
                score += 85
                reason = "slug_match"

            name_tokens = set(item_name_norm.split()) | set(slug_norm.split())
            matched_name_toks = sum(
                1 for qt in query_tokens if qt in item_name_norm or qt in slug_norm
            )
            if matched_name_toks > 0:
                score += matched_name_toks * 30
                if matched_name_toks == len(query_tokens) and len(query_tokens) > 0:
                    score += 35
                reason = reason or ("multilingual_script_or_alias" if alias_triggered else "name_match")

            # Reward multi-token prefix/exact overlap even if order varies
            prefix_hits = sum(
                1 for qt in query_tokens if len(qt) >= 3 and any(nt.startswith(qt) or qt in nt for nt in name_tokens)
            )
            if prefix_hits:
                score += prefix_hits * 14
                reason = reason or ("phonetic_variant" if alias_triggered else "partial_name")

            secondary_blob = f"{cat_norm} {desc_norm} {chef_norm} {ing_norm} {variants_norm}"
            secondary_hits = sum(1 for qt in query_tokens if len(qt) >= 3 and qt in secondary_blob)
            if secondary_hits:
                score += secondary_hits * 10
                reason = reason or "description_or_ingredient"

            if score > 0:
                scored.append((score, reason, item, cat_name))

        scored.sort(key=lambda tup: (-tup[0], tup[2].id))
        return {
            "restaurant": restaurant,
            "query": query,
            "lang": lang,
            "normalized_tokens": query_tokens,
            "matches": [
                {
                    "item": item,
                    "category_name": cat_name,
                    "relevance_score": sc,
                    "match_reason": reason,
                }
                for sc, reason, item, cat_name in scored
            ],
        }
