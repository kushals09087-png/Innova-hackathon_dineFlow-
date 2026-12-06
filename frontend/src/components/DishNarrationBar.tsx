import { useCallback, useEffect, useRef, useState } from 'react'
import { Pause, Play, RotateCcw, Square, Volume2 } from 'lucide-react'
import { api, resolveMediaUrl } from '../api'
import type { TranslationDictionary } from '../i18n'
import type { DishNarrationResponse } from '../types'

let activeGlobalStop: (() => void) | null = null

const MAX_CLIENT_NARRATION_CACHE = 80
const narrationCache = new Map<string, DishNarrationResponse>()
const inflightNarrationRequests = new Map<string, Promise<DishNarrationResponse>>()
const warmedAudioUrls = new Set<string>()

function buildCacheKey(
  slug: string,
  menuItemId: number,
  variantId: number | null,
  itemVersion: string | number,
  lang: string,
  voice: string,
  speed: number,
): string {
  return `${slug}:${menuItemId}:v${variantId ?? 0}:r${itemVersion}:${lang || 'en-IN'}:${voice || 'INDIAN_FEMALE'}:${speed.toFixed(2)}`
}

async function fetchNarrationCached(
  slug: string,
  menuItemId: number,
  variantId: number | null,
  itemVersion: string | number,
  lang: string,
  voice: string,
  speed: number,
): Promise<DishNarrationResponse> {
  const key = buildCacheKey(slug, menuItemId, variantId, itemVersion, lang, voice, speed)
  const hit = narrationCache.get(key)
  if (hit) {
    return hit
  }
  const pending = inflightNarrationRequests.get(key)
  if (pending) {
    return pending
  }
  const params = new URLSearchParams({
    lang: lang || 'en-IN',
    voice_profile: voice || 'INDIAN_FEMALE',
    speed: speed.toFixed(2),
  })
  if (variantId !== null) {
    params.set('variant_id', String(variantId))
  }
  const req = api<DishNarrationResponse>(
    `/public/restaurants/${slug}/menu/items/${menuItemId}/narration?${params.toString()}`,
  )
    .then(data => {
      if (narrationCache.size >= MAX_CLIENT_NARRATION_CACHE) {
        const oldest = narrationCache.keys().next().value
        if (oldest) narrationCache.delete(oldest)
      }
      narrationCache.set(key, data)
      if (data.tts_mode === 'cloud_audio' && data.audio_url) {
        const resolved = resolveMediaUrl(data.audio_url)
        if (resolved && !warmedAudioUrls.has(resolved) && typeof Audio !== 'undefined') {
          warmedAudioUrls.add(resolved)
          const pre = new Audio()
          pre.preload = 'auto'
          pre.src = resolved
        }
      }
      return data
    })
    .finally(() => {
      inflightNarrationRequests.delete(key)
    })
  inflightNarrationRequests.set(key, req)
  return req
}

export function stopAllDishNarrations(): void {
  if (activeGlobalStop) {
    try {
      activeGlobalStop()
    } catch {
      /* ignore cleanup error */
    }
    activeGlobalStop = null
  }
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    window.speechSynthesis.cancel()
  }
}

