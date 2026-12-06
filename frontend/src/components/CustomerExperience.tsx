import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import {
  ArrowLeft, ArrowRight, Award, BellRing, Check, ChevronDown, CircleUserRound, ClipboardList,
  Clock3, CupSoda, Flame, IceCreamCone, Leaf, LogOut, MessageSquareText, Mic, Minus, Plus, QrCode,
  ReceiptText, Search, Send, ShieldCheck, ShoppingBag, ShoppingCart, Sparkles, Square, Star, Volume2, X,
} from 'lucide-react'
import {
  api, cartKey, clearAuth, clearCustomerState, DEFAULT_RESTAURANT_SLUG,
  distributeByWeightsPaise, distributeEqualPaise, formatRestaurantLoadError,
  getOrCreateGuestToken, getSavedUser, getToken, loadCustomerState, loadGuestPrefsCache,
  money, rotateGuestToken, saveAuth, saveCustomerState, saveGuestPrefsCache,
} from '../api'
import { BRAND_ASSETS } from '../brandConfig'
import { LANGUAGE_OPTIONS, mapApiLangToUi, mapUiLangToBcp47, type SupportedLanguage, type TranslationDictionary, useDineFlowLanguage } from '../i18n'
import type {
  BillSummary, CustomerVoicePreferences, DiningSession, DishReview,
  MealPeriodConfig, MenuCategory, MenuItem, MenuItemVariant, MenuResponse,
  MultilingualSearchResponse, Restaurant, ServiceRequest, VoiceCapabilitiesResponse,
} from '../types'
import { markIntroCompletedInSession, shouldShowInitialIntro } from '../utils/introState'
import { BrandBanner, BrandMark, FoodVisual, prefetchDetailImage } from './BrandMark'
import { CustomerLanguageControls } from './CustomerLanguageControls'
import { type CustomerRealtimeEvent, useCustomerRealtime } from './CustomerRealtimeHook'
import { DishNarrationBar, stopAllDishNarrations } from './DishNarrationBar'
import type { QuickAssistType } from './QuickAssistDrawer'
import { SplashScreen } from './SplashScreen'

const LiveTrackDrawer = lazy(() => import('./LiveTrackDrawer').then(m => ({ default: m.LiveTrackDrawer })))
const QuickAssistDrawer = lazy(() => import('./QuickAssistDrawer').then(m => ({ default: m.QuickAssistDrawer })))
const VoiceSettingsModal = lazy(() => import('./VoiceSettingsModal'))

let cachedVoiceCapabilities: VoiceCapabilitiesResponse | null = null
const MENU_CLIENT_TTL_MS = 15_000

type FocusView = 'VEG' | 'NON_VEG' | 'BEVERAGES' | 'DESSERTS'

type CartEntryMeta = {
  itemId: number
  variantId: number | null
  variantLabel: string
  unitPricePaise: number | null
}

function getDefaultVariant(item: MenuItem): MenuItemVariant | null {
  const vars = item.variants || []
  if (vars.length === 0) return null
  const avail = vars.filter(v => v.is_available)
  const pool = avail.length > 0 ? avail : vars
  return pool.find(v => v.is_default) || pool[0] || null
}

function formatCardPrice(item: MenuItem, activeVariant: MenuItemVariant | null): string {
  const vars = item.variants || []
  if (vars.length > 0) {
    const priced = vars.map(v => v.price_paise).filter((p): p is number => p !== null)
    const distinct = Array.from(new Set(priced))
    if (distinct.length > 1) {
      return vars
        .map(v => `${v.label.split(' ')[0]} ₹${Math.round((v.price_paise ?? 0) / 100)}`)
        .join(' / ')
    }
  }
  return money(activeVariant?.price_paise ?? item.price_paise)
}

function FloatingFoods({ type }: { type: 'VEG' | 'NON_VEG' }) {
  const tokens = type === 'VEG'
    ? [
        { img: '/food-images/thumbs/paneer-tikka.webp', x: '74%', y: '10%', d: '0s', size: 68 },
        { img: '/food-images/thumbs/masala-dosa.webp', x: '80%', y: '60%', d: '1.3s', size: 62 },
        { img: '/food-images/thumbs/idli-sambar-2-pcs.webp', x: '66%', y: '68%', d: '.6s', size: 54 },
      ]
    : [
        { img: '/food-images/thumbs/chicken-tikka.webp', x: '74%', y: '10%', d: '.3s', size: 68 },
        { img: '/food-images/thumbs/hyderabadi-chicken-dum-biryani.webp', x: '80%', y: '60%', d: '1.1s', size: 62 },
        { img: '/food-images/thumbs/butter-chicken.webp', x: '66%', y: '68%', d: '.7s', size: 54 },
      ]
  return (
    <div className="floating-foods" aria-hidden="true">
      {tokens.map((item, idx) => (
        <span
          key={idx}
          className="floating-photo-orb"
          style={{ left: item.x, top: item.y, width: item.size, height: item.size, animationDelay: item.d }}
        >
          <img src={item.img} alt="" width={item.size} height={item.size} loading="lazy" decoding="async" />
        </span>
      ))}
    </div>
  )
}

const DEFAULT_VOICE_PREFS: CustomerVoicePreferences = {
  system_language: 'en-IN',
  voice_language: 'en-IN',
  voice_profile: 'INDIAN_FEMALE',
  ui_language: 'en-IN',
  voice_search_language: 'auto',
  narration_language: 'en-IN',
  narration_voice: 'INDIAN_FEMALE',
}

function normalisePrefsShape(raw: CustomerVoicePreferences): CustomerVoicePreferences {
  const sys = raw.system_language || raw.ui_language || 'en-IN'
  const voice = raw.voice_language || raw.narration_language || 'en-IN'
  const prof = raw.voice_profile || raw.narration_voice || 'INDIAN_FEMALE'
  return {
    ...raw,
    system_language: sys,
    voice_language: voice,
    voice_profile: prof,
    ui_language: sys,
    narration_language: voice,
    narration_voice: prof,
  }
}

