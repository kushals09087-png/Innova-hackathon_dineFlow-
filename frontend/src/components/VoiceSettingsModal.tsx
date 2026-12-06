import { useEffect, useRef, useState } from 'react'
import { motion } from 'framer-motion'
import { Check, ChevronDown, ChevronUp, Globe, Info, Mic, Play, Square, Volume2, X } from 'lucide-react'
import { api, resolveMediaUrl } from '../api'
import { LANGUAGE_OPTIONS, mapApiLangToUi, type SupportedLanguage, type TranslationDictionary } from '../i18n'
import type {
  CustomerVoicePreferences,
  StandardVoiceProfileId,
  VoiceCapabilitiesResponse,
  VoicePreviewResponse,
} from '../types'

const FOUR_VOICE_PROFILES: {
  id: StandardVoiceProfileId
  label: string
  accentGroup: 'INDIAN' | 'US'
}[] = [
  { id: 'INDIAN_MALE', label: 'Indian Male', accentGroup: 'INDIAN' },
  { id: 'INDIAN_FEMALE', label: 'Indian Female', accentGroup: 'INDIAN' },
  { id: 'US_MALE', label: 'US Male', accentGroup: 'US' },
  { id: 'US_FEMALE', label: 'US Female', accentGroup: 'US' },
]

function isEnglishLangCode(code: string): boolean {
  const low = (code || '').toLowerCase()
  return low === 'en' || low === 'en-in' || low === 'en-us'
}

function normaliseProfileId(raw: string | undefined): StandardVoiceProfileId {
  const up = (raw || 'INDIAN_FEMALE').toUpperCase()
  if (up === 'INDIAN_MALE' || up === 'INDIAN_FEMALE' || up === 'US_MALE' || up === 'US_FEMALE') {
    return up
  }
  return 'INDIAN_FEMALE'
}

