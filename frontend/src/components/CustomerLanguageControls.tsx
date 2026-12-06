import { useEffect, useRef, useState } from 'react'
import { ChevronDown, Globe, SlidersHorizontal, Volume2 } from 'lucide-react'
import { LANGUAGE_OPTIONS, type SupportedLanguage } from '../i18n'
import type { VoiceCapabilitiesResponse } from '../types'

const FALLBACK_AUDIO_OPTIONS: { code: string; native_name: string; name_en: string; audio_ready: boolean }[] = [
  { code: 'en-IN', native_name: 'English (India)', name_en: 'English (India)', audio_ready: true },
  { code: 'en', native_name: 'English (US/Global)', name_en: 'English', audio_ready: true },
  { code: 'hi', native_name: 'हिन्दी', name_en: 'Hindi', audio_ready: true },
  { code: 'kn', native_name: 'ಕನ್ನಡ', name_en: 'Kannada', audio_ready: true },
  { code: 'ta', native_name: 'தமிழ்', name_en: 'Tamil', audio_ready: true },
  { code: 'te', native_name: 'తెలుగు', name_en: 'Telugu', audio_ready: true },
  { code: 'ml', native_name: 'മലയാളം', name_en: 'Malayalam', audio_ready: true },
  { code: 'mr', native_name: 'मराठी', name_en: 'Marathi', audio_ready: true },
  { code: 'bn', native_name: 'বাংলা', name_en: 'Bengali', audio_ready: true },
  { code: 'gu', native_name: 'ગુજરાતી', name_en: 'Gujarati', audio_ready: true },
  { code: 'ur', native_name: 'اُردُو', name_en: 'Urdu', audio_ready: true },
  { code: 'ne', native_name: 'नेपाली', name_en: 'Nepali', audio_ready: true },
]

export function CustomerLanguageControls({
  systemLanguage,
  audioLanguage,
  voiceProfile,
  capabilities,
  onSystemLanguageChange,
  onAudioLanguageChange,
  onOpenVoiceProfile,
}: {
  systemLanguage: SupportedLanguage
  audioLanguage: string
  voiceProfile: string
  capabilities: VoiceCapabilitiesResponse | null
  onSystemLanguageChange: (nextUiLang: SupportedLanguage) => void
  onAudioLanguageChange: (nextVoiceCode: string) => void
  onOpenVoiceProfile: () => void
}) {
  const [mobileOpen, setMobileOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (!mobileOpen) return
    const onPointerDown = (e: PointerEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setMobileOpen(false)
      }
    }
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMobileOpen(false)
    }
    window.addEventListener('pointerdown', onPointerDown)
    window.addEventListener('keydown', onKeyDown)
    return () => {
      window.removeEventListener('pointerdown', onPointerDown)
      window.removeEventListener('keydown', onKeyDown)
    }
  }, [mobileOpen])

  const audioOptions = capabilities?.languages.length
    ? capabilities.languages.map(l => ({
        code: l.code,
        native_name: l.native_name,
        name_en: l.name_en,
        audio_ready: l.tts.cloud_provider_active,
      }))
    : FALLBACK_AUDIO_OPTIONS

  const activeSysShort = LANGUAGE_OPTIONS.find(o => o.code === systemLanguage)?.shortLabel || 'EN'
  const activeVoiceShort = (audioLanguage || 'en-IN').split('-')[0].toUpperCase()
  const voiceProfileLabel = voiceProfile === 'INDIAN_MALE'
    ? 'IN Male'
    : voiceProfile === 'US_MALE'
      ? 'US Male'
      : voiceProfile === 'US_FEMALE'
        ? 'US Female'
        : 'IN Female'

  return (
    <div className={`customer-lang-shell ${mobileOpen ? 'mobile-open' : ''}`} ref={containerRef}>
      <button
        type="button"
        className="mobile-lang-trigger"
        aria-expanded={mobileOpen}
        aria-label="Open System Language and Audio Language controls"
        onClick={() => setMobileOpen(prev => !prev)}
      >
        <Globe size={13} />
        <span>{activeSysShort} / {activeVoiceShort}</span>
        <ChevronDown size={13} />
      </button>

      <div className="lang-controls-panel" role="region" aria-label="Language preferences">
        <div className="lang-control-box">
          <label htmlFor="customer-system-lang-select">
            <Globe size={11} /> SYSTEM LANGUAGE
          </label>
          <select
            id="customer-system-lang-select"
            data-testid="system-language-select"
            aria-label="System Language"
            value={systemLanguage}
            onChange={e => onSystemLanguageChange(e.target.value as SupportedLanguage)}
          >
            {LANGUAGE_OPTIONS.map(opt => (
              <option key={opt.code} value={opt.code}>
                {opt.nativeLabel}
              </option>
            ))}
          </select>
        </div>

        <div className="lang-control-box">
          <label htmlFor="customer-audio-lang-select">
            <Volume2 size={11} /> AUDIO LANGUAGE
          </label>
          <select
            id="customer-audio-lang-select"
            data-testid="voice-language-select"
            aria-label="Audio Language"
            value={audioLanguage}
            onChange={e => onAudioLanguageChange(e.target.value)}
          >
            {audioOptions.map(opt => (
              <option key={opt.code} value={opt.code}>
                {opt.native_name} {opt.audio_ready ? '' : '(Text)'}
              </option>
            ))}
          </select>
        </div>

        <button
          type="button"
          className="voice-profile-trigger-btn"
          title={`Voice profile: ${voiceProfileLabel} · Preview audio & voice options`}
          aria-label="Voice profile and audio preview"
          onClick={() => {
            setMobileOpen(false)
            onOpenVoiceProfile()
          }}
        >
          <SlidersHorizontal size={13} />
          <span>{voiceProfileLabel}</span>
        </button>
      </div>
    </div>
  )
}
