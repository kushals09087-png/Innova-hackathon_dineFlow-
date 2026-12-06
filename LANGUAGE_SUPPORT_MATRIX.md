# DineFlow 2.0 — Multilingual Indian Voice & Search Language Matrix

This document states the exact, inspected, and tested capability status of DineFlow across **English / Indian English** and all **22 Scheduled Constitutional Languages of India**.

> **Honesty Gate:** No language claims cloud/neural audio unless an active TTS provider (`edge_neural` by default or `sarvam` when `SARVAM_API_KEY` is configured) actually synthesizes genuine target-language speech for that locale. **English fallback audio is never played for Indian languages.** Unconfigured languages degrade transparently to grounded readable transcripts and multilingual database text search.

## 1. Configured Providers & Standardized Voice Profiles

- `SPEECH_TTS_PROVIDER`: `edge_neural` by default (zero-key Microsoft Edge Neural voices; supports `edge_neural` | `sarvam` | `browser_fallback` | `none`).
- `SPEECH_STT_PROVIDER`: `browser_fallback` by default (supports `none` | `browser_fallback` | `sarvam`).
- `SARVAM_API_KEY`: empty by default (no external private keys committed; add `SARVAM_API_KEY` in `.env` and set `SPEECH_STT_PROVIDER=sarvam` & `SPEECH_TTS_PROVIDER=sarvam` to switch TTS/STT to Sarvam AI Bulbul/Saarika and unlock Punjabi (`pa`) and Odia (`or`) neural audio).
- **Standardized 4 Voice Profiles:** `INDIAN_MALE` (`Indian Male`), `INDIAN_FEMALE` (`Indian Female` — default), `US_MALE` (`US Male`), `US_FEMALE` (`US Female`). All four profiles work for English (`en-IN`, `en`); US voices are disabled for Indian languages and automatically adjusted (`US_MALE -> INDIAN_MALE`, `US_FEMALE -> INDIAN_FEMALE`) when switching languages, testable immediately via **Preview Voice** (`GET /api/public/voice/preview`).

---

## 2. Full 22 Constitutional Languages + English Capability Matrix