export default function VoiceSettingsModal({
  capabilities,
  preferences,
  activeUiLang,
  t,
  onSave,
  onClose,
}: {
  capabilities: VoiceCapabilitiesResponse | null
  preferences: CustomerVoicePreferences
  activeUiLang: SupportedLanguage
  t: TranslationDictionary
  onSave: (next: CustomerVoicePreferences, uiLang: SupportedLanguage) => Promise<void>
  onClose: () => void
}) {
  // Languages come strictly from the single global topbar controls; this panel manages Voice Profile, Search & Preview.
  const currentSystemApiLang =
    preferences.system_language
    || preferences.ui_language
    || (LANGUAGE_OPTIONS.find(o => o.code === activeUiLang)?.apiCode ?? 'en-IN')
  const currentAudioLang = preferences.voice_language || preferences.narration_language || 'en-IN'
  const isVoiceEnglish = isEnglishLangCode(currentAudioLang)

  const [searchLang, setSearchLang] = useState<string>(preferences.voice_search_language || 'auto')
  const [voiceProfile, setVoiceProfile] = useState<StandardVoiceProfileId>(() => {
    const base = normaliseProfileId(preferences.voice_profile || preferences.narration_voice)
    if (!isEnglishLangCode(currentAudioLang) && (base === 'US_MALE' || base === 'US_FEMALE')) {
      return base === 'US_MALE' ? 'INDIAN_MALE' : 'INDIAN_FEMALE'
    }
    return base
  })
  const [autoSwitchNote, setAutoSwitchNote] = useState<string | null>(preferences.switch_notice || null)
  const [previewBusy, setPreviewBusy] = useState(false)
  const [previewPlaying, setPreviewPlaying] = useState(false)
  const [previewText, setPreviewText] = useState<string | null>(null)
  const [previewError, setPreviewError] = useState('')
  const [saveError, setSaveError] = useState('')
  const [showMatrix, setShowMatrix] = useState(false)
  const [saving, setSaving] = useState(false)

  const previewAudioRef = useRef<HTMLAudioElement | null>(null)

  const stopPreview = () => {
    if (previewAudioRef.current) {
      previewAudioRef.current.pause()
      previewAudioRef.current.currentTime = 0
      previewAudioRef.current.src = ''
      previewAudioRef.current = null
    }
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel()
    }
    setPreviewPlaying(false)
  }

  useEffect(() => {
    return () => stopPreview()
  }, [])

  const allLanguages = capabilities?.languages || []
  const selectedVoiceCap = allLanguages.find(l => l.code === currentAudioLang)
  const selectedSystemOpt = LANGUAGE_OPTIONS.find(
    o => o.code === activeUiLang || o.apiCode === currentSystemApiLang || o.code === mapApiLangToUi(currentSystemApiLang),
  )

  const handleVoiceProfileChange = (nextProfile: StandardVoiceProfileId) => {
    stopPreview()
    setPreviewError('')
    setSaveError('')
    if (!isVoiceEnglish && (nextProfile === 'US_MALE' || nextProfile === 'US_FEMALE')) return
    setVoiceProfile(nextProfile)
    setAutoSwitchNote(null)
  }

  const handlePreviewVoice = async () => {
    if (previewPlaying) {
      stopPreview()
      return
    }
    stopPreview()
    setPreviewBusy(true)
    setPreviewError('')
    try {
      const targetLang = isVoiceEnglish && (voiceProfile === 'US_MALE' || voiceProfile === 'US_FEMALE')
        ? 'en'
        : currentAudioLang
      const params = new URLSearchParams({
        lang: targetLang,
        voice_profile: voiceProfile,
        speed: '1.00',
      })
      const res = await api<VoicePreviewResponse>(`/public/voice/preview?${params.toString()}`)
      setPreviewText(res.transcript)
      if (res.voice_auto_switched && res.voice_switch_notice) {
        setAutoSwitchNote(res.voice_switch_notice)
      }
      if (res.tts_mode === 'cloud_audio' && res.audio_url) {
        const resolvedUrl = resolveMediaUrl(res.audio_url)
        if (resolvedUrl) {
          const audio = new Audio(resolvedUrl)
          previewAudioRef.current = audio
          audio.onended = () => setPreviewPlaying(false)
          audio.onerror = () => {
            setPreviewPlaying(false)
            setPreviewError('Could not play sample audio track.')
          }
          await audio.play()
          setPreviewPlaying(true)
          return
        }
      }
      if (
        isVoiceEnglish
        && typeof window !== 'undefined'
        && 'speechSynthesis' in window
      ) {
        const voices = window.speechSynthesis.getVoices()
        const matchingEn = voices.filter(v => v.lang.toLowerCase().startsWith('en'))
        if (matchingEn.length > 0) {
          const utter = new SpeechSynthesisUtterance(res.transcript)
          utter.voice = matchingEn[0]
          utter.lang = matchingEn[0].lang
          utter.onend = () => setPreviewPlaying(false)
          utter.onerror = () => setPreviewPlaying(false)
          window.speechSynthesis.speak(utter)
          setPreviewPlaying(true)
          return
        }
      }
      setPreviewError(res.quality_notice || t.voice.noMatchingVoice)
    } catch (e) {
      setPreviewError((e as Error).message)
    } finally {
      setPreviewBusy(false)
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    stopPreview()
    setSaveError('')
    setSaving(true)
    try {
      const mappedVoiceLang = isVoiceEnglish && (voiceProfile === 'US_MALE' || voiceProfile === 'US_FEMALE')
        ? 'en'
        : currentAudioLang
      await onSave(
        {
          system_language: currentSystemApiLang,
          voice_language: mappedVoiceLang,
          voice_profile: voiceProfile,
          ui_language: currentSystemApiLang,
          voice_search_language: searchLang,
          narration_language: mappedVoiceLang,
          narration_voice: voiceProfile,
        },
        activeUiLang,
      )
      onClose()
    } catch (err) {
      setSaveError((err as Error).message || 'Unable to save preferences right now.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <motion.div className="modal-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => { stopPreview(); onClose() }}>
      <motion.div
        className="editor-modal voice-prefs-modal"
        initial={{ opacity: 0, y: 20, scale: 0.98 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={{ opacity: 0, y: 12 }}
        onClick={e => e.stopPropagation()}
      >
        <div className="editor-modal-head">
          <div>
            <span className="eyebrow"><Volume2 size={12} /> VOICE PROFILE & AUDIO PREVIEW</span>
            <h2>Voice Profile & Audio Guidance</h2>
            <p className="drawer-subtitle">Choose your spoken narrator voice and preview how dishes sound in your selected Audio Language.</p>
          </div>
          <button type="button" className="modal-close" aria-label="Close preferences" onClick={() => { stopPreview(); onClose() }}>
            <X size={18} />
          </button>
        </div>

        <form className="editor-form" onSubmit={e => void handleSubmit(e)}>
          {/* Read-only language summary cleanly avoiding duplicate language selectors */}
          <div className="dual-lang-cards">
            <section className="pref-card-section">
              <span className="pref-badge-tag"><Globe size={11} /> System Language (Active)</span>
              <strong className="pref-summary-value">{selectedSystemOpt?.nativeLabel || currentSystemApiLang}</strong>
              <p className="pref-isolation-note">
                Controls menus, buttons, cart, orders & bills. Switch anytime from the top header.
              </p>
            </section>
            <section className="pref-card-section">
              <span className="pref-badge-tag"><Volume2 size={11} /> Audio Language (Active)</span>
              <strong className="pref-summary-value">{selectedVoiceCap?.native_name || currentAudioLang}</strong>
              <p className="pref-isolation-note">
                Controls spoken food explanations & previews only. Switch anytime from the top header.
              </p>
            </section>
          </div>

          <div className="editor-field">
            <div className="voice-profile-section-head">
              <span><Volume2 size={14} /> Voice Profile ({selectedVoiceCap?.name_en || currentAudioLang})</span>
              <button
                type="button"
                className={`voice-preview-btn ${previewPlaying ? 'playing' : ''}`}
                disabled={previewBusy}
                onClick={() => void handlePreviewVoice()}
              >
                {previewPlaying ? <><Square size={12} /> {t.voice.stop}</> : <><Play size={13} /> {previewBusy ? 'Loading…' : t.voice.previewVoice}</>}
              </button>
            </div>

            <div className="voice-profiles-grid" role="radiogroup" aria-label="Voice type">
              {FOUR_VOICE_PROFILES.map(profile => {
                const disabledForIndian = !isVoiceEnglish && profile.accentGroup === 'US'
                const selected = voiceProfile === profile.id
                return (
                  <button
                    type="button"
                    key={profile.id}
                    role="radio"
                    aria-checked={selected}
                    disabled={disabledForIndian}
                    data-profile-id={profile.id}
                    className={`voice-profile-card ${selected ? 'selected' : ''} ${disabledForIndian ? 'disabled' : ''}`}
                    onClick={() => handleVoiceProfileChange(profile.id)}
                  >
                    <strong>{profile.label}</strong>
                    <small>
                      {disabledForIndian
                        ? 'Disabled for Indian Audio Language'
                        : profile.accentGroup === 'INDIAN'
                          ? (isVoiceEnglish ? 'Indian English voice' : `${selectedVoiceCap?.name_en || 'Indian'} native voice`)
                          : 'US English voice'}
                    </small>
                  </button>
                )
              })}
            </div>

            {autoSwitchNote && (
              <div className="voice-autoswitch-banner" role="status">
                <Info size={14} />
                <span>{autoSwitchNote}</span>
              </div>
            )}

            {previewText && (
              <div className="voice-preview-sample" aria-live="polite">
                <small>Preview ({selectedVoiceCap?.native_name || currentAudioLang} · {FOUR_VOICE_PROFILES.find(v => v.id === voiceProfile)?.label}):</small>
                <p>{previewText}</p>
              </div>
            )}
            {previewError && <p className="inline-error" style={{ margin: '4px 0 0' }}>{previewError}</p>}
          </div>

          <div className="editor-field">
            <span><Mic size={13} /> {t.voice.voiceSearchLangLabel}</span>
            <div className="voice-search-mode-toggle" role="radiogroup" aria-label={t.voice.voiceSearchLangLabel}>
              <button
                type="button"
                className={searchLang === 'auto' ? 'active' : ''}
                onClick={() => setSearchLang('auto')}
              >
                {t.voice.autoDetect} (English & Indian scripts)
              </button>
              <button
                type="button"
                className={searchLang !== 'auto' ? 'active' : ''}
                onClick={() => setSearchLang(currentAudioLang)}
              >
                Prioritize Audio Language ({selectedVoiceCap?.native_name || currentAudioLang})
              </button>
            </div>
          </div>

          <div className="voice-matrix-accordion">
            <button
              type="button"
              className="subtle-button full-button"
              onClick={() => setShowMatrix(prev => !prev)}
            >
              <span>{t.voice.matrixToggle}</span>
              {showMatrix ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
            </button>

            {showMatrix && capabilities && (
              <div className="voice-capability-list">
                <p className="voice-matrix-summary">
                  TTS Provider: <strong>{capabilities.tts_provider_configured}</strong> · {capabilities.constitutional_indian_languages_count} Scheduled Indian Languages + English.
                </p>
                {capabilities.languages.map(lang => (
                  <div className="voice-cap-row" key={lang.code}>
                    <div>
                      <strong>{lang.native_name} <small>({lang.name_en})</small></strong>
                      <small>Scripts: {lang.supported_scripts.join(', ')}</small>
                      <small className="voice-cap-limitation">{lang.known_limitations[0] || lang.notes}</small>
                    </div>
                    <div className="voice-cap-pills">
                      <span className={`cap-badge ${lang.tts.cloud_provider_active ? 'ok' : 'none'}`}>
                        {lang.tts.cloud_provider_active ? 'Natural Audio Ready' : 'Text Only'}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {saveError && <p className="inline-error">{saveError}</p>}

          <div className="editor-actions">
            <button type="button" className="subtle-button" onClick={() => { stopPreview(); onClose() }}>{t.ui.cancel}</button>
            <button type="submit" className="primary-button" disabled={saving}>
              <Check size={15} /> {saving ? 'Saving…' : t.voice.savePreferences}
            </button>
          </div>
        </form>
      </motion.div>
    </motion.div>
  )
}

export { VoiceSettingsModal }
