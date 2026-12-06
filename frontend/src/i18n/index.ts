import { useCallback, useState } from 'react'
import { en } from './en'
import { hi } from './hi'
import { kn } from './kn'
import { bn, gu, ml, mr, ta, te, ur } from './regional'
import type { SupportedLanguage, TranslationDictionary } from './types'

export type { SupportedLanguage, TranslationDictionary }

const SYSTEM_LANG_SESSION_KEY = 'dineflow_system_language:v1'

export const TRANSLATIONS: Record<SupportedLanguage, TranslationDictionary> = {
  en,
  hi,
  kn,
  ta,
  te,
  ml,
  mr,
  bn,
  gu,
  ur,
}

export const LANGUAGE_OPTIONS: {
  code: SupportedLanguage
  apiCode: string
  bcp47: string
  nativeLabel: string
  shortLabel: string
}[] = [
  { code: 'en', apiCode: 'en-IN', bcp47: 'en-IN', nativeLabel: 'English', shortLabel: 'EN' },
  { code: 'hi', apiCode: 'hi', bcp47: 'hi-IN', nativeLabel: 'हिन्दी', shortLabel: 'HI' },
  { code: 'kn', apiCode: 'kn', bcp47: 'kn-IN', nativeLabel: 'ಕನ್ನಡ', shortLabel: 'KN' },
  { code: 'ta', apiCode: 'ta', bcp47: 'ta-IN', nativeLabel: 'தமிழ்', shortLabel: 'TA' },
  { code: 'te', apiCode: 'te', bcp47: 'te-IN', nativeLabel: 'తెలుగు', shortLabel: 'TE' },
  { code: 'ml', apiCode: 'ml', bcp47: 'ml-IN', nativeLabel: 'മലയാളം', shortLabel: 'ML' },
  { code: 'mr', apiCode: 'mr', bcp47: 'mr-IN', nativeLabel: 'मराठी', shortLabel: 'MR' },
  { code: 'bn', apiCode: 'bn', bcp47: 'bn-IN', nativeLabel: 'বাংলা', shortLabel: 'BN' },
  { code: 'gu', apiCode: 'gu', bcp47: 'gu-IN', nativeLabel: 'ગુજરાતી', shortLabel: 'GU' },
  { code: 'ur', apiCode: 'ur', bcp47: 'ur-IN', nativeLabel: 'اُردُو', shortLabel: 'UR' },
]

export function mapApiLangToUi(apiLang: string): SupportedLanguage {
  const base = (apiLang || 'en').toLowerCase().split('-')[0]
  if (base in TRANSLATIONS) {
    return base as SupportedLanguage
  }
  return 'en'
}

export function mapUiLangToBcp47(uiLang: SupportedLanguage): string {
  return LANGUAGE_OPTIONS.find(o => o.code === uiLang)?.bcp47 || 'en-IN'
}

export function getInitialLanguage(): SupportedLanguage {
  if (typeof window === 'undefined') return 'en'
  try {
    // Use per-tab sessionStorage rather than cross-account localStorage so separate sessions never mix.
    const saved = window.sessionStorage.getItem(SYSTEM_LANG_SESSION_KEY)
    if (saved && saved in TRANSLATIONS) return saved as SupportedLanguage
  } catch {
    /* ignore storage errors */
  }
  return 'en'
}

export function useDineFlowLanguage() {
  const [lang, setLangState] = useState<SupportedLanguage>(getInitialLanguage)

  const setLanguage = useCallback((next: SupportedLanguage) => {
    setLangState(next)
    if (typeof window !== 'undefined') {
      try {
        window.sessionStorage.setItem(SYSTEM_LANG_SESSION_KEY, next)
      } catch {
        /* ignore storage quota errors */
      }
    }
  }, [])

  return { lang, setLanguage, t: TRANSLATIONS[lang] || en }
}