| # | Language | Native Name | ISO / BCP-47 | Supported Scripts | UI Copy | Menu Search (DB + Aliases) | STT (Default / With `SARVAM_API_KEY`) | TTS (Default `edge_neural` / With `SARVAM_API_KEY`) | Support Tier & Notes |
|---|---|---|---|---|---|---|---|---|---|
| 0 | English (India) | English (India) | `en-IN` | Latin | **Full** | Full (exact + phonetic) | Browser fallback / Sarvam STT | **Edge Neural** (`en-IN`/`en-US`, all 4 voices) / Sarvam Bulbul | **FULL_NEURAL_AND_UI** |
| 0b | English | English | `en` / `en-US` | Latin | **Full** | Full | Browser fallback / Sarvam STT | **Edge Neural** (`en-US`/`en-IN`, all 4 voices) / Sarvam Bulbul | **FULL_NEURAL_AND_UI** |
| 1 | Assamese | অসমীয়া | `as` (`as-IN`) | Bengali-Assamese, Latin | Partial (EN) | Alias + transliteration | Text fallback / Sarvam STT (`as-IN`) | **Transcript only** / Pending provider | SEARCH_AND_TRANSCRIPT_ONLY |
| 2 | Bengali | বাংলা | `bn` (`bn-IN`) | Bengali, Latin | **Full** | Full Indic script + aliases | Browser fallback / Sarvam STT (`bn-IN`) | **Edge Neural** (`BashkarNeural` / `TanishaaNeural`) / Sarvam Bulbul | **FULL_NEURAL_AND_UI** |
| 3 | Bodo | बड़ो | `brx` (`brx-IN`) | Devanagari, Latin | Partial (EN) | Devanagari + transliteration | Text fallback / Sarvam STT (`brx-IN`) | **Transcript only** | SEARCH_AND_TRANSCRIPT_ONLY |
| 4 | Dogri | डोगरी | `doi` (`doi-IN`) | Devanagari, Latin | Partial (EN) | Devanagari + transliteration | Text fallback / Sarvam STT (`doi-IN`) | **Transcript only** | SEARCH_AND_TRANSCRIPT_ONLY |
| 5 | Gujarati | ગુજરાતી | `gu` (`gu-IN`) | Gujarati, Latin | **Full** | Full Indic script + aliases | Browser fallback / Sarvam STT (`gu-IN`) | **Edge Neural** (`NiranjanNeural` / `DhwaniNeural`) / Sarvam Bulbul | **FULL_NEURAL_AND_UI** |
| 6 | Hindi | हिन्दी | `hi` (`hi-IN`) | Devanagari, Latin | **Full** | Full Devanagari + Hinglish + aliases | Browser fallback / Sarvam STT (`hi-IN`) | **Edge Neural** (`MadhurNeural` / `SwaraNeural`) / Sarvam Bulbul | **FULL_NEURAL_AND_UI** |
| 7 | Kannada | ಕನ್ನಡ | `kn` (`kn-IN`) | Kannada, Latin | **Full** | Full Kannada + Kanglish + aliases | Browser fallback / Sarvam STT (`kn-IN`) | **Edge Neural** (`GaganNeural` / `SapnaNeural`) / Sarvam Bulbul | **FULL_NEURAL_AND_UI** |
| 8 | Kashmiri | کٲشُر / कॉशुर | `ks` (`ks-IN`) | Perso-Arabic, Devanagari, Latin | Partial (EN) | Multi-script + transliteration | Text fallback / Sarvam STT (`ks-IN`) | **Transcript only** | SEARCH_AND_TRANSCRIPT_ONLY |
| 9 | Konkani | कोंकणी | `kok` (`kok-IN`) | Devanagari, Kannada, Latin | Partial (EN) | Multi-script + transliteration | Text fallback / Sarvam STT (`kok-IN`) | **Transcript only** | SEARCH_AND_TRANSCRIPT_ONLY |
| 10 | Maithili | मैथिली | `mai` (`mai-IN`) | Devanagari, Tirhuta, Latin | Partial (EN) | Devanagari + transliteration | Text fallback / Sarvam STT (`mai-IN`) | **Transcript only** | SEARCH_AND_TRANSCRIPT_ONLY |
| 11 | Malayalam | മലയാളം | `ml` (`ml-IN`) | Malayalam, Latin | **Full** | Full Malayalam + Manglish + aliases | Browser fallback / Sarvam STT (`ml-IN`) | **Edge Neural** (`MidhunNeural` / `SobhanaNeural`) / Sarvam Bulbul | **FULL_NEURAL_AND_UI** |
| 12 | Manipuri (Meitei) | মৈতৈলোন্ / ꯃꯩꯇꯩꯂꯣꯟ | `mni` (`mni-IN`) | Meitei Mayek, Bengali, Latin | Partial (EN) | Multi-script + transliteration | Text fallback / Sarvam STT (`mni-IN`) | **Transcript only** | SEARCH_AND_TRANSCRIPT_ONLY |
| 13 | Marathi | मराठी | `mr` (`mr-IN`) | Devanagari, Latin | **Full** | Full Marathi + transliteration + aliases | Browser fallback / Sarvam STT (`mr-IN`) | **Edge Neural** (`ManoharNeural` / `AarohiNeural`) / Sarvam Bulbul | **FULL_NEURAL_AND_UI** |
| 14 | Nepali | नेपाली | `ne` (`ne-NP`) | Devanagari, Latin | Partial (EN) | Devanagari + transliteration | Browser fallback / Sarvam STT (`ne-IN`) | **Edge Neural** (`SagarNeural` / `HemkalaNeural`) | PARTIALLY_SUPPORTED |
| 15 | Odia | ଓଡ଼ିଆ | `or` (`or-IN`) | Odia, Latin | Partial (EN) | Odia script + aliases | Text fallback / Sarvam STT (`od-IN`) | **Transcript only** / Sarvam (`od-IN`) | SEARCH_AND_TRANSCRIPT_ONLY |
| 16 | Punjabi | ਪੰਜਾਬੀ | `pa` (`pa-IN`) | Gurmukhi, Shahmukhi, Latin | Partial (EN) | Gurmukhi + transliteration + aliases | Browser fallback / Sarvam STT (`pa-IN`) | **Transcript only** / Sarvam (`pa-IN`) | PARTIALLY_SUPPORTED |
| 17 | Sanskrit | संस्कृतम् | `sa` (`sa-IN`) | Devanagari, Latin | Partial (EN) | Devanagari + transliteration | Text fallback / Sarvam STT (`sa-IN`) | **Transcript only** | SEARCH_AND_TRANSCRIPT_ONLY |
| 18 | Santali | ᱥᱟᱱᱛᱟᱲᱤ | `sat` (`sat-IN`) | Ol Chiki, Devanagari, Latin | Partial (EN) | Script + transliteration | Text fallback / Sarvam STT (`sat-IN`) | **Transcript only** | SEARCH_AND_TRANSCRIPT_ONLY |
| 19 | Sindhi | سنڌي / सिन्धी | `sd` (`sd-IN`) | Perso-Arabic, Devanagari, Latin | Partial (EN) | Script + transliteration | Text fallback / Sarvam STT (`sd-IN`) | **Transcript only** | SEARCH_AND_TRANSCRIPT_ONLY |
| 20 | Tamil | தமிழ் | `ta` (`ta-IN`) | Tamil, Latin | **Full** | Full Tamil + Tanglish + aliases | Browser fallback / Sarvam STT (`ta-IN`) | **Edge Neural** (`ValluvarNeural` / `PallaviNeural`) / Sarvam Bulbul | **FULL_NEURAL_AND_UI** |
| 21 | Telugu | తెలుగు | `te` (`te-IN`) | Telugu, Latin | **Full** | Full Telugu + Tenglish + aliases | Browser fallback / Sarvam STT (`te-IN`) | **Edge Neural** (`MohanNeural` / `ShrutiNeural`) / Sarvam Bulbul | **FULL_NEURAL_AND_UI** |
| 22 | Urdu | اُردُو | `ur` (`ur-IN`) | Perso-Arabic Nasta'liq, Latin | **Full** | Urdu + Roman Urdu + aliases | Browser fallback / Sarvam STT (`ur-IN`) | **Edge Neural** (`SalmanNeural` / `GulNeural`) | **FULL_NEURAL_AND_UI** |