export function CustomerExperience() {
  const { slug: routeSlug } = useParams()
  const slug = (routeSlug || DEFAULT_RESTAURANT_SLUG).trim() || DEFAULT_RESTAURANT_SLUG
  const [showSplash, setShowSplash] = useState<boolean>(() => shouldShowInitialIntro())
  const [restaurant, setRestaurant] = useState<Restaurant | null>(null)
  const [loadingRestaurant, setLoadingRestaurant] = useState(true)
  const [phase, setPhase] = useState<'entry' | 'table' | 'categories' | 'menu'>('entry')
  const [tableNumber, setTableNumber] = useState('')
  const [name, setName] = useState('')
  const [identifier, setIdentifier] = useState('')
  const [otp, setOtp] = useState('')
  const [debugOtp, setDebugOtp] = useState<string | null>(null)
  const [otpSent, setOtpSent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [menuLoading, setMenuLoading] = useState(false)
  const [error, setError] = useState('')
  const [customerName, setCustomerName] = useState('')
  const [session, setSession] = useState<DiningSession | null>(null)
  const [foodType, setFoodType] = useState<'VEG' | 'NON_VEG'>('VEG')
  const [focusView, setFocusView] = useState<FocusView>('VEG')
  const [categories, setCategories] = useState<MenuCategory[]>([])
  const [selectedCategoryId, setSelectedCategoryId] = useState<number | null>(null)
  const [items, setItems] = useState<MenuItem[]>([])
  const [activePeriod, setActivePeriod] = useState<MealPeriodConfig | null>(null)
  const [nextPeriod, setNextPeriod] = useState<MealPeriodConfig | null>(null)
  const [isTransition, setIsTransition] = useState(false)
  const [transitionMessage, setTransitionMessage] = useState<string | null>(null)
  const [allergyNote, setAllergyNote] = useState<string>(BRAND_ASSETS.allergyNote)
  const [restaurantTimezone, setRestaurantTimezone] = useState('Asia/Kolkata')
  const [itemCatalog, setItemCatalog] = useState<Record<number, MenuItem>>({})
  const [selectedVariantByItem, setSelectedVariantByItem] = useState<Record<number, number>>({})
  const [selectedDish, setSelectedDish] = useState<MenuItem | null>(null)
  const [dishAutoPlayToken, setDishAutoPlayToken] = useState(0)
  const [search, setSearch] = useState('')
  const [remoteSearchIds, setRemoteSearchIds] = useState<number[] | null>(null)
  const [isListening, setIsListening] = useState(false)
  const [voiceSearchNotice, setVoiceSearchNotice] = useState('')
  const [voiceSettingsOpen, setVoiceSettingsOpen] = useState(false)
  const [voiceCapabilities, setVoiceCapabilities] = useState<VoiceCapabilitiesResponse | null>(() => cachedVoiceCapabilities)
  const [isOffline, setIsOffline] = useState<boolean>(() => typeof navigator !== 'undefined' && navigator.onLine === false)
  const [restaurantReloadTick, setRestaurantReloadTick] = useState(0)
  const menuCacheRef = useRef<Map<string, { menu: MenuResponse; at: number }>>(new Map())
  const secondsUntilChangeRef = useRef(0)
  const [voicePrefs, setVoicePrefs] = useState<CustomerVoicePreferences>(() => {
    const cached = loadGuestPrefsCache<CustomerVoicePreferences>()
    return cached ? normalisePrefsShape(cached) : DEFAULT_VOICE_PREFS
  })
  const voicePrefsRef = useRef<CustomerVoicePreferences>(voicePrefs)
  voicePrefsRef.current = voicePrefs
  const guestCustomizedRef = useRef(false)
  const menuAbortRef = useRef<AbortController | null>(null)
  const recognitionRef = useRef<{ stop: () => void; abort?: () => void } | null>(null)
  const [cart, setCart] = useState<Record<string, number>>({})
  const [cartMeta, setCartMeta] = useState<Record<string, CartEntryMeta>>({})
  const [customerNote, setCustomerNote] = useState('')
  const [cartOpen, setCartOpen] = useState(false)
  const [billOpen, setBillOpen] = useState(false)
  const [ordersOpen, setOrdersOpen] = useState(false)
  const [quickAssistOpen, setQuickAssistOpen] = useState(false)
  const [highlightOrderId, setHighlightOrderId] = useState<number | null>(null)
  const [realtimeTick, setRealtimeTick] = useState(0)
  const [serviceRequests, setServiceRequests] = useState<ServiceRequest[]>([])
  const [accountMenuOpen, setAccountMenuOpen] = useState(false)
  const [toast, setToast] = useState('')
  const [waiterRequestSent, setWaiterRequestSent] = useState(false)
  const [waiterRequestId, setWaiterRequestId] = useState<number | null>(null)
  const [waiterStatus, setWaiterStatus] = useState('')
  const [orderMessage, setOrderMessage] = useState('')
  const [orderRequestKey, setOrderRequestKey] = useState<string | null>(null)
  const toastTimerRef = useRef<number | null>(null)
  const { lang, setLanguage, t } = useDineFlowLanguage()
  const systemApiLang = useMemo(
    () => LANGUAGE_OPTIONS.find(o => o.code === lang)?.apiCode || 'en-IN',
    [lang],
  )
  const activeVoiceLangCode = voicePrefs.voice_language || voicePrefs.narration_language || 'en-IN'
  const activeVoiceProfile = voicePrefs.voice_profile || voicePrefs.narration_voice || 'INDIAN_FEMALE'
  const activeVoiceCap = useMemo(
    () => voiceCapabilities?.languages.find(l => l.code === activeVoiceLangCode),
    [voiceCapabilities, activeVoiceLangCode],
  )

  const applyUiLanguage = useCallback((uiCode: string) => {
    setLanguage(mapApiLangToUi(uiCode))
  }, [setLanguage])

  const loadVoicePreferences = useCallback(async () => {
    if (getToken() && getSavedUser()?.role === 'CUSTOMER') {
      try {
        const prefs = await api<CustomerVoicePreferences>('/customer/voice-preferences', {}, true)
        const normalised = normalisePrefsShape(prefs)
        if (!normalised.updated_at && guestCustomizedRef.current) {
          const guest = voicePrefsRef.current
          const migrated = await api<CustomerVoicePreferences>('/customer/voice-preferences', {
            method: 'PUT',
            body: JSON.stringify({
              system_language: guest.system_language || guest.ui_language,
              voice_language: guest.voice_language || guest.narration_language,
              voice_profile: guest.voice_profile || guest.narration_voice,
              voice_search_language: guest.voice_search_language,
            }),
          }, true)
          const savedNorm = normalisePrefsShape(migrated)
          setVoicePrefs(savedNorm)
          applyUiLanguage(savedNorm.system_language || savedNorm.ui_language)
          return
        }
        setVoicePrefs(normalised)
        applyUiLanguage(normalised.system_language || normalised.ui_language)
      } catch {
        /* Preserve local preference if offline. */
      }
      return
    }
    try {
      const guestToken = getOrCreateGuestToken()
      const guestPrefs = await api<CustomerVoicePreferences>(
        `/public/guest-preferences?restaurant_slug=${encodeURIComponent(slug)}`,
        { headers: { 'X-Guest-Token': guestToken } },
      )
      const norm = normalisePrefsShape(guestPrefs)
      setVoicePrefs(norm)
      saveGuestPrefsCache(norm)
      applyUiLanguage(norm.system_language || norm.ui_language)
    } catch {
      /* Preserve sessionStorage cache cleanly. */
    }
  }, [applyUiLanguage, slug])

  const showToast = useCallback((message: string) => {
    if (toastTimerRef.current !== null) {
      window.clearTimeout(toastTimerRef.current)
    }
    setToast(message)
    toastTimerRef.current = window.setTimeout(() => {
      setToast('')
      toastTimerRef.current = null
    }, 2600)
  }, [])

  const persistVoicePreferences = async (next: CustomerVoicePreferences, uiLang: SupportedLanguage) => {
    const cleanNext = normalisePrefsShape(next)
    if (getToken() && getSavedUser()?.role === 'CUSTOMER') {
      const saved = await api<CustomerVoicePreferences>('/customer/voice-preferences', {
        method: 'PUT',
        body: JSON.stringify({
          system_language: cleanNext.system_language,
          voice_language: cleanNext.voice_language,
          voice_profile: cleanNext.voice_profile,
          ui_language: cleanNext.ui_language,
          narration_language: cleanNext.narration_language,
          narration_voice: cleanNext.narration_voice,
          voice_search_language: cleanNext.voice_search_language,
        }),
      }, true)
      const normSaved = normalisePrefsShape(saved)
      setVoicePrefs(normSaved)
      setLanguage(mapApiLangToUi(normSaved.system_language || normSaved.ui_language))
      if (normSaved.voice_auto_switched && normSaved.switch_notice) {
        showToast(normSaved.switch_notice)
        return
      }
      showToast(t.voice.savedFeedback)
      return
    }

    guestCustomizedRef.current = true
    const saved = await api<CustomerVoicePreferences>(
      `/public/guest-preferences?restaurant_slug=${encodeURIComponent(slug)}`,
      {
        method: 'PUT',
        headers: { 'X-Guest-Token': getOrCreateGuestToken() },
        body: JSON.stringify({
          system_language: cleanNext.system_language,
          voice_language: cleanNext.voice_language,
          voice_profile: cleanNext.voice_profile,
          ui_language: cleanNext.ui_language,
          narration_language: cleanNext.narration_language,
          narration_voice: cleanNext.narration_voice,
          voice_search_language: cleanNext.voice_search_language,
        }),
      },
    )
    const normSaved = normalisePrefsShape(saved)
    setVoicePrefs(normSaved)
    saveGuestPrefsCache(normSaved)
    setLanguage(uiLang)
    if (normSaved.voice_auto_switched && normSaved.switch_notice) {
      showToast(normSaved.switch_notice)
      return
    }
    showToast(t.voice.savedFeedback)
  }

  // Switching System Language MUST update ONLY UI/written language and NEVER touch Voice Language or Voice Profile.
  const handleSystemLanguageSwitch = (code: SupportedLanguage) => {
    const opt = LANGUAGE_OPTIONS.find(o => o.code === code)
    const mappedSys = opt?.apiCode || (code === 'en' ? 'en-IN' : code)
    const cur = voicePrefsRef.current
    const preservedVoiceLang = cur.voice_language || cur.narration_language || 'en-IN'
    const preservedVoiceProfile = cur.voice_profile || cur.narration_voice || 'INDIAN_FEMALE'

    const nextPrefs: CustomerVoicePreferences = {
      ...cur,
      system_language: mappedSys,
      ui_language: mappedSys,
      voice_language: preservedVoiceLang,
      narration_language: preservedVoiceLang,
      voice_profile: preservedVoiceProfile,
      narration_voice: preservedVoiceProfile,
    }
    setLanguage(code)
    setVoicePrefs(nextPrefs)
    if (!getToken() || getSavedUser()?.role !== 'CUSTOMER') {
      guestCustomizedRef.current = true
      saveGuestPrefsCache(nextPrefs)
      void api<CustomerVoicePreferences>(
        `/public/guest-preferences?restaurant_slug=${encodeURIComponent(slug)}`,
        {
          method: 'PUT',
          headers: { 'X-Guest-Token': getOrCreateGuestToken() },
          body: JSON.stringify({ system_language: mappedSys }),
        },
      )
        .then(saved => {
          const norm = normalisePrefsShape(saved)
          setVoicePrefs(norm)
          saveGuestPrefsCache(norm)
        })
        .catch(() => {})
    } else {
      void api<CustomerVoicePreferences>('/customer/voice-preferences', {
        method: 'PUT',
        body: JSON.stringify({ system_language: mappedSys }),
      }, true)
        .then(saved => setVoicePrefs(normalisePrefsShape(saved)))
        .catch(() => {})
    }

    const voiceLabel = voiceCapabilities?.languages.find(l => l.code === preservedVoiceLang)?.native_name || preservedVoiceLang
    showToast(`System: ${opt?.nativeLabel || code} · Audio stays ${voiceLabel}`)
    if (phase === 'menu') {
      void fetchMenuForView(focusView, true, mappedSys, true).catch(() => {})
    }
  }

  // Switching Audio Language MUST update ONLY spoken voice preference and NEVER touch System Language.
  const handleAudioLanguageSwitch = (nextVoiceCode: string) => {
    stopAllDishNarrations()
    const cur = voicePrefsRef.current
    const preservedSysLang = systemApiLang || cur.system_language || cur.ui_language || 'en-IN'
    const low = nextVoiceCode.toLowerCase()
    const isEnglishAudio = low === 'en' || low === 'en-in' || low === 'en-us'
    let nextProfile = cur.voice_profile || cur.narration_voice || 'INDIAN_FEMALE'
    let switchMsg: string | null = null
    if (!isEnglishAudio && (nextProfile === 'US_MALE' || nextProfile === 'US_FEMALE')) {
      nextProfile = nextProfile === 'US_MALE' ? 'INDIAN_MALE' : 'INDIAN_FEMALE'
      const langName = voiceCapabilities?.languages.find(l => l.code === nextVoiceCode)?.name_en || nextVoiceCode
      switchMsg = `Audio adjusted to ${nextProfile === 'INDIAN_MALE' ? 'Indian Male' : 'Indian Female'} for ${langName}.`
    }

    const nextPrefs: CustomerVoicePreferences = {
      ...cur,
      system_language: preservedSysLang,
      ui_language: preservedSysLang,
      voice_language: nextVoiceCode,
      narration_language: nextVoiceCode,
      voice_profile: nextProfile,
      narration_voice: nextProfile,
      voice_auto_switched: Boolean(switchMsg),
      switch_notice: switchMsg,
    }
    setVoicePrefs(nextPrefs)

    if (!getToken() || getSavedUser()?.role !== 'CUSTOMER') {
      guestCustomizedRef.current = true
      saveGuestPrefsCache(nextPrefs)
      void api<CustomerVoicePreferences>(
        `/public/guest-preferences?restaurant_slug=${encodeURIComponent(slug)}`,
        {
          method: 'PUT',
          headers: { 'X-Guest-Token': getOrCreateGuestToken() },
          body: JSON.stringify({ voice_language: nextVoiceCode, voice_profile: nextProfile }),
        },
      )
        .then(saved => {
          const norm = normalisePrefsShape(saved)
          setVoicePrefs(norm)
          saveGuestPrefsCache(norm)
        })
        .catch(() => {})
    } else {
      void api<CustomerVoicePreferences>('/customer/voice-preferences', {
        method: 'PUT',
        body: JSON.stringify({ voice_language: nextVoiceCode, voice_profile: nextProfile }),
      }, true)
        .then(saved => setVoicePrefs(normalisePrefsShape(saved)))
        .catch(() => {})
    }

    const voiceLabel = voiceCapabilities?.languages.find(l => l.code === nextVoiceCode)?.native_name || nextVoiceCode
    const sysLabel = LANGUAGE_OPTIONS.find(o => o.code === lang)?.nativeLabel || lang
    showToast(switchMsg || `Audio: ${voiceLabel} · System stays ${sysLabel}`)
  }

  const handleSplashComplete = useCallback(() => {
    markIntroCompletedInSession()
    setShowSplash(false)
  }, [])

  useEffect(() => {
    return () => {
      if (toastTimerRef.current !== null) window.clearTimeout(toastTimerRef.current)
    }
  }, [])

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      if (voiceSettingsOpen) setVoiceSettingsOpen(false)
      else if (accountMenuOpen) setAccountMenuOpen(false)
      else if (selectedDish) { stopAllDishNarrations(); setSelectedDish(null) }
      else if (cartOpen) setCartOpen(false)
      else if (billOpen) setBillOpen(false)
      else if (ordersOpen) setOrdersOpen(false)
      else if (quickAssistOpen) setQuickAssistOpen(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [voiceSettingsOpen, accountMenuOpen, selectedDish, cartOpen, billOpen, ordersOpen, quickAssistOpen])

  const applyMenuPayload = useCallback((menu: MenuResponse, view?: FocusView) => {
    setActivePeriod(menu.active_period)
    setNextPeriod(menu.next_period)
    setIsTransition(Boolean(menu.is_transition))
    setTransitionMessage(menu.transition_message || null)
    if (menu.allergy_note) setAllergyNote(menu.allergy_note)
    secondsUntilChangeRef.current = menu.seconds_until_change
    setRestaurantTimezone(menu.timezone)
    if (view) {
      setCategories(menu.categories)
      setItems(menu.items)
      setItemCatalog(prev => {
        const next = { ...prev }
        for (const item of menu.items) next[item.id] = item
        return next
      })
      setSelectedVariantByItem(prev => {
        const next = { ...prev }
        for (const item of menu.items) {
          if (!next[item.id]) {
            const defVar = getDefaultVariant(item)
            if (defVar) next[item.id] = defVar.id
          }
        }
        return next
      })
      setSelectedDish(prev => {
        if (!prev) return null
        return menu.items.find(it => it.id === prev.id) || prev
      })
    }
  }, [])

  const fetchMenuForView = useCallback(async (
    view?: FocusView,
    silent = false,
    langOverride?: string,
    force = false,
  ) => {
    const effectiveLang = langOverride || systemApiLang
    const cacheKey = `${slug}:${view || 'ALL'}:${effectiveLang}`
    const cached = menuCacheRef.current.get(cacheKey)
    if (!force && cached) {
      applyMenuPayload(cached.menu, view)
      if (Date.now() - cached.at < MENU_CLIENT_TTL_MS) {
        return cached.menu
      }
      silent = true
    }

    if (view && menuAbortRef.current) {
      menuAbortRef.current.abort()
    }
    const controller = view ? new AbortController() : null
    if (controller) menuAbortRef.current = controller
    if (!silent && !cached) setMenuLoading(true)
    try {
      const params = new URLSearchParams()
      if (view === 'VEG' || view === 'NON_VEG') params.set('food_type', view)
      else if (view === 'BEVERAGES' || view === 'DESSERTS') params.set('category_name', view)
      params.set('lang', effectiveLang)
      const menu = await api<MenuResponse>(
        `/public/restaurants/${slug}/menu?${params.toString()}`,
        controller ? { signal: controller.signal } : {},
      )
      if (controller?.signal.aborted) return menu
      menuCacheRef.current.set(cacheKey, { menu, at: Date.now() })
      applyMenuPayload(menu, view)
      return menu
    } catch (e) {
      if ((e as { name?: string })?.name === 'AbortError') return undefined as unknown as MenuResponse
      throw e
    } finally {
      if (!silent && (!controller || !controller.signal.aborted)) setMenuLoading(false)
    }
  }, [slug, systemApiLang, applyMenuPayload])

  const openCategory = useCallback(async (view: FocusView) => {
    setError('')
    setSearch('')
    setRemoteSearchIds(null)
    setSelectedCategoryId(null)
    setFocusView(view)
    setFoodType(view === 'NON_VEG' ? 'NON_VEG' : 'VEG')
    setPhase('menu')
    try {
      await fetchMenuForView(view, false)
    } catch (e) {
      setError((e as Error).message)
    }
  }, [fetchMenuForView])

  const initMountRef = useRef({ fetchMenuForView, loadVoicePreferences })
  initMountRef.current = { fetchMenuForView, loadVoicePreferences }

  useEffect(() => {
    const onOnline = () => setIsOffline(false)
    const onOffline = () => setIsOffline(true)
    window.addEventListener('online', onOnline)
    window.addEventListener('offline', onOffline)
    return () => {
      window.removeEventListener('online', onOnline)
      window.removeEventListener('offline', onOffline)
    }
  }, [])

  useEffect(() => {
    let active = true
    const controller = new AbortController()
    setLoadingRestaurant(true)
    setError('')
    if (!cachedVoiceCapabilities) {
      void api<VoiceCapabilitiesResponse>('/public/voice/capabilities', { signal: controller.signal })
        .then(caps => {
          cachedVoiceCapabilities = caps
          if (active) setVoiceCapabilities(caps)
        })
        .catch(() => {})
    }
    void initMountRef.current.loadVoicePreferences()
    api<Restaurant>(`/public/restaurants/${encodeURIComponent(slug)}`, { signal: controller.signal })
      .then(async (rest) => {
        if (!active) return
        setRestaurant(rest)
        setRestaurantTimezone(rest.timezone || 'Asia/Kolkata')
        const savedUser = getSavedUser()
        const savedSnapshot = loadCustomerState(slug)
        if (getToken() && savedUser?.role === 'CUSTOMER' && savedSnapshot?.session) {
          setCustomerName(savedSnapshot.customerName)
          setTableNumber(savedSnapshot.tableNumber)
          setSession(savedSnapshot.session)
          setFoodType(savedSnapshot.foodType)
          const restoredView: FocusView = savedSnapshot.focusView || savedSnapshot.foodType || 'VEG'
          setFocusView(restoredView)
          setCart(savedSnapshot.cart || {})
          setCartMeta(savedSnapshot.cartVariants || {})
          setItemCatalog(savedSnapshot.itemCatalog || {})
          setWaiterRequestId(savedSnapshot.waiterRequestId ?? null)
          setWaiterRequestSent(Boolean(savedSnapshot.waiterRequestSent))
          setWaiterStatus(savedSnapshot.waiterStatus || '')
          const restoredPhase = savedSnapshot.phase === 'menu' ? 'menu' : 'categories'
          setPhase(restoredPhase)

          // Run session validation and single menu fetch concurrently without double menu loading
          const billCheck = api<BillSummary>(`/customer/sessions/${savedSnapshot.session.id}/bill`, { signal: controller.signal }, true)
          const menuInit = restoredPhase === 'menu'
            ? initMountRef.current.fetchMenuForView(restoredView, true)
            : initMountRef.current.fetchMenuForView(undefined, true)
          void menuInit.catch(() => {})
          try {
            await billCheck
          } catch {
            if (!active) return
            clearCustomerState(slug)
            setSession(null)
            setPhase('table')
          }
        } else {
          void initMountRef.current.fetchMenuForView(undefined, true).catch(() => { /* Period banner optional */ })
        }
      })
      .catch((e: unknown) => {
        if ((e as { name?: string })?.name === 'AbortError') return
        if (active) {
          setError(formatRestaurantLoadError(e, slug))
        }
      })
      .finally(() => {
        if (active) setLoadingRestaurant(false)
      })
    const refreshTimer = window.setInterval(() => {
      if (typeof document === 'undefined' || document.visibilityState === 'visible') {
        void api<Restaurant>(`/public/restaurants/${encodeURIComponent(slug)}`).then(setRestaurant).catch(() => {})
      }
    }, 90_000)
    return () => {
      active = false
      controller.abort()
      window.clearInterval(refreshTimer)
    }
  }, [slug, restaurantReloadTick])

  // Automatic meal-period boundary timer + WS-aware slow sync (zero double-fetch on navigation)
  useEffect(() => {
    if (phase !== 'menu' && phase !== 'categories') return
    const targetView = phase === 'menu' ? focusView : undefined
    const sec = secondsUntilChangeRef.current
    const boundaryMs = sec > 0 ? Math.min(Math.max(sec + 1, 5), 1800) * 1000 : 60_000
    const boundaryTimer = window.setTimeout(() => {
      void fetchMenuForView(targetView, true, undefined, true).catch(() => {})
    }, boundaryMs)
    const heartbeatTimer = window.setInterval(() => {
      if (typeof document === 'undefined' || document.visibilityState === 'visible') {
        void fetchMenuForView(targetView, true, undefined, true).catch(() => {})
      }
    }, 60_000)
    return () => {
      window.clearTimeout(boundaryTimer)
      window.clearInterval(heartbeatTimer)
    }
  }, [phase, focusView, fetchMenuForView])

  useEffect(() => {
    if (!session || phase === 'entry' || phase === 'table') return
    saveCustomerState(slug, {
      customerName,
      tableNumber,
      session,
      foodType,
      focusView,
      phase,
      cart,
      cartVariants: cartMeta,
      itemCatalog,
      waiterRequestId,
      waiterRequestSent,
      waiterStatus,
    })
  }, [slug, session, phase, customerName, tableNumber, foodType, focusView, cart, cartMeta, itemCatalog, waiterRequestId, waiterRequestSent, waiterStatus])

  const leaveSession = () => {
    stopAllDishNarrations()
    clearCustomerState(slug)
    clearAuth()
    rotateGuestToken()
    guestCustomizedRef.current = false
    setLanguage('en')
    setVoicePrefs(DEFAULT_VOICE_PREFS)
    setAccountMenuOpen(false)
    setSession(null)
    setCustomerName('')
    setTableNumber('')
    setSelectedCategoryId(null)
    setSelectedDish(null)
    setSearch('')
    setRemoteSearchIds(null)
    setServiceRequests([])
    setCart({})
    setCartMeta({})
    setCustomerNote('')
    setItemCatalog({})
    setWaiterRequestId(null)
    setWaiterRequestSent(false)
    setWaiterStatus('')
    setOrderMessage('')
    setOtp('')
    setOtpSent(false)
    setDebugOtp(null)
    setPhase('entry')
  }

  const requestOtp = async () => {
    setError('')
    if (!name.trim() || !identifier.trim()) {
      setError('Enter your full name and phone number or email address.')
      return
    }
    setBusy(true)
    try {
      const result = await api<{ message: string; debug_otp?: string }>('/auth/customer/request-otp', {
        method: 'POST',
        body: JSON.stringify({ name: name.trim(), identifier: identifier.trim() }),
      })
      setDebugOtp(result.debug_otp || null)
      setOtpSent(true)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const verifyOtp = async () => {
    setError('')
    setBusy(true)
    try {
      const auth = await api<{ access_token: string; name: string; role: string }>('/auth/customer/verify-otp', {
        method: 'POST',
        body: JSON.stringify({ identifier: identifier.trim(), code: otp.trim() }),
      })
      saveAuth(auth.access_token, { name: auth.name, role: auth.role })
      setCustomerName(auth.name)
      void loadVoicePreferences()
      setPhase('table')
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const confirmTableSeat = async () => {
    setError('')
    if (!tableNumber.trim()) {
      setError('Please enter your table number.')
      return
    }
    setBusy(true)
    try {
      const check = await api<{ valid: boolean; table_number: string; message: string }>(
        `/public/restaurants/${slug}/tables/${encodeURIComponent(tableNumber.trim())}/validate`,
      )
      if (!check.valid) throw new Error(check.message)
      const dining = await api<DiningSession>('/customer/sessions', {
        method: 'POST',
        body: JSON.stringify({ restaurant_slug: slug, table_number: check.table_number }),
      }, true)
      setTableNumber(dining.table_number)
      setSession(dining)
      setPhase('categories')
      void fetchMenuForView(undefined, true).catch(() => {})
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const visibleCategories = useMemo(
    () => categories.filter(c => c.food_type === 'BOTH' || c.food_type === foodType),
    [categories, foodType],
  )

  // Multilingual backend database search synchronization
  useEffect(() => {
    const trimmed = search.trim()
    if (!trimmed) {
      setRemoteSearchIds(null)
      return
    }
    let cancelled = false
    const timer = window.setTimeout(() => {
      const qs = new URLSearchParams({
        q: trimmed,
        lang: voicePrefs.voice_search_language || 'auto',
        display_lang: systemApiLang,
      })
      if (focusView === 'VEG' || focusView === 'NON_VEG') {
        qs.set('food_type', focusView)
      }
      api<MultilingualSearchResponse>(`/public/restaurants/${slug}/menu/search?${qs.toString()}`)
        .then(res => {
          if (cancelled) return
          const matchedIds = res.matches.map(m => m.item.id)
          setRemoteSearchIds(matchedIds)
          setItemCatalog(prev => {
            const next = { ...prev }
            for (const m of res.matches) next[m.item.id] = m.item
            return next
          })
        })
        .catch(() => {
          if (!cancelled) setRemoteSearchIds(null)
        })
    }, 180)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [search, slug, voicePrefs.voice_search_language, systemApiLang, focusView])

  const toggleVoiceSearch = () => {
    setVoiceSearchNotice('')
    if (isListening && recognitionRef.current) {
      recognitionRef.current.stop()
      setIsListening(false)
      return
    }
    const win = window as unknown as {
      SpeechRecognition?: new () => {
        lang: string
        interimResults: boolean
        maxAlternatives: number
        continuous: boolean
        onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null
        onerror: ((ev: { error: string }) => void) | null
        onend: (() => void) | null
        start: () => void
        stop: () => void
      }
      webkitSpeechRecognition?: new () => {
        lang: string
        interimResults: boolean
        maxAlternatives: number
        continuous: boolean
        onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null
        onerror: ((ev: { error: string }) => void) | null
        onend: (() => void) | null
        start: () => void
        stop: () => void
      }
    }
    const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition
    if (!SpeechRec) {
      setVoiceSearchNotice(t.voice.micUnsupported)
      return
    }
    try {
      const rec = new SpeechRec()
      const selected = voicePrefs.voice_search_language
      const resolvedBcp47 = selected && selected !== 'auto'
        ? (voiceCapabilities?.languages.find(l => l.code === selected)?.bcp47 || selected)
        : mapUiLangToBcp47(lang)
      rec.lang = resolvedBcp47
      rec.interimResults = true
      rec.continuous = false
      rec.maxAlternatives = 1
      rec.onresult = ev => {
        const chunks: string[] = []
        for (let i = 0; i < ev.results.length; i += 1) {
          const item = ev.results[i]?.[0]?.transcript
          if (item) chunks.push(item)
        }
        if (chunks.length) {
          setSearch(chunks.join(' ').trim())
        }
      }
      rec.onerror = ev => {
        setIsListening(false)
        if (ev.error === 'not-allowed' || ev.error === 'service-not-allowed') {
          setVoiceSearchNotice(t.voice.micDenied)
        } else if (ev.error === 'no-speech') {
          setVoiceSearchNotice('No speech detected. Tap microphone again or type your dish.')
        } else {
          setVoiceSearchNotice(`Voice input issue (${ev.error}). Type directly in search instead.`)
        }
      }
      rec.onend = () => {
        setIsListening(false)
        recognitionRef.current = null
      }
      recognitionRef.current = rec
      rec.start()
      setIsListening(true)
    } catch {
      setIsListening(false)
      setVoiceSearchNotice(t.voice.micUnsupported)
    }
  }

  useEffect(() => {
    return () => {
      recognitionRef.current?.stop()
      stopAllDishNarrations()
    }
  }, [])

  const filteredItems = useMemo(() => {
    const query = search.trim().toLowerCase()
    return items.filter(item => {
      if (selectedCategoryId !== null && item.category_id !== selectedCategoryId) return false
      if (!query) return true
      if (remoteSearchIds !== null && remoteSearchIds.includes(item.id)) return true
      return item.name.toLowerCase().includes(query) || item.description.toLowerCase().includes(query)
    })
  }, [items, search, selectedCategoryId, remoteSearchIds])

  const groupedMenuSections = useMemo(() => {
    const targetCats = selectedCategoryId === null
      ? visibleCategories
      : visibleCategories.filter(cat => cat.id === selectedCategoryId)
    return targetCats
      .map(category => ({
        category,
        dishes: filteredItems.filter(item => item.category_id === category.id),
      }))
      .filter(section => section.dishes.length > 0)
  }, [visibleCategories, filteredItems, selectedCategoryId])

  const cartLines = useMemo(() => {
    return Object.keys(cart)
      .filter(key => cart[key] > 0)
      .map(key => {
        const meta = cartMeta[key]
        const fallbackItemId = Number(key.split(':')[0])
        const item = itemCatalog[meta?.itemId ?? fallbackItemId]
        if (!item) return null
        const variantObj = meta?.variantId ? (item.variants || []).find(v => v.id === meta.variantId) || null : null
        const unitPrice = variantObj?.price_paise ?? meta?.unitPricePaise ?? item.price_paise
        const variantUnavailable = variantObj ? !variantObj.is_available : false
        const unavailable = !item.is_available || item.availability_status !== 'AVAILABLE' || variantUnavailable || unitPrice === null
        return {
          key,
          item,
          variantId: meta?.variantId ?? null,
          variantLabel: variantObj?.label || meta?.variantLabel || '',
          unitPricePaise: unitPrice,
          quantity: cart[key],
          unavailable,
        }
      })
      .filter((entry): entry is NonNullable<typeof entry> => Boolean(entry))
  }, [cart, cartMeta, itemCatalog])

  const cartHasUnavailable = cartLines.some(line => line.unavailable)
  const cartCount = cartLines.reduce((sum, line) => sum + line.quantity, 0)
  const cartTotal = cartLines.reduce((sum, line) => sum + (line.unitPricePaise ?? 0) * line.quantity, 0)

  const addToCart = (item: MenuItem, explicitVariantId?: number | null) => {
    const chosenVariantId = explicitVariantId !== undefined
      ? explicitVariantId
      : (selectedVariantByItem[item.id] ?? getDefaultVariant(item)?.id ?? null)
    const variantObj = chosenVariantId ? (item.variants || []).find(v => v.id === chosenVariantId) || null : null
    const effectivePrice = variantObj?.price_paise ?? item.price_paise
    if (
      !item.is_available
      || item.availability_status !== 'AVAILABLE'
      || (variantObj && !variantObj.is_available)
      || effectivePrice === null
    ) {
      showToast('This dish option is currently unavailable.')
      return
    }
    const key = cartKey(item.id, variantObj?.id ?? null)
    setOrderRequestKey(null)
    setItemCatalog(prev => ({ ...prev, [item.id]: item }))
    setCartMeta(prev => ({
      ...prev,
      [key]: {
        itemId: item.id,
        variantId: variantObj?.id ?? null,
        variantLabel: variantObj?.label || '',
        unitPricePaise: effectivePrice,
      },
    }))
    setCart(prev => ({ ...prev, [key]: (prev[key] || 0) + 1 }))
    setSelectedDish(null)
    const optionText = variantObj ? ` (${variantObj.label})` : ''
    showToast(`Ahh! Good selection! 😋 Added ${item.name}${optionText}.`)
  }

  const changeQuantity = (key: string, delta: number) => {
    setOrderRequestKey(null)
    setCart(prev => {
      const nextQty = Math.min(20, Math.max(0, (prev[key] || 0) + delta))
      const next = { ...prev, [key]: nextQty }
      if (nextQty === 0) delete next[key]
      return next
    })
  }

  const placeOrder = async () => {
    if (!session || !cartLines.length || cartHasUnavailable) return
    setBusy(true)
    setError('')
    try {
      const idempotencyKey = orderRequestKey || (window.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2, 14)}`)
      setOrderRequestKey(idempotencyKey)
      const result = await api<{ id: number; message: string }>('/customer/orders', {
        method: 'POST',
        headers: { 'Idempotency-Key': idempotencyKey },
        body: JSON.stringify({
          session_id: session.id,
          items: cartLines.map(line => ({
            menu_item_id: line.item.id,
            variant_id: line.variantId,
            quantity: line.quantity,
            note: '',
          })),
          customer_note: customerNote.trim(),
        }),
      }, true)
      setCart({})
      setCartMeta({})
      setCustomerNote('')
      setCartOpen(false)
      setOrderRequestKey(null)
      setHighlightOrderId(result.id)
      setRealtimeTick(prev => prev + 1)
      setOrdersOpen(true)
      setOrderMessage(`Order #${result.id} sent to the kitchen`)
      showToast('Your order is on its way! Opening LiveTrack.')
    } catch (e) {
      setError((e as Error).message)
      void fetchMenuForView(focusView, true).catch(() => {})
    } finally {
      setBusy(false)
    }
  }

  const loadServiceRequests = useCallback(async () => {
    if (!session) return
    try {
      const list = await api<ServiceRequest[]>(`/customer/sessions/${session.id}/service-requests`, {}, true)
      setServiceRequests(list)
      const openReq = list.find(r => r.status === 'PENDING' || r.status === 'ACCEPTED' || r.status === 'IN_PROGRESS')
      if (openReq) {
        setWaiterRequestSent(true)
        setWaiterRequestId(openReq.id)
        setWaiterStatus(openReq.status)
      } else {
        setWaiterRequestSent(false)
        setWaiterRequestId(null)
        setWaiterStatus(list[0]?.status || '')
      }
    } catch {
      /* Preserve last known request state across brief network blips. */
    }
  }, [session?.id])

  const sendQuickAssistRequest = async (requestType: QuickAssistType, note: string) => {
    if (!session) return
    setBusy(true)
    try {
      const result = await api<{
        id: number
        status: string
        message: string
        already_open?: boolean
      }>('/customer/service-requests', {
        method: 'POST',
        body: JSON.stringify({
          session_id: session.id,
          request_type: requestType,
          note,
        }),
      }, true)
      setWaiterRequestSent(true)
      setWaiterRequestId(result.id)
      setWaiterStatus(result.status)
      setRealtimeTick(prev => prev + 1)
      await loadServiceRequests()
      showToast(result.message || t.quickAssist.alreadyActiveNote)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const handleRealtimeEvent = useCallback((ev: CustomerRealtimeEvent) => {
    setRealtimeTick(prev => prev + 1)
    if (ev.type === 'SERVICE_REQUEST_UPDATED') {
      void loadServiceRequests()
      if (ev.status === 'ACCEPTED') {
        showToast(ev.assigned_waiter ? `${ev.assigned_waiter} accepted your QuickAssist request.` : 'Waiter accepted your QuickAssist request.')
      } else if (ev.status === 'IN_PROGRESS') {
        showToast('Your waiter is handling your QuickAssist request now.')
      } else if (ev.status === 'COMPLETED') {
        showToast('QuickAssist request completed.')
      }
    } else if (ev.type === 'ORDER_ITEM_UPDATED' || ev.type === 'ORDER_STATUS_UPDATED') {
      if (ev.order_status === 'READY') {
        showToast(`Order #${ev.order_id} is READY!`)
      } else if (ev.order_status === 'SERVED') {
        showToast(`Order #${ev.order_id} has been SERVED. Enjoy!`)
      }
    }
  }, [loadServiceRequests, showToast])

  const customerWsConnected = useCustomerRealtime(
    session?.id,
    Boolean(session && phase !== 'entry' && phase !== 'table'),
    handleRealtimeEvent,
  )

  const handleReviewUpdated = (menuItemId: number, averageRating: number, reviewCount: number) => {
    setItems(prev => prev.map(it => it.id === menuItemId ? { ...it, average_rating: averageRating, review_count: reviewCount } : it))
    setItemCatalog(prev => prev[menuItemId]
      ? { ...prev, [menuItemId]: { ...prev[menuItemId], average_rating: averageRating, review_count: reviewCount } }
      : prev)
    setSelectedDish(prev => prev && prev.id === menuItemId
      ? { ...prev, average_rating: averageRating, review_count: reviewCount }
      : prev)
  }

  useEffect(() => {
    if (!session || phase === 'entry' || phase === 'table') return
    void loadServiceRequests()
    const pollMs = customerWsConnected ? 25_000 : 6_000
    const timer = window.setInterval(() => {
      if (typeof document === 'undefined' || document.visibilityState === 'visible') {
        void loadServiceRequests()
      }
    }, pollMs)
    return () => window.clearInterval(timer)
  }, [session?.id, phase, customerWsConnected, loadServiceRequests])

  const displayRestaurantName = restaurant?.display_name || restaurant?.name || 'DineFlow'
  const periodHeading = activePeriod?.heading || (foodType === 'VEG' ? 'Fresh & flavourful.' : 'Bold & delicious.')
  const periodTagline = activePeriod?.tagline || (
    nextPeriod
      ? `Dining service is currently paused. Next menu: ${nextPeriod.label} (${nextPeriod.start_time} – ${nextPeriod.end_time}).`
      : 'Browse our currently available all-day selections.'
  )

  return (
    <div className={`customer-app ${phase === 'menu' ? `theme-${foodType.toLowerCase()}` : ''}`}>
      <AnimatePresence>
        {showSplash && (
          <SplashScreen restaurantName={displayRestaurantName} onComplete={handleSplashComplete} />
        )}
      </AnimatePresence>

      {isOffline && (
        <div className="offline-status-banner" role="alert">
          You are offline. Live updates and ordering require an internet connection.
        </div>
      )}

      <header className="topbar">
        <div className="topbar-brand"><BrandMark /><div><strong>Dine<em className="flow-accent">Flow</em></strong><span>SCAN • EXPLORE • ORDER</span></div></div>
        <div className="topbar-restaurant"><span className="eyebrow">{t.nav.youAreDiningAt}</span><strong>{displayRestaurantName}</strong></div>
        <div className="topbar-user-wrap">
          <CustomerLanguageControls
            systemLanguage={lang}
            audioLanguage={activeVoiceLangCode}
            voiceProfile={activeVoiceProfile}
            capabilities={voiceCapabilities}
            onSystemLanguageChange={handleSystemLanguageSwitch}
            onAudioLanguageChange={handleAudioLanguageSwitch}
            onOpenVoiceProfile={() => setVoiceSettingsOpen(true)}
          />
          <button
            type="button"
            className="topbar-user topbar-account-btn"
            aria-expanded={accountMenuOpen}
            onClick={() => setAccountMenuOpen(prev => !prev)}
          >
            <div className="user-avatar"><CircleUserRound size={17} /></div>
            <div>
              <span className="eyebrow">{t.nav.currentlyUsing}</span>
              <strong>{customerName || 'Guest'}{(phase === 'categories' || phase === 'menu') && tableNumber ? ` · Table ${tableNumber}` : ''}</strong>
            </div>
            {phase !== 'entry' && phase !== 'table' && <ChevronDown size={15} className="account-chevron" />}
          </button>
          <AnimatePresence>
            {accountMenuOpen && phase !== 'entry' && phase !== 'table' && (
              <motion.div
                className="account-dropdown"
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: 4 }}
              >
                <div className="account-meta">
                  <strong>{customerName}</strong>
                  <span>Table {tableNumber} · {activePeriod ? `${activePeriod.label} (${activePeriod.start_time}–${activePeriod.end_time})` : 'Between periods'}</span>
                  <small>{displayRestaurantName} · {restaurantTimezone}</small>
                </div>
                <button type="button" onClick={() => { setAccountMenuOpen(false); setOrdersOpen(true) }}>
                  <ClipboardList size={14} /> {t.nav.liveTrack}
                </button>
                <button type="button" onClick={() => { setAccountMenuOpen(false); setQuickAssistOpen(true) }}>
                  <BellRing size={14} /> {t.nav.quickAssist}
                </button>
                <button type="button" onClick={() => { setAccountMenuOpen(false); setBillOpen(true) }}>
                  <ReceiptText size={14} /> {t.nav.bill}
                </button>
                <button type="button" onClick={() => { setAccountMenuOpen(false); setVoiceSettingsOpen(true) }}>
                  <Volume2 size={14} /> Voice Profile & Audio Preview
                </button>
                <button type="button" onClick={() => { setAccountMenuOpen(false); setPhase('table') }}>
                  <QrCode size={14} /> {t.nav.switchTable}
                </button>
                <button type="button" className="danger-menu-btn" onClick={leaveSession}>
                  <LogOut size={14} /> {t.nav.signOut}
                </button>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </header>

      {!restaurant && loadingRestaurant && (
        <div className="page-shell">
          <div className="shell-inline-status">
            <BrandMark small />
            <span>Loading restaurant experience…</span>
          </div>
        </div>
      )}

      {!restaurant && !loadingRestaurant && (
        <div className="page-shell">
          <div className="error-card">
            <p><strong>Restaurant could not be loaded.</strong></p>
            <p>{error || 'Please check your connection and try again.'}</p>
            <button
              type="button"
              className="primary-button"
              disabled={loadingRestaurant}
              onClick={() => {
                if (!loadingRestaurant) setRestaurantReloadTick(x => x + 1)
              }}
            >
              {loadingRestaurant ? 'Retrying…' : 'Retry connection'}
            </button>
          </div>
        </div>
      )}

      {phase === 'entry' && restaurant && (
        <main className="entry-layout">
          <div className="entry-hero">
            <div className="hero-orb orb-one" /><div className="hero-orb orb-two" />
            <span className="pill eyebrow-pill">
              <Sparkles size={13} /> {activePeriod ? `${activePeriod.label.toUpperCase()} MENU ACTIVE` : 'A FRESH WAY TO DINE'}
            </span>
            <h1>Scan. Explore.<br /><em>Order & Enjoy.</em></h1>
            <p>Explore the live menu at {displayRestaurantName}, discover chef-curated dishes and enjoy seamless table service.</p>
            <div className="entry-perks">
              <span><Check size={15} /> Time-aware menus & verified dietary info</span>
              <span><Check size={15} /> Easy table ordering & equal/item/custom bill split</span>
              <span><Check size={15} /> Waiter assistance one tap away</span>
            </div>
            <div className="hero-food-collage">
              <div className="hero-showcase-card">
                <img src="/food-images/thumbs/hyderabadi-chicken-dum-biryani.webp" alt="Hyderabadi Chicken Dum Biryani" width={360} height={270} loading="eager" decoding="async" fetchPriority="high" />
                <span>Royal Biryanis</span>
              </div>
              <div className="hero-showcase-card">
                <img src="/food-images/thumbs/paneer-tikka.webp" alt="Paneer Tikka" width={360} height={270} loading="eager" decoding="async" fetchPriority="high" />
                <span>Chef's Signatures</span>
              </div>
              <div className="hero-showcase-card">
                <img src="/food-images/thumbs/masala-lemonade.webp" alt="Masala Lemonade" width={360} height={270} loading="eager" decoding="async" fetchPriority="high" />
                <span>All-Day Coolers</span>
              </div>
            </div>
          </div>

          <motion.section className="entry-card" initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .5 }}>
            <BrandBanner tone="light" className="entry-brand-banner" />
            <div className="entry-card-heading">
              <div className="mini-logo"><BrandMark small /></div>
              <div><span className="eyebrow">WELCOME TO</span><h2>{displayRestaurantName}</h2></div>
            </div>
            {!otpSent ? (
              <form onSubmit={e => { e.preventDefault(); void requestOtp() }}>
                <div className="form-intro"><h3>Sign in to dine.</h3><p>Enter your name and phone number or email to receive a one-time code.</p></div>
                <label className="field-label" htmlFor="name-input">Full name</label>
                <div className="input-wrap"><CircleUserRound size={18} /><input id="name-input" value={name} onChange={e => setName(e.target.value)} placeholder="How should we call you?" /></div>
                <label className="field-label" htmlFor="identifier-input">Phone number or email address</label>
                <div className="input-wrap"><Send size={17} /><input id="identifier-input" value={identifier} onChange={e => setIdentifier(e.target.value)} placeholder="you@example.com or +91…" /></div>
                <button type="submit" className="primary-button full-button" disabled={busy}>
                  {busy ? 'Please wait…' : 'Continue'} <ArrowRight size={18} />
                </button>
                <button
                  type="button"
                  className="text-button"
                  onClick={() => {
                    if (!name.trim()) setName('Aarav Guest')
                    setIdentifier('guest@dineflow.demo')
                    setError('')
                  }}
                >
                  Use Demo Guest (guest@dineflow.demo)
                </button>
                <p className="privacy-note"><ShieldCheck size={14} /> Next you'll choose your dining table.</p>
              </form>
            ) : (
              <form onSubmit={e => { e.preventDefault(); void verifyOtp() }}>
                <div className="form-intro"><h3>Verify it's you.</h3><p>Enter the 6-digit code sent to <strong>{identifier}</strong>.</p></div>
                {debugOtp && <div className="dev-otp"><span>{import.meta.env.DEV ? 'Local demo OTP' : 'Demo guest OTP'}</span><strong>{debugOtp}</strong><small>{import.meta.env.DEV ? 'In production this is sent by SMS/email.' : 'Verification code for reserved demo guest.'}</small></div>}
                <label className="field-label" htmlFor="otp-input">Verification code</label>
                <div className="input-wrap"><ShieldCheck size={18} /><input id="otp-input" value={otp} onChange={e => setOtp(e.target.value)} inputMode="numeric" maxLength={6} placeholder="6-digit code" /></div>
                <button type="submit" className="primary-button full-button" disabled={busy}>
                  {busy ? 'Verifying…' : 'Verify OTP & Continue'} <ArrowRight size={18} />
                </button>
                <button type="button" className="text-button" onClick={() => { setOtpSent(false); setOtp(''); setError('') }}>Change details</button>
              </form>
            )}
            {error && <p className="inline-error">{error}</p>}
            <div className="login-footer">
              <span>Powered by <strong>DineFlow</strong></span>
            </div>
          </motion.section>
        </main>
      )}

      {phase === 'table' && restaurant && (
        <main className="entry-layout table-step-layout">
          <motion.section className="entry-card table-step-card" initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .45 }}>
            <div className="entry-card-heading">
              <div className="mini-logo"><BrandMark small /></div>
              <div>
                <span className="eyebrow">WELCOME, {customerName.toUpperCase()}</span>
                <h2>{displayRestaurantName}</h2>
              </div>
            </div>
            <form onSubmit={e => { e.preventDefault(); void confirmTableSeat() }}>
              <div className="form-intro">
                <h3>Which table are you sitting at?</h3>
                <p>Enter the table number marked on your table tent to join your table's shared menu & bill session.</p>
              </div>
              <label className="field-label" htmlFor="table-seat-input">Table number</label>
              <div className="input-wrap">
                <QrCode size={18} />
                <input
                  id="table-seat-input"
                  value={tableNumber}
                  onChange={e => setTableNumber(e.target.value)}
                  inputMode="text"
                  autoComplete="off"
                  maxLength={24}
                  placeholder="e.g. 1, 2, 10"
                  autoFocus
                />
              </div>
              <button type="submit" className="primary-button full-button" disabled={busy}>
                {busy ? 'Validating table…' : 'Open Digital Menu'} <ArrowRight size={18} />
              </button>
            </form>
            {error && <p className="inline-error">{error}</p>}
            <div className="login-footer">
              {session ? (
                <button type="button" className="text-button" onClick={() => setPhase('categories')}>← {t.ui.backToMenu}</button>
              ) : (
                <span>Need a different account? <button type="button" className="text-button" onClick={leaveSession}>{t.nav.signOut}</button></span>
              )}
            </div>
          </motion.section>
        </main>
      )}

      {phase === 'categories' && (
        <main className="category-page page-pad">
          <div className="section-heading">
            <span className="eyebrow accent-eyebrow">
              HELLO, {customerName.toUpperCase()} · TABLE {tableNumber}
              {activePeriod ? ` · ${activePeriod.label.toUpperCase()}` : ''}
            </span>
            <h1>{t.categories.cravingHeading} <em>{t.categories.cravingAccent}</em></h1>
            <p>
              {activePeriod
                ? `${activePeriod.heading} (${activePeriod.start_time} – ${activePeriod.end_time})`
                : periodTagline}
            </p>
          </div>
          <div className="category-grid">
            <motion.button type="button" className="category-card veg-card" whileHover={{ y: -7, scale: 1.01 }} whileTap={{ scale: .98 }} onClick={() => void openCategory('VEG')}>
              <FloatingFoods type="VEG" />
              <div className="category-glow" />
              <div className="category-photo-badge">
                <img src="/food-images/thumbs/paneer-butter-masala.webp" alt="Vegetarian cuisine" width={84} height={84} loading="eager" decoding="async" />
              </div>
              <span className="category-kicker">FRESH · BRIGHT · DELICIOUS</span>
              <h2>{t.categories.vegTitle}</h2>
              <p>{t.categories.vegTagline}</p>
              <span className="category-cta">{t.categories.vegCta} <ArrowRight size={17} /></span>
            </motion.button>
            <motion.button type="button" className="category-card nonveg-card" whileHover={{ y: -7, scale: 1.01 }} whileTap={{ scale: .98 }} onClick={() => void openCategory('NON_VEG')}>
              <FloatingFoods type="NON_VEG" />
              <div className="category-glow" />
              <div className="category-photo-badge">
                <img src="/food-images/thumbs/butter-chicken.webp" alt="Non-vegetarian cuisine" width={84} height={84} loading="eager" decoding="async" />
              </div>
              <span className="category-kicker">RICH · BOLD · SATISFYING</span>
              <h2>{t.categories.nonVegTitle}</h2>
              <p>{t.categories.nonVegTagline}</p>
              <span className="category-cta">{t.categories.nonVegCta} <ArrowRight size={17} /></span>
            </motion.button>
          </div>
          {!activePeriod && transitionMessage && (
            <div className="transition-notice-banner" role="status">
              <Clock3 size={18} />
              <div>
                <strong>{isTransition ? 'Menu Transition Window' : 'Between Dining Periods'}</strong>
                <span>{transitionMessage}</span>
              </div>
            </div>
          )}
          <div className="allday-quick-strip">
            <motion.button type="button" className="allday-shortcut-card" whileHover={{ y: -3 }} onClick={() => void openCategory('BEVERAGES')}>
              <span className="allday-shortcut-icon"><CupSoda size={19} /></span>
              <div>
                <strong>{t.categories.beveragesTitle}</strong>
                <small>{t.categories.beveragesSubtitle}</small>
              </div>
              <ArrowRight size={16} />
            </motion.button>
            <motion.button type="button" className="allday-shortcut-card" whileHover={{ y: -3 }} onClick={() => void openCategory('DESSERTS')}>
              <span className="allday-shortcut-icon"><IceCreamCone size={19} /></span>
              <div>
                <strong>{t.categories.dessertsTitle}</strong>
                <small>{t.categories.dessertsSubtitle}</small>
              </div>
              <ArrowRight size={16} />
            </motion.button>
          </div>
          <div className="category-bottom-note"><Sparkles size={16} /> Every dish has a story. Find yours.</div>
        </main>
      )}

      {phase === 'menu' && restaurant && (
        <main className="menu-page page-pad">
          <div className="menu-topline">
            <button type="button" className="back-button" onClick={() => setPhase('categories')}><ArrowLeft size={16} /> {t.nav.backToCategories}</button>
            <div className="menu-badges-row">
              {([
                ['VEG', t.ui.vegShort, <Leaf key="v" size={13} />],
                ['NON_VEG', t.ui.nonVegShort, <Flame key="n" size={13} />],
                ['BEVERAGES', t.ui.beveragesShort, <CupSoda key="b" size={13} />],
                ['DESSERTS', t.ui.dessertsShort, <IceCreamCone key="d" size={13} />],
              ] as const).map(([viewKey, viewLabel, icon]) => (
                <button
                  type="button"
                  key={viewKey}
                  className={`view-switch-chip ${focusView === viewKey ? `active view-${viewKey.toLowerCase()}` : ''}`}
                  onClick={() => void openCategory(viewKey)}
                >
                  {icon} {viewLabel}
                </button>
              ))}
              {activePeriod && (
                <span className="period-time-pill">
                  <Clock3 size={12} /> {activePeriod.label} · {activePeriod.start_time} – {activePeriod.end_time}
                </span>
              )}
            </div>
            <div className="menu-actions">
              <button type="button" className="bill-button" onClick={() => setOrdersOpen(true)}><ClipboardList size={16} /> {t.nav.liveTrack}</button>
              <button type="button" className="bill-button" onClick={() => setBillOpen(true)}><ReceiptText size={16} /> {t.nav.bill}</button>
              <button type="button" className="cart-button" onClick={() => setCartOpen(true)}><ShoppingCart size={17} /> {t.nav.cart} <b>{cartCount}</b></button>
            </div>
          </div>

          <div className="menu-heading">
            <div>
              <span className="eyebrow accent-eyebrow">
                {focusView === 'BEVERAGES'
                  ? `REFRESH & RECHARGE · ALL-DAY BEVERAGES`
                  : focusView === 'DESSERTS'
                    ? `SOMETHING SWEET · ALL-DAY DESSERTS`
                    : activePeriod
                      ? `${activePeriod.label.toUpperCase()} AT ${displayRestaurantName.toUpperCase()}`
                      : `${displayRestaurantName.toUpperCase()} · ${restaurantTimezone}`}
              </span>
              <h1>
                {focusView === 'BEVERAGES'
                  ? 'Refresh & Recharge'
                  : focusView === 'DESSERTS'
                    ? 'Something Sweet'
                    : periodHeading}
              </h1>
              <p>
                {focusView === 'BEVERAGES'
                  ? 'All-day coolers, mocktails, lassi and shakes.'
                  : focusView === 'DESSERTS'
                    ? 'Traditional and modern desserts.'
                    : periodTagline}
              </p>
            </div>
            <div className="menu-search-stack">
              <div className={`menu-search ${isListening ? 'listening' : ''}`}>
                <Search size={17} />
                <input
                  value={search}
                  onChange={e => setSearch(e.target.value)}
                  placeholder={t.nav.searchPlaceholder}
                  aria-label="Search menu in English or Indian languages"
                />
                {search && (
                  <button type="button" className="search-clear-btn" aria-label="Clear search" onClick={() => setSearch('')}>
                    <X size={14} />
                  </button>
                )}
                <button
                  type="button"
                  className={`voice-mic-btn ${isListening ? 'active' : ''}`}
                  aria-label={isListening ? t.voice.stopListening : t.voice.voiceSearchBtnTitle}
                  title={isListening ? t.voice.stopListening : t.voice.voiceSearchBtnTitle}
                  onClick={toggleVoiceSearch}
                >
                  {isListening ? <Square size={13} /> : <Mic size={16} />}
                </button>
              </div>
              {isListening && (
                <div className="voice-listening-strip" role="status" aria-live="polite">
                  <span className="mic-pulse-dot" />
                  <span>{t.voice.listeningLabel} ({voicePrefs.voice_search_language === 'auto' ? t.voice.autoDetect : voicePrefs.voice_search_language})…</span>
                  <button type="button" onClick={toggleVoiceSearch}>{t.voice.stopListening}</button>
                </div>
              )}
              {voiceSearchNotice && <p className="voice-inline-notice">{voiceSearchNotice}</p>}
            </div>
          </div>

          {!activePeriod && transitionMessage && (
            <div className="transition-notice-banner" role="status">
              <Clock3 size={18} />
              <div>
                <strong>{isTransition ? 'Menu Transition in Progress' : 'Outside Meal Period Hours'}</strong>
                <span>{transitionMessage}</span>
              </div>
            </div>
          )}

          {orderMessage && (
            <div className="order-confirmation">
              <Check size={17} />{orderMessage}
              <button type="button" className="inline-link-btn" onClick={() => setOrdersOpen(true)}>Track order</button>
              <button type="button" aria-label="Dismiss order notice" onClick={() => setOrderMessage('')}><X size={15} /></button>
            </div>
          )}

          {visibleCategories.length > 0 && (
            <div className="menu-category-pills">
              <button
                type="button"
                className={selectedCategoryId === null ? 'active' : ''}
                onClick={() => setSelectedCategoryId(null)}
              >
                All dishes
              </button>
              {visibleCategories.map(c => (
                <button
                  type="button"
                  key={c.id}
                  className={selectedCategoryId === c.id ? 'active' : ''}
                  onClick={() => setSelectedCategoryId(c.id)}
                >
                  {c.name}
                </button>
              ))}
            </div>
          )}

          {!menuLoading && filteredItems.filter(i => i.is_chef_signature).map(sig => (
            <motion.button
              type="button"
              key={`sig-${sig.id}`}
              className="chef-signature-spotlight"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              onClick={() => {
                stopAllDishNarrations()
                setDishAutoPlayToken(0)
                setSelectedDish(sig)
                if (sig.is_available && sig.availability_status === 'AVAILABLE') {
                  showToast('Ahh! Good selection! 😋')
                }
              }}
            >
              <div className="sig-thumb">
                <FoodVisual item={sig} eager />
              </div>
              <div className="sig-copy">
                <span className="sig-badge"><Award size={13} /> CHEF'S SIGNATURE</span>
                <h2>{sig.name}</h2>
                <p>{sig.description}</p>
                <small>{sig.spice_profile} · {money(sig.price_paise)} — Tap to order</small>
              </div>
            </motion.button>
          ))}

          {menuLoading ? (
            <div className="food-grid" aria-busy="true" aria-label="Loading menu">
              {[1, 2, 3].map(idx => (
                <div className="food-card food-card-skeleton" key={idx}>
                  <div className="food-image food-photo-skeleton" />
                  <div className="food-card-copy">
                    <div className="skeleton-line wide" />
                    <div className="skeleton-line" />
                    <div className="skeleton-line short" />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="menu-sections-stack">
              {groupedMenuSections.map(({ category, dishes }, secIdx) => (
                <section key={category.id} className="menu-category-section">
                  <div className="menu-category-section-head">
                    <h2>{category.name}</h2>
                    <span>{dishes.length} {dishes.length === 1 ? 'dish' : 'dishes'}</span>
                  </div>
                  <motion.div
                    key={`${focusView}-${activePeriod?.period_key || 'none'}-${category.id}`}
                    className="food-grid"
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: .25 }}
                  >
                    {dishes.map((item, i) => {
                      const vars = item.variants || []
                      const selectedVarId = selectedVariantByItem[item.id] ?? getDefaultVariant(item)?.id ?? null
                      const activeVar = vars.find(v => v.id === selectedVarId) || getDefaultVariant(item)
                      const unavailable = !item.is_available || item.availability_status !== 'AVAILABLE' || (activeVar ? !activeVar.is_available : false)
                      const effectivePrice = activeVar?.price_paise ?? item.price_paise
                      const unpriced = effectivePrice === null
                      const canOrder = !unavailable && !unpriced
                      const currentCartKey = cartKey(item.id, activeVar?.id ?? null)
                      const inCartQty = cart[currentCartKey] || 0
                      return (
                        <motion.article
                          className={`food-card ${unavailable ? 'is-unavailable' : ''} ${unpriced ? 'is-unpriced' : ''} ${item.is_chef_signature ? 'is-chef-signature' : ''}`}
                          key={item.id}
                          initial={{ opacity: 0, y: 14 }}
                          animate={{ opacity: 1, y: 0 }}
                          transition={{ delay: Math.min(i * .04, .35) }}
                          whileHover={unavailable ? undefined : { y: -5 }}
                        >
                          <button
                            type="button"
                            className="food-card-trigger"
                            onMouseEnter={() => prefetchDetailImage(item.image_url)}
                            onFocus={() => prefetchDetailImage(item.image_url)}
                            onClick={() => {
                              stopAllDishNarrations()
                              setDishAutoPlayToken(0)
                              setSelectedDish(item)
                              if (canOrder) showToast(t.dishPassport.ahhGoodSelection)
                            }}
                          >
                            <div className="food-image">
                              <FoodVisual item={item} eager={secIdx === 0 && i < 6} />
                              <span className={`food-dot ${item.food_type.toLowerCase()}`} />
                              {item.is_chef_signature && !unavailable && (
                                <span className="chef-sig-card-pill"><Award size={11} /> Chef's Signature</span>
                              )}
                              {unavailable ? (
                                <span className="unavailable-pill">Currently Unavailable</span>
                              ) : item.review_count > 0 ? (
                                <span className="food-rating"><Star size={12} fill="currentColor" /> {item.average_rating.toFixed(1)}</span>
                              ) : null}
                              {item.is_all_day && !unavailable && <span className="all-day-badge">All-day</span>}
                            </div>
                            <div className="food-card-copy">
                              <div className="food-title-row">
                                <h3>{item.name}</h3>
                                <strong className={unpriced ? 'price-tbc' : ''}>{formatCardPrice(item, activeVar)}</strong>
                              </div>
                              <p>
                                {item.description
                                  || (item.spice_profile === 'Not specified'
                                    ? 'Not specified in source menu.'
                                    : unpriced
                                      ? 'Price to be confirmed by restaurant staff. Tap for verified dish details.'
                                      : 'Tap to view dish details.')}
                              </p>
                              <div className="food-card-foot">
                                <span>
                                  <Flame size={13} />{' '}
                                  {item.spice_profile && item.spice_profile !== 'Not specified'
                                    ? item.spice_profile
                                    : item.spice_level !== null
                                      ? `${item.spice_level}/5 spice`
                                      : 'Not specified'}
                                </span>
                                <span>{item.review_count > 0 ? `${item.review_count} ${t.ui.reviewsWord}` : t.ui.tapForDetails}</span>
                              </div>
                            </div>
                          </button>
                          {vars.length > 0 && (
                            <div className="card-variant-pills" role="group" aria-label={`Options for ${item.name}`}>
                              {vars.map(v => (
                                <button
                                  type="button"
                                  key={v.id}
                                  disabled={!v.is_available}
                                  className={`card-variant-chip ${activeVar?.id === v.id ? 'selected' : ''}`}
                                  onClick={() => setSelectedVariantByItem(prev => ({ ...prev, [item.id]: v.id }))}
                                >
                                  {v.label}
                                  {v.price_paise !== null && vars.some(x => x.price_paise !== v.price_paise) ? ` · ₹${Math.round(v.price_paise / 100)}` : ''}
                                </button>
                              ))}
                            </div>
                          )}
                          <div className="food-card-action-bar">
                            <button
                              type="button"
                              className="card-listen-btn"
                              title={t.voice.listenToDish}
                              aria-label={`${t.voice.listenToDish}: ${item.name}`}
                              onClick={() => {
                                stopAllDishNarrations()
                                setSelectedDish(item)
                                setDishAutoPlayToken(Date.now())
                              }}
                            >
                              <Volume2 size={16} />
                              <span>{t.voice.play}</span>
                            </button>
                            <button
                              type="button"
                              className={`card-add-btn ${inCartQty > 0 ? 'in-cart' : ''}`}
                              disabled={!canOrder}
                              onClick={() => addToCart(item, activeVar?.id ?? null)}
                            >
                              {unavailable
                                ? t.dishPassport.currentlyUnavailable
                                : unpriced
                                  ? t.dishPassport.priceTbc
                                  : inCartQty > 0
                                    ? <>{t.ui.addMore} ({inCartQty} {t.ui.inCart}) <Plus size={14} /></>
                                    : <>{activeVar ? `${t.ui.addToCart} (${activeVar.label})` : t.ui.addToCart} <Plus size={14} /></>}
                            </button>
                          </div>
                        </motion.article>
                      )
                    })}
                  </motion.div>
                </section>
              ))}
            </div>
          )}

          {!menuLoading && filteredItems.length === 0 && (
            <div className="empty-state luxury-empty">
              <Clock3 size={34} />
              <h3>
                {focusView === 'BEVERAGES' || focusView === 'DESSERTS'
                  ? `No ${focusView.toLowerCase()} items currently available`
                  : activePeriod
                    ? `No ${foodType === 'VEG' ? 'vegetarian' : 'non-vegetarian'} dishes published for ${activePeriod.label} yet`
                    : 'Menu transition / between dining periods'}
              </h3>
              <p>
                {activePeriod
                  ? 'Try switching between Vegetarian, Non-Vegetarian, Beverages, or Desserts.'
                  : transitionMessage || (nextPeriod ? `Next service starts with ${nextPeriod.label} at ${nextPeriod.start_time}.` : 'No dishes are currently scheduled for this hour.')}
              </p>
            </div>
          )}

          <div className="menu-allergy-banner" role="note">
            <ShieldCheck size={16} />
            <span>{allergyNote}</span>
          </div>
        </main>
      )}

      {phase !== 'entry' && phase !== 'table' && (() => {
        const openReqs = serviceRequests.filter(r => r.status === 'PENDING' || r.status === 'ACCEPTED' || r.status === 'IN_PROGRESS')
        const activeReq = openReqs[0]
        return (
          <button
            type="button"
            className={`waiter-fab ${activeReq ? 'has-open' : ''}`}
            onClick={() => setQuickAssistOpen(true)}
          >
            <BellRing size={20} />
            <span>
              {activeReq
                ? `${t.quickAssist.fabActiveLabel} · ${openReqs.length} (${t.quickAssist.statuses[activeReq.status as keyof typeof t.quickAssist.statuses] || activeReq.status})`
                : t.quickAssist.fabLabel}
            </span>
          </button>
        )
      })()}
      {phase === 'menu' && (
        <button type="button" className="mobile-cart-fab" onClick={() => setCartOpen(true)}>
          <ShoppingBag size={18} /> {cartCount} · {money(cartTotal)}
        </button>
      )}

      <AnimatePresence>
        {selectedDish && (
          <DishModal
            item={selectedDish}
            initialVariantId={selectedVariantByItem[selectedDish.id] ?? getDefaultVariant(selectedDish)?.id ?? null}
            slug={slug}
            allergyNote={allergyNote}
            narrationLang={activeVoiceLangCode}
            preferredVoice={activeVoiceProfile}
            autoTriggerToken={dishAutoPlayToken}
            t={t}
            onClose={() => {
              stopAllDishNarrations()
              setDishAutoPlayToken(0)
              setSelectedDish(null)
            }}
            onAdd={(variantId) => addToCart(selectedDish, variantId)}
            onReviewUpdated={handleReviewUpdated}
          />
        )}
      </AnimatePresence>
      <AnimatePresence>
        {voiceSettingsOpen && (
          <Suspense fallback={null}>
            <VoiceSettingsModal
              capabilities={voiceCapabilities}
              preferences={voicePrefs}
              activeUiLang={lang}
              t={t}
              onSave={persistVoicePreferences}
              onClose={() => setVoiceSettingsOpen(false)}
            />
          </Suspense>
        )}
      </AnimatePresence>
      <AnimatePresence>
        {cartOpen && (
          <CartDrawer
            lines={cartLines}
            total={cartTotal}
            hasUnavailable={cartHasUnavailable}
            customerNote={customerNote}
            allergyNote={allergyNote}
            t={t}
            onNoteChange={setCustomerNote}
            busy={busy}
            onChange={changeQuantity}
            onClose={() => setCartOpen(false)}
            onOrder={() => void placeOrder()}
          />
        )}
      </AnimatePresence>
      <AnimatePresence>
        {ordersOpen && session && (
          <Suspense fallback={null}>
            <LiveTrackDrawer
              sessionId={session.id}
              wsConnected={customerWsConnected}
              realtimeTick={realtimeTick}
              highlightOrderId={highlightOrderId}
              t={t}
              onClose={() => setOrdersOpen(false)}
            />
          </Suspense>
        )}
      </AnimatePresence>
      <AnimatePresence>
        {quickAssistOpen && session && (
          <Suspense fallback={null}>
            <QuickAssistDrawer
              requests={serviceRequests}
              wsConnected={customerWsConnected}
              busy={busy}
              t={t}
              onSend={sendQuickAssistRequest}
              onClose={() => setQuickAssistOpen(false)}
            />
          </Suspense>
        )}
      </AnimatePresence>
      <AnimatePresence>
        {billOpen && session && <BillDrawer sessionId={session.id} realtimeTick={realtimeTick} t={t} onClose={() => setBillOpen(false)} />}
      </AnimatePresence>
      <AnimatePresence>
        {toast && <motion.div className="toast" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 12 }}>{toast}</motion.div>}
      </AnimatePresence>
      {error && phase !== 'entry' && phase !== 'table' && (
        <div className="floating-error">
          <span>{error}</span>
          <button type="button" aria-label="Dismiss error" onClick={() => setError('')}><X size={14} /></button>
        </div>
      )}
      <footer className="customer-footer">
        <span>© {new Date().getFullYear()} DineFlow</span>
        <span>Scan. Explore. Order. Connect. Enjoy.</span>
        <span className="customer-footer-links">
          <Link to="/staff/login">{t.nav.staffAccess}</Link>
        </span>
      </footer>
    </div>
  )
}

function DishModal({
  item, initialVariantId, slug, allergyNote, narrationLang, preferredVoice, autoTriggerToken, t, onClose, onAdd, onReviewUpdated,
}: {
  item: MenuItem; initialVariantId: number | null; slug: string; allergyNote: string;
  narrationLang: string; preferredVoice: string; autoTriggerToken?: number;
  t: TranslationDictionary; onClose: () => void; onAdd: (variantId: number | null) => void;
  onReviewUpdated: (menuItemId: number, averageRating: number, reviewCount: number) => void
}) {
  const [selectedVariantId, setSelectedVariantId] = useState<number | null>(initialVariantId)
  const [reviews, setReviews] = useState<DishReview[]>([])
  const [reviewsLoading, setReviewsLoading] = useState(true)
  const [reviewsError, setReviewsError] = useState('')
  const [showAllReviews, setShowAllReviews] = useState(false)
  const [rating, setRating] = useState(5)
  const [spiceFeedback, setSpiceFeedback] = useState(3)
  const [reviewText, setReviewText] = useState('')
  const [reviewBusy, setReviewBusy] = useState(false)
  const [reviewMessage, setReviewMessage] = useState('')
  const [justAdded, setJustAdded] = useState(false)

  const variants = item.variants || []
  const activeVariant = variants.find(v => v.id === selectedVariantId) || getDefaultVariant(item)
  const activePrice = activeVariant?.price_paise ?? item.price_paise
  const unavailable = !item.is_available || item.availability_status !== 'AVAILABLE' || (activeVariant ? !activeVariant.is_available : false)

  const spiceScore = typeof item.spice_level === 'number' && item.spice_level >= 1 && item.spice_level <= 5
    ? item.spice_level
    : null
  const spiceTierLabel = spiceScore !== null
    ? t.dishPassport.spiceLevels[spiceScore - 1]
    : (item.spice_profile && item.spice_profile !== 'Not specified' ? item.spice_profile : null)

  useEffect(() => {
    setSelectedVariantId(initialVariantId)
  }, [initialVariantId, item.id])

  const loadReviews = useCallback(async () => {
    setReviewsLoading(true)
    setReviewsError('')
    try {
      setReviews(await api<DishReview[]>(`/public/restaurants/${slug}/menu/items/${item.id}/reviews`))
    } catch (e) {
      setReviewsError((e as Error).message || 'Could not load reviews.')
    } finally {
      setReviewsLoading(false)
    }
  }, [slug, item.id])

  useEffect(() => {
    void loadReviews()
  }, [loadReviews])

  const submitReview = async () => {
    setReviewBusy(true)
    setReviewMessage('')
    try {
      const saved = await api<{ average_rating?: number; review_count?: number }>('/customer/reviews', {
        method: 'POST',
        body: JSON.stringify({
          menu_item_id: item.id,
          rating,
          spice_feedback: spiceFeedback,
          comment: reviewText.trim(),
        }),
      }, true)
      if (typeof saved.average_rating === 'number' && typeof saved.review_count === 'number') {
        onReviewUpdated(item.id, saved.average_rating, saved.review_count)
      }
      setReviewText('')
      setReviewMessage('Thank you! Your verified review has been shared.')
      await loadReviews()
    } catch (e) {
      setReviewMessage((e as Error).message)
    } finally {
      setReviewBusy(false)
    }
  }

  const displayedReviews = showAllReviews ? reviews : reviews.slice(0, 3)

  return (
    <motion.div className="modal-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
      <motion.div className="dish-modal dish-passport-modal" initial={{ opacity: 0, y: 30, scale: .97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 20 }} onClick={e => e.stopPropagation()}>
        <button type="button" className="modal-close" aria-label="Close dish details" onClick={onClose}><X size={19} /></button>
        <div className="dish-modal-image dish-passport-photo">
          <FoodVisual item={item} eager variant="detail" />
          <div className="dish-passport-banner">
            <span>{t.dishPassport.badge}</span>
            <small>{t.dishPassport.subtitle}</small>
          </div>
        </div>
        <div className="dish-modal-content">
          <div className="dish-chip-row">
            <span className={`food-type-chip ${item.food_type.toLowerCase()}`}>
              {item.food_type === 'VEG' ? <Leaf size={13} /> : <Flame size={13} />} {item.food_type === 'VEG' ? t.dishPassport.vegetarian : t.dishPassport.nonVegetarian}
            </span>
            {item.is_chef_signature && (
              <span className="chef-sig-modal-pill"><Award size={13} /> {t.dishPassport.chefSignature}</span>
            )}
            {unavailable && <span className="unavailable-chip">{t.dishPassport.currentlyUnavailable}</span>}
          </div>
          <div className="dish-name-row"><h2>{item.name}</h2><strong>{money(activePrice)}</strong></div>
          <p className="dish-description">
            {item.description || t.dishPassport.infoNotProvided}
          </p>
          <DishNarrationBar
            slug={slug}
            menuItemId={item.id}
            variantId={activeVariant?.id ?? null}
            itemVersion={`${item.description_version ?? 1}:${activePrice ?? 'tbc'}`}
            narrationLang={narrationLang}
            preferredVoice={preferredVoice}
            t={t}
            autoTriggerToken={autoTriggerToken}
          />
          {variants.length > 0 && (
            <div className="dish-variants-box">
              <h4>{t.dishPassport.chooseOption}</h4>
              <div className="modal-variant-pills">
                {variants.map(v => (
                  <button
                    type="button"
                    key={v.id}
                    disabled={!v.is_available}
                    className={`modal-variant-chip ${activeVariant?.id === v.id ? 'selected' : ''}`}
                    onClick={() => setSelectedVariantId(v.id)}
                  >
                    <span>{v.label}</span>
                    {v.price_paise !== null && <strong>{money(v.price_paise)}</strong>}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="passport-spice-card">
            <div className="passport-spice-head">
              <span><Flame size={15} /> {t.dishPassport.spiceTitle}</span>
              <strong>{spiceTierLabel || t.dishPassport.spiceNotSpecified}</strong>
            </div>
            {spiceScore !== null ? (
              <>
                <div className="spice-meter">
                  {[1, 2, 3, 4, 5].map(n => (
                    <i key={n} className={n <= spiceScore ? `active level-${spiceScore}` : ''} />
                  ))}
                </div>
                <div className="spice-scale-labels">
                  {t.dishPassport.spiceLevels.map((lbl, idx) => (
                    <span key={lbl} className={idx + 1 === spiceScore ? 'current' : ''}>{lbl}</span>
                  ))}
                </div>
              </>
            ) : (
              <small className="passport-spice-missing">{t.dishPassport.spiceNotSpecified}</small>
            )}
          </div>

          <div className="dish-stats">
            <span>
              <Star size={15} fill={item.review_count > 0 ? 'currentColor' : 'none'} />{' '}
              {item.review_count > 0 ? (
                <>{item.average_rating.toFixed(1)} <small>({item.review_count} reviews)</small></>
              ) : (
                <small>No ratings yet</small>
              )}
            </span>
          </div>

          <div className="dish-section">
            <h4>{t.dishPassport.chefSays}</h4>
            <p>{item.chef_description ? `“${item.chef_description}”` : t.dishPassport.infoNotProvided}</p>
          </div>
          {(item.speciality || item.preparation_method || item.serving_information || item.nutrition_information || (item.accompaniments && item.accompaniments.length > 0)) && (
            <div className="dish-knowledge-grid">
              {item.speciality && (
                <div className="dish-knowledge-card">
                  <h4>{t.dishPassport.speciality || 'SPECIALITY & TASTE'}</h4>
                  <p>{item.speciality}</p>
                </div>
              )}
              {item.preparation_method && (
                <div className="dish-knowledge-card">
                  <h4>{t.dishPassport.preparationMethod || 'PREPARATION METHOD'}</h4>
                  <p>{item.preparation_method}</p>
                </div>
              )}
              {item.accompaniments && item.accompaniments.length > 0 && (
                <div className="dish-knowledge-card">
                  <h4>{t.dishPassport.accompanimentsLabel || 'SERVED WITH'}</h4>
                  <div className="ingredient-tags">{item.accompaniments.map(a => <span key={a}>{a}</span>)}</div>
                </div>
              )}
              {item.serving_information && (
                <div className="dish-knowledge-card">
                  <h4>{t.dishPassport.servingInfo || 'SERVING SIZE & STYLE'}</h4>
                  <p>{item.serving_information}</p>
                </div>
              )}
              {item.nutrition_information && (
                <div className="dish-knowledge-card">
                  <h4>{t.dishPassport.nutritionInfo || 'NUTRITIONAL OVERVIEW'}</h4>
                  <p>{item.nutrition_information}</p>
                </div>
              )}
            </div>
          )}
          <div className="dish-section">
            <h4>{t.dishPassport.whatsInside}</h4>
            {item.ingredients.length > 0 ? (
              <div className="ingredient-tags">{item.ingredients.map(x => <span key={x}>{x}</span>)}</div>
            ) : (
              <p className="info-missing-note">{t.dishPassport.infoNotProvided}</p>
            )}
          </div>
          {!item.ingredients_verified && (
            <div className="staff-confirm-banner">
              <ShieldCheck size={15} />
              <span>{t.dishPassport.staffConfirm || 'Please confirm house-specific recipe additions or allergens with our staff.'}</span>
            </div>
          )}
          <div className="allergen-note">
            <ShieldCheck size={15} />
            <div>
              <strong>{t.dishPassport.allergenInfo}: </strong>
              {item.allergens.length > 0
                ? `Contains: ${item.allergens.join(', ')}. ${allergyNote}`
                : `${t.dishPassport.noAllergensListed} ${allergyNote}`}
            </div>
          </div>

          <div className="dish-reviews-section">
            <div className="dish-reviews-heading">
              <div>
                <h4><MessageSquareText size={15} /> {t.dishPassport.verifiedReviews}</h4>
                <span>{t.dishPassport.reviewsSubtitle}</span>
              </div>
              {item.review_count > 0 && <strong>{item.average_rating.toFixed(1)} <Star size={14} fill="currentColor" /></strong>}
            </div>
            {reviewsLoading && reviews.length === 0 ? (
              <p className="review-empty">Loading reviews…</p>
            ) : reviewsError && reviews.length === 0 ? (
              <div className="inline-error-retry">
                <p className="review-empty">{reviewsError}</p>
                <button type="button" className="subtle-button" onClick={() => void loadReviews()}>Retry</button>
              </div>
            ) : reviews.length ? (
              <>
                <div className="review-list">
                  {displayedReviews.map(review => (
                    <article className="review-card" key={review.id}>
                      <div className="review-card-head">
                        <strong>{review.reviewer_name}</strong>
                        <span>{'★'.repeat(review.rating)}{'☆'.repeat(5 - review.rating)}</span>
                      </div>
                      <p>{review.comment || 'Enjoyed this dish.'}</p>
                      <small>
                        <span className="verified-review-pill"><Check size={11} /> {t.dishPassport.verifiedOrderBadge}</span>
                        {' · '}{new Date(review.created_at).toLocaleDateString()}
                      </small>
                    </article>
                  ))}
                </div>
                {reviews.length > 3 && (
                  <button type="button" className="text-button" onClick={() => setShowAllReviews(prev => !prev)}>
                    {showAllReviews ? 'Show fewer reviews' : `Show all ${reviews.length} reviews`}
                  </button>
                )}
              </>
            ) : (
              <p className="review-empty">{t.dishPassport.noReviewsYet}</p>
            )}
            <div className="review-form">
              <strong>{t.dishPassport.rateDish}</strong>
              <div className="review-controls">
                <label>Rating
                  <select value={rating} onChange={e => setRating(Number(e.target.value))}>
                    {[5, 4, 3, 2, 1].map(n => <option key={n} value={n}>{n} stars</option>)}
                  </select>
                </label>
                <label>Spice feedback
                  <select value={spiceFeedback} onChange={e => setSpiceFeedback(Number(e.target.value))}>
                    {[1, 2, 3, 4, 5].map(n => <option key={n} value={n}>{n}/5</option>)}
                  </select>
                </label>
              </div>
              <textarea value={reviewText} onChange={e => setReviewText(e.target.value)} maxLength={1200} placeholder="What did you think of this dish?" />
              <button type="button" className="review-submit" onClick={() => void submitReview()} disabled={reviewBusy}>
                {reviewBusy ? 'Submitting…' : t.dishPassport.submitReview} <ArrowRight size={14} />
              </button>
              {reviewMessage && <p className="review-message">{reviewMessage}</p>}
            </div>
          </div>

          <div className="dish-modal-bottom">
            <div>
              <span className="eyebrow">
                {unavailable ? 'STOCK NOTICE' : activePrice === null ? 'PRICE NOTICE' : t.dishPassport.badge}
              </span>
              <motion.strong
                key={justAdded ? 'added' : 'ready'}
                initial={{ scale: 0.94, opacity: 0.7 }}
                animate={{ scale: 1, opacity: 1 }}
                transition={{ duration: 0.2 }}
              >
                {unavailable
                  ? t.dishPassport.currentlyUnavailable
                  : activePrice === null
                    ? t.dishPassport.priceTbc
                    : t.dishPassport.ahhGoodSelection}
              </motion.strong>
            </div>
            <button
              type="button"
              className="primary-button"
              disabled={unavailable || activePrice === null}
              onClick={() => {
                setJustAdded(true)
                onAdd(activeVariant?.id ?? null)
              }}
            >
              {unavailable
                ? t.dishPassport.currentlyUnavailable
                : activePrice === null
                  ? t.dishPassport.priceTbc
                  : <>{activeVariant ? `${t.dishPassport.addToCart} (${activeVariant.label})` : t.dishPassport.addToCart} <Plus size={17} /></>}
            </button>
          </div>
        </div>
      </motion.div>
    </motion.div>
  )
}

function BillDrawer({ sessionId, realtimeTick, t, onClose }: { sessionId: number; realtimeTick: number; t: TranslationDictionary; onClose: () => void }) {
  const [bill, setBill] = useState<BillSummary | null>(null)
  const [splitMode, setSplitMode] = useState<'EQUAL' | 'ITEM' | 'CUSTOM'>('EQUAL')
  const [people, setPeople] = useState(2)
  const peopleRef = useRef(2)
  peopleRef.current = people
  const [itemOwners, setItemOwners] = useState<Record<string, number>>({})
  const [customRupees, setCustomRupees] = useState<string[]>(['', ''])
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const [reloadNonce, setReloadNonce] = useState(0)

  useEffect(() => {
    let active = true
    setError('')
    api<BillSummary>(`/customer/sessions/${sessionId}/bill`, {}, true)
      .then(data => {
        if (!active) return
        setBill(data)
        const eq = distributeEqualPaise(data.total_paise, peopleRef.current)
        setCustomRupees(eq.map(p => (p / 100).toFixed(2)))
      })
      .catch((e: Error) => { if (active) setError(e.message) })
      .finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [sessionId, realtimeTick, reloadNonce])

  const changePeopleCount = (nextCount: number) => {
    const safe = Math.min(30, Math.max(2, nextCount))
    setPeople(safe)
    if (bill) {
      const eq = distributeEqualPaise(bill.total_paise, safe)
      setCustomRupees(eq.map(p => (p / 100).toFixed(2)))
    }
  }

  const equalShares = bill ? distributeEqualPaise(bill.total_paise, people) : []

  const itemSplitShares = useMemo(() => {
    if (!bill) return []
    const personWeights = Array.from({ length: people }, () => 0)
    bill.items.forEach((line, idx) => {
      const ownerKey = `${line.order_id}:${line.item_id ?? idx}`
      const owner = Math.min(people - 1, Math.max(0, itemOwners[ownerKey] ?? (idx % people)))
      personWeights[owner] += line.line_total_paise
    })
    return distributeByWeightsPaise(bill.total_paise, personWeights)
  }, [bill, people, itemOwners])

  const customPaise = customRupees.map(v => Math.max(0, Math.round((Number(v) || 0) * 100)))
  const customDiff = bill ? bill.total_paise - customPaise.reduce((a, b) => a + b, 0) : 0

  const downloadReceipt = () => {
    if (!bill) return
    const title = bill.restaurant_display_name || bill.restaurant_name || 'DineFlow'
    const lines = [
      `${title} (via DineFlow)`,
      `Table ${bill.table_number} | ${bill.orders_count} order(s)`,
      '----------------------------------------',
      ...bill.items.map(l => `${l.quantity}x ${l.item_name}${l.variant_label ? ` (${l.variant_label})` : ''} - ${money(l.line_total_paise)}`),
      '----------------------------------------',
      `Subtotal: ${money(bill.subtotal_paise)}`,
      bill.discount_paise ? `Discount: -${money(bill.discount_paise)}` : '',
      bill.additional_charge_paise ? `Additional Charges: ${money(bill.additional_charge_paise)}` : '',
      `CGST (${(bill.cgst_rate_bps / 100).toFixed(2)}%${bill.tax_inclusive ? ', incl.' : ''}): ${money(bill.cgst_paise)}`,
      `SGST (${(bill.sgst_rate_bps / 100).toFixed(2)}%${bill.tax_inclusive ? ', incl.' : ''}): ${money(bill.sgst_paise)}`,
      `GRAND TOTAL: ${money(bill.total_paise)}`,
    ].filter(Boolean).join('\n')
    const blob = new Blob([lines], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `dineflow-table-${bill.table_number}-bill.txt`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <motion.div className="modal-backdrop cart-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
      <motion.aside className="cart-drawer bill-drawer" initial={{ x: 420 }} animate={{ x: 0 }} exit={{ x: 420 }} onClick={e => e.stopPropagation()}>
        <div className="cart-heading">
          <div><span className="eyebrow">{(bill?.restaurant_display_name || 'TABLE SETTLEMENT').toUpperCase()}</span><h2>{t.ui.billTitle}</h2></div>
          <button type="button" className="modal-close" aria-label={t.ui.close} onClick={onClose}><X size={18} /></button>
        </div>
        {busy && !bill ? (
          <div className="staff-empty"><span>{t.ui.loading}</span></div>
        ) : error && !bill ? (
          <div className="inline-error-retry">
            <p className="inline-error">{error}</p>
            <button type="button" className="subtle-button" onClick={() => { setBusy(true); setReloadNonce(n => n + 1) }}>Retry</button>
          </div>
        ) : bill && (
          <div className="bill-content">
            <div className="bill-meta">
              <span>{t.ui.tableLabel} {bill.table_number}</span>
              <span>{bill.orders_count} {t.nav.orders.toLowerCase()}</span>
            </div>
            {bill.invoices && bill.invoices.length > 0 && (
              <div className="bill-invoice-status">
                {bill.invoices.map(inv => (
                  <span key={inv.id} className={`status-pill ${inv.payment_status.toLowerCase()}`}>
                    {inv.invoice_number} · {inv.payment_status}
                  </span>
                ))}
              </div>
            )}
            {bill.items.length ? (
              <div className="bill-lines">
                {bill.items.map((line, index) => (
                  <div className="bill-line" key={`${line.order_id}-${line.item_id ?? index}`}>
                    <div><strong>{line.item_name}{line.variant_label ? ` (${line.variant_label})` : ''}</strong><small>{line.quantity} × {money(line.unit_price_paise)} · {line.status}</small></div>
                    <b>{money(line.line_total_paise)}</b>
                  </div>
                ))}
              </div>
            ) : (
              <div className="empty-state"><ReceiptText size={34} /><h3>No orders yet</h3><p>Your bill will appear here after an order is placed.</p></div>
            )}
            <div className="bill-totals">
              <div><span>{t.ui.subtotal}</span><strong>{money(bill.subtotal_paise)}</strong></div>
              {(bill.discount_paise || 0) > 0 && <div><span>Discounts</span><strong>-{money(bill.discount_paise)}</strong></div>}
              {(bill.additional_charge_paise || 0) > 0 && <div><span>Additional charges</span><strong>{money(bill.additional_charge_paise)}</strong></div>}
              <div><span>{`CGST (${(bill.cgst_rate_bps / 100).toFixed(2)}%${bill.tax_inclusive ? ' incl.' : ''})`}</span><strong>{money(bill.cgst_paise)}</strong></div>
              <div><span>{`SGST (${(bill.sgst_rate_bps / 100).toFixed(2)}%${bill.tax_inclusive ? ' incl.' : ''})`}</span><strong>{money(bill.sgst_paise)}</strong></div>
              <div className="bill-grand-total"><span>{t.ui.totalPayable}</span><strong>{money(bill.total_paise)}</strong></div>
            </div>
            {bill.is_demo_tax_config && (
              <p className="bill-demo-note"><ShieldCheck size={14} /> {bill.tax_label}.</p>
            )}

            <div className="split-panel">
              <div><span className="eyebrow">GROUP DINING SPLIT</span><h3>Split bill</h3></div>
              <label>Diners <input type="number" min={2} max={30} value={people} onChange={e => changePeopleCount(Number(e.target.value) || 2)} /></label>
            </div>
            <div className="split-mode-tabs">
              {(['EQUAL', 'ITEM', 'CUSTOM'] as const).map(mode => (
                <button
                  type="button"
                  key={mode}
                  className={splitMode === mode ? 'active' : ''}
                  onClick={() => setSplitMode(mode)}
                >
                  {mode === 'EQUAL' ? 'Equal' : mode === 'ITEM' ? 'By items' : 'Custom amounts'}
                </button>
              ))}
            </div>

            {splitMode === 'EQUAL' && (
              <div className="split-shares">{equalShares.map((amount, index) => <div key={index}><span>Person {index + 1}</span><strong>{money(amount)}</strong></div>)}</div>
            )}

            {splitMode === 'ITEM' && (
              <div className="split-item-box">
                {bill.items.map((line, idx) => {
                  const key = `${line.order_id}:${line.item_id ?? idx}`
                  const assigned = Math.min(people - 1, Math.max(0, itemOwners[key] ?? (idx % people)))
                  return (
                    <div className="split-item-assign-row" key={key}>
                      <span>{line.quantity}× {line.item_name} ({money(line.line_total_paise)})</span>
                      <select
                        value={assigned}
                        onChange={e => setItemOwners(prev => ({ ...prev, [key]: Number(e.target.value) }))}
                      >
                        {Array.from({ length: people }, (_, pIdx) => (
                          <option key={pIdx} value={pIdx}>Person {pIdx + 1}</option>
                        ))}
                      </select>
                    </div>
                  )
                })}
                <div className="split-shares">
                  {itemSplitShares.map((amount, idx) => <div key={idx}><span>Person {idx + 1}</span><strong>{money(amount)}</strong></div>)}
                </div>
              </div>
            )}

            {splitMode === 'CUSTOM' && (
              <div className="split-custom-box">
                {customRupees.map((val, idx) => (
                  <label key={idx} className="split-custom-row">
                    <span>Person {idx + 1} (₹)</span>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={val}
                      onChange={e => {
                        const next = [...customRupees]
                        next[idx] = e.target.value
                        setCustomRupees(next)
                      }}
                    />
                  </label>
                ))}
                <div className={`split-diff-banner ${customDiff === 0 ? 'balanced' : 'unbalanced'}`}>
                  {customDiff === 0 ? 'Balanced cleanly to grand total' : `Difference: ${money(Math.abs(customDiff))} (${customDiff > 0 ? 'remaining' : 'over'})`}
                </div>
              </div>
            )}

            <div className="bill-action-row">
              <button type="button" className="subtle-button" onClick={downloadReceipt}><ReceiptText size={14} /> Download receipt</button>
              <button type="button" className="subtle-button" onClick={() => window.print()}>Print view</button>
            </div>
          </div>
        )}
      </motion.aside>
    </motion.div>
  )
}

function CartDrawer({
  lines, total, hasUnavailable, customerNote, allergyNote, t, onNoteChange, busy, onChange, onClose, onOrder,
}: {
  lines: { key: string; item: MenuItem; variantId: number | null; variantLabel: string; unitPricePaise: number | null; quantity: number; unavailable: boolean }[];
  total: number; hasUnavailable: boolean;
  customerNote: string; allergyNote: string; t: TranslationDictionary; onNoteChange: (note: string) => void; busy: boolean;
  onChange: (key: string, delta: number) => void; onClose: () => void; onOrder: () => void;
}) {
  return (
    <motion.div className="modal-backdrop cart-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
      <motion.aside className="cart-drawer" initial={{ x: 420 }} animate={{ x: 0 }} exit={{ x: 420 }} onClick={e => e.stopPropagation()}>
        <div className="cart-heading">
          <div><span className="eyebrow">{t.ui.cartTitle.toUpperCase()}</span><h2>{t.nav.cart}</h2></div>
          <button type="button" className="modal-close" aria-label={t.ui.close} onClick={onClose}><X size={18} /></button>
        </div>
        {lines.length === 0 ? (
          <div className="empty-state"><ShoppingBag size={34} /><h3>{t.ui.cartEmptyTitle}</h3><p>{t.ui.cartEmptySub}</p></div>
        ) : (
          <>
            <div className="cart-lines">
              {lines.map(line => (
                <div className="cart-line" key={line.key}>
                  <div className="cart-line-image"><FoodVisual item={line.item} variant="mini" /></div>
                  <div className="cart-line-info">
                    <strong>{line.item.name}{line.variantLabel ? ` · ${line.variantLabel}` : ''}</strong>
                    <span>{line.unavailable ? 'Currently Unavailable' : money(line.unitPricePaise)}</span>
                    <div className="quantity-control">
                      <button type="button" aria-label={`Decrease ${line.item.name}`} onClick={() => onChange(line.key, -1)}><Minus size={13} /></button>
                      <b>{line.quantity}</b>
                      <button type="button" aria-label={`Increase ${line.item.name}`} disabled={line.unavailable} onClick={() => onChange(line.key, 1)}><Plus size={13} /></button>
                    </div>
                  </div>
                  <strong>{money((line.unitPricePaise ?? 0) * line.quantity)}</strong>
                </div>
              ))}
            </div>
            {hasUnavailable && (
              <p className="inline-error">One or more items in your cart became unavailable. Remove them to proceed.</p>
            )}
            <div className="cart-allergy-note">
              <ShieldCheck size={14} /> <span>{allergyNote}</span>
            </div>
            <div className="cart-note-box">
              <label htmlFor="cart-note">Special instructions / allergies (optional)</label>
              <textarea
                id="cart-note"
                maxLength={1000}
                value={customerNote}
                onChange={e => onNoteChange(e.target.value)}
                placeholder="e.g. Less spicy, no peanuts, serve starters together…"
              />
            </div>
            <div className="cart-total"><span>{t.ui.subtotal}</span><strong>{money(total)}</strong></div>
            <p className="cart-tax-note">Applicable taxes, if any, will be calculated in your final bill.</p>
            <button type="button" className="primary-button full-button" onClick={onOrder} disabled={busy || hasUnavailable}>
              {busy ? t.ui.placingOrder : t.ui.placeOrder} <ArrowRight size={17} />
            </button>
          </>
        )}
      </motion.aside>
    </motion.div>
  )
}