export function DishNarrationBar({
  slug,
  menuItemId,
  variantId = null,
  itemVersion = 1,
  narrationLang,
  preferredVoice,
  t,
  autoTriggerToken,
  compact = false,
}: {
  slug: string
  menuItemId: number
  variantId?: number | null
  itemVersion?: string | number
  narrationLang: string
  preferredVoice: string
  t: TranslationDictionary
  autoTriggerToken?: number
  compact?: boolean
}) {
  const [narration, setNarration] = useState<DishNarrationResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [playState, setPlayState] = useState<'idle' | 'playing' | 'paused'>('idle')
  const [speed, setSpeed] = useState<number>(1.0)
  const [showTranscript, setShowTranscript] = useState(true)
  const [notice, setNotice] = useState<string | null>(null)

  const audioRef = useRef<HTMLAudioElement | null>(null)
  const mountedRef = useRef(true)
  const playbackSeqRef = useRef(0)

  const stopPlayback = useCallback(() => {
    playbackSeqRef.current += 1
    if (audioRef.current) {
      audioRef.current.pause()
      audioRef.current.currentTime = 0
      audioRef.current.src = ''
      audioRef.current = null
    }
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel()
    }
    setPlayState('idle')
  }, [])

  // Immediately clear stale narration & audio whenever dish, variant, version, language, or voice profile changes
  useEffect(() => {
    mountedRef.current = true
    stopPlayback()
    const key = buildCacheKey(slug, menuItemId, variantId, itemVersion, narrationLang, preferredVoice, speed)
    const cached = narrationCache.get(key) ?? null
    setNarration(cached)
    setNotice(cached?.voice_auto_switched && cached.voice_switch_notice ? cached.voice_switch_notice : null)
    setError('')

    // Warm narration JSON + <audio> buffer quietly in background when modal opens
    if (!compact && !(autoTriggerToken && autoTriggerToken > 0) && !cached) {
      let cancelled = false
      void fetchNarrationCached(slug, menuItemId, variantId, itemVersion, narrationLang, preferredVoice, speed)
        .then(data => {
          if (!cancelled && mountedRef.current) {
            setNarration(data)
            if (data.voice_auto_switched && data.voice_switch_notice) {
              setNotice(data.voice_switch_notice)
            }
          }
        })
        .catch(() => {
          /* keep silent on speculative prefetch errors; explicit Listen surfaces real error */
        })
      return () => {
        cancelled = true
        mountedRef.current = false
        stopPlayback()
      }
    }
    return () => {
      mountedRef.current = false
      stopPlayback()
    }
  }, [slug, menuItemId, variantId, itemVersion, narrationLang, preferredVoice, speed, compact, autoTriggerToken, stopPlayback])

  const loadAndSpeak = useCallback(async (customSpeed?: number) => {
    stopAllDishNarrations()
    const seq = ++playbackSeqRef.current
    setLoading(true)
    setError('')
    setNotice(null)
    try {
      const targetSpeed = customSpeed ?? speed
      const data = await fetchNarrationCached(slug, menuItemId, variantId, itemVersion, narrationLang, preferredVoice, targetSpeed)
      if (!mountedRef.current || seq !== playbackSeqRef.current) {
        return
      }
      setNarration(data)
      setShowTranscript(true)

      if (data.voice_auto_switched && data.voice_switch_notice) {
        setNotice(data.voice_switch_notice)
      }

      // 1. Primary path: play real backend-synthesized language-matched audio track
      if (data.tts_mode === 'cloud_audio' && data.audio_url) {
        const resolvedUrl = resolveMediaUrl(data.audio_url)
        if (resolvedUrl) {
          const el = new Audio(resolvedUrl)
          el.preload = 'auto'
          el.playbackRate = targetSpeed
          audioRef.current = el
          activeGlobalStop = stopPlayback
          el.onended = () => {
            if (mountedRef.current) setPlayState('idle')
          }
          el.onerror = () => {
            if (mountedRef.current) {
              setPlayState('idle')
              setError('Could not play generated audio track; showing verified text below.')
            }
          }
          await el.play()
          if (!mountedRef.current || seq !== playbackSeqRef.current) {
            el.pause()
            return
          }
          setPlayState('playing')
          return
        }
      }

      // 2. Matching English-only fallback if browser has genuine en voice
      const isEnglishTarget = data.language_code === 'en' || data.language_code === 'en-IN' || data.language_code === 'en-US'
      if (
        isEnglishTarget
        && data.tts_mode === 'browser_matching_voice'
        && typeof window !== 'undefined'
        && 'speechSynthesis' in window
      ) {
        const enVoices = window.speechSynthesis.getVoices().filter(v => (v.lang || '').toLowerCase().startsWith('en'))
        if (enVoices.length > 0) {
          const utter = new SpeechSynthesisUtterance(data.transcript)
          utter.voice = enVoices[0]
          utter.lang = data.bcp47
          utter.rate = targetSpeed
          activeGlobalStop = stopPlayback
          utter.onend = () => setPlayState('idle')
          utter.onerror = () => setPlayState('idle')
          window.speechSynthesis.cancel()
          window.speechSynthesis.speak(utter)
          setPlayState('playing')
          return
        }
      }

      // 3. Honest fallback when a lower-resource language lacks provider support (NEVER English fallback for Indic!)
      setPlayState('idle')
      setNotice(data.quality_notice || t.voice.noMatchingVoice)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setLoading(false)
    }
  }, [slug, menuItemId, narrationLang, preferredVoice, speed, stopPlayback, t.voice.noMatchingVoice])

  useEffect(() => {
    if (autoTriggerToken && autoTriggerToken > 0) {
      void loadAndSpeak()
    }
    // Trigger explicitly when customer clicks the card speaker button
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoTriggerToken])

  const togglePauseResume = () => {
    if (audioRef.current) {
      if (playState === 'playing') {
        audioRef.current.pause()
        setPlayState('paused')
      } else if (playState === 'paused') {
        void audioRef.current.play()
        setPlayState('playing')
      }
      return
    }
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      if (playState === 'playing') {
        window.speechSynthesis.pause()
        setPlayState('paused')
      } else if (playState === 'paused') {
        window.speechSynthesis.resume()
        setPlayState('playing')
      }
    }
  }

  const handleSpeedChange = (nextSpeed: number) => {
    setSpeed(nextSpeed)
    if (audioRef.current) {
      audioRef.current.playbackRate = nextSpeed
    } else if (playState !== 'idle') {
      void loadAndSpeak(nextSpeed)
    }
  }

  return (
    <div className={`dish-narration-bar elderly-friendly ${compact ? 'compact' : ''}`} role="region" aria-label={t.voice.listenToDish}>
      <div className="narration-top-row">
        <div className="narration-identity">
          <Volume2 size={18} />
          <span>{t.voice.listenToDish}</span>
          {playState === 'playing' && (
            <span className="audio-wave" aria-hidden="true">
              <i /><i /><i />
            </span>
          )}
        </div>

        <div className="narration-controls">
          {playState === 'idle' ? (
            <button
              type="button"
              className="narration-btn primary large-tap"
              disabled={loading}
              onClick={() => void loadAndSpeak()}
            >
              <Play size={15} /> {loading ? 'Loading audio…' : narration ? t.voice.replay : t.voice.play}
            </button>
          ) : (
            <>
              <button type="button" className="narration-btn large-tap" onClick={togglePauseResume}>
                {playState === 'playing' ? <><Pause size={14} /> {t.voice.pause}</> : <><Play size={14} /> {t.voice.resume}</>}
              </button>
              <button type="button" className="narration-btn stop large-tap" onClick={stopPlayback}>
                <Square size={13} /> {t.voice.stop}
              </button>
              <button type="button" className="narration-btn" onClick={() => void loadAndSpeak()}>
                <RotateCcw size={13} />
              </button>
            </>
          )}

          <select
            className="narration-select"
            aria-label={t.voice.speed}
            value={speed}
            onChange={e => handleSpeedChange(Number(e.target.value))}
          >
            {[0.85, 1.0, 1.15, 1.25].map(rate => (
              <option key={rate} value={rate}>{rate}×</option>
            ))}
          </select>

          {narration && (
            <button
              type="button"
              className="narration-btn subtle"
              onClick={() => setShowTranscript(prev => !prev)}
            >
              {t.voice.transcriptToggle}
            </button>
          )}
        </div>
      </div>

      {notice && <p className="narration-notice">{notice}</p>}
      {error && <p className="inline-error" style={{ margin: '6px 0 0' }}>{error}</p>}

      {showTranscript && narration && (
        <div className="narration-transcript readable" aria-live="polite">
          <small>
            {narration.language_name}
            {narration.variant_label ? ` · ${narration.variant_label}` : ''}
            {' · '}
            {narration.voice_profile.replace('_', ' ')}
          </small>
          <p>{narration.transcript}</p>
        </div>
      )}
    </div>
  )
}