---

## 3. Summary Tiers

- **Full UI + Grounded Dish Translations + Active Neural Male/Female Audio (`FULL_NEURAL_AND_UI`):** English (`en-IN`, `en`), Hindi (`hi`), Kannada (`kn`), Tamil (`ta`), Telugu (`te`), Malayalam (`ml`), Marathi (`mr`), Bengali (`bn`), Gujarati (`gu`), Urdu (`ur`). Formal human native-speaker pronunciation listening review on physical restaurant playback devices remains an operational sign-off step beyond automated MP3 byte verification.
- **Partial UI + Neural Audio or Sarvam-Ready (`PARTIALLY_SUPPORTED`):** Nepali (`ne`, Edge Neural active), Punjabi (`pa`, browser STT fallback; neural TTS unlocks with `SARVAM_API_KEY`).
- **Search & Grounded Transcript Only (`SEARCH_AND_TRANSCRIPT_ONLY`):** Odia (`or`, unlocks neural TTS with `SARVAM_API_KEY`), Assamese (`as`), Bodo (`brx`), Dogri (`doi`), Kashmiri (`ks`), Konkani (`kok`), Maithili (`mai`), Manipuri/Meitei (`mni`), Sanskrit (`sa`), Santali (`sat`), Sindhi (`sd`).

---

## 4. Known Device & Browser Limitations

1. Browser `SpeechRecognition` (`webkitSpeechRecognition`) is natively supported primarily in Chrome, Edge, and Android Chromium browsers; Firefox and some iOS Safari views disallow third-party microphone speech recognition, so DineFlow always keeps the editable search input active and shows plain-language guidance.
2. Backend neural audio (`edge_neural`) serves standardized `audio/mpeg` files streamed via `/api/public/voice/tts-audio/{cache_key}` so narration works even on Chromium/macOS/Android devices lacking local Indic OS voice packs; browser `speechSynthesis` is used ONLY as a matching English fallback (`en`/`en-IN`/`en-US`) if external audio is unavailable, and never for Indian languages.
3. Live mobile microphone acoustics (`not-allowed`, noisy dining halls) and human native-speaker idiomatic sign-off should be tested on target restaurant hardware; adding `SARVAM_API_KEY` enables cloud STT (`saarika:v2.5`) and cloud Bulbul TTS (`bulbul:v2`) including Punjabi and Odia.
