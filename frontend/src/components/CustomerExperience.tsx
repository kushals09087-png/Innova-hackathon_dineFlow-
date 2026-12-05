import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import {
  ArrowLeft, ArrowRight, Award, BellRing, Check, ChevronDown, CircleUserRound, ClipboardList,
  Clock3, CupSoda, Flame, IceCreamCone, Leaf, LogOut, MessageSquareText, Minus, Plus, QrCode,
  ReceiptText, Search, Send, ShieldCheck, ShoppingBag, ShoppingCart, Sparkles, Star, X,
} from 'lucide-react'
import {
  api, cartKey, clearAuth, clearCustomerState, distributeByWeightsPaise, distributeEqualPaise,
  getSavedUser, getToken, loadCustomerState, money, saveAuth, saveCustomerState,
} from '../api'
import { BRAND_ASSETS } from '../brandConfig'
import type {
  BillSummary, CustomerOrder, DiningSession, DishReview,
  MealPeriodConfig, MenuCategory, MenuItem, MenuItemVariant, MenuResponse, Restaurant,
} from '../types'
import { BrandBanner, BrandMark, FoodVisual } from './BrandMark'
import { SplashScreen } from './SplashScreen'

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
        { img: '/food-images/paneer-tikka.webp', x: '74%', y: '10%', d: '0s', size: 68 },
        { img: '/food-images/masala-dosa.webp', x: '80%', y: '60%', d: '1.3s', size: 62 },
        { img: '/food-images/idli-sambar-2-pcs.webp', x: '66%', y: '68%', d: '.6s', size: 54 },
      ]
    : [
        { img: '/food-images/chicken-tikka.webp', x: '74%', y: '10%', d: '.3s', size: 68 },
        { img: '/food-images/hyderabadi-chicken-dum-biryani.webp', x: '80%', y: '60%', d: '1.1s', size: 62 },
        { img: '/food-images/butter-chicken.webp', x: '66%', y: '68%', d: '.7s', size: 54 },
      ]
  return (
    <div className="floating-foods" aria-hidden="true">
      {tokens.map((item, idx) => (
        <span
          key={idx}
          className="floating-photo-orb"
          style={{ left: item.x, top: item.y, width: item.size, height: item.size, animationDelay: item.d }}
        >
          <img src={item.img} alt="" loading="lazy" />
        </span>
      ))}
    </div>
  )
}

export function CustomerExperience() {
  const { slug = 'demo-cafe' } = useParams()
  const [showSplash, setShowSplash] = useState(() => {
    if (typeof window === 'undefined') return true
    const params = new URLSearchParams(window.location.search)
    if (params.get('intro') === '1' || params.get('replayIntro') === '1') return true
    const savedSnapshot = loadCustomerState(slug)
    const hasActiveCustomerSession = Boolean(getToken() && getSavedUser()?.role === 'CUSTOMER' && savedSnapshot?.session)
    return !hasActiveCustomerSession
  })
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
  const [secondsUntilChange, setSecondsUntilChange] = useState(0)
  const [restaurantTimezone, setRestaurantTimezone] = useState('Asia/Kolkata')
  const [itemCatalog, setItemCatalog] = useState<Record<number, MenuItem>>({})
  const [selectedVariantByItem, setSelectedVariantByItem] = useState<Record<number, number>>({})
  const [selectedDish, setSelectedDish] = useState<MenuItem | null>(null)
  const [search, setSearch] = useState('')
  const [cart, setCart] = useState<Record<string, number>>({})
  const [cartMeta, setCartMeta] = useState<Record<string, CartEntryMeta>>({})
  const [customerNote, setCustomerNote] = useState('')
  const [cartOpen, setCartOpen] = useState(false)
  const [billOpen, setBillOpen] = useState(false)
  const [ordersOpen, setOrdersOpen] = useState(false)
  const [accountMenuOpen, setAccountMenuOpen] = useState(false)
  const [toast, setToast] = useState('')
  const [waiterRequestSent, setWaiterRequestSent] = useState(false)
  const [waiterRequestId, setWaiterRequestId] = useState<number | null>(null)
  const [waiterStatus, setWaiterStatus] = useState('')
  const [orderMessage, setOrderMessage] = useState('')
  const [orderRequestKey, setOrderRequestKey] = useState<string | null>(null)
  const toastTimerRef = useRef<number | null>(null)

  const handleSplashComplete = useCallback(() => {
    setShowSplash(false)
  }, [])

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

  useEffect(() => {
    return () => {
      if (toastTimerRef.current !== null) window.clearTimeout(toastTimerRef.current)
    }
  }, [])

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      if (accountMenuOpen) setAccountMenuOpen(false)
      else if (selectedDish) setSelectedDish(null)
      else if (cartOpen) setCartOpen(false)
      else if (billOpen) setBillOpen(false)
      else if (ordersOpen) setOrdersOpen(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [accountMenuOpen, selectedDish, cartOpen, billOpen, ordersOpen])

  const fetchMenuForView = useCallback(async (view?: FocusView, silent = false) => {
    if (!silent) setMenuLoading(true)
    try {
      const qs = view === 'VEG' || view === 'NON_VEG'
        ? `?food_type=${view}`
        : view === 'BEVERAGES' || view === 'DESSERTS'
          ? `?category_name=${view}`
          : ''
      const menu = await api<MenuResponse>(`/public/restaurants/${slug}/menu${qs}`)
      setActivePeriod(menu.active_period)
      setNextPeriod(menu.next_period)
      setIsTransition(Boolean(menu.is_transition))
      setTransitionMessage(menu.transition_message || null)
      if (menu.allergy_note) setAllergyNote(menu.allergy_note)
      setSecondsUntilChange(menu.seconds_until_change)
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
      return menu
    } finally {
      if (!silent) setMenuLoading(false)
    }
  }, [slug])

  const openCategory = useCallback(async (view: FocusView) => {
    setError('')
    setBusy(true)
    setSelectedCategoryId(null)
    setFocusView(view)
    setFoodType(view === 'NON_VEG' ? 'NON_VEG' : 'VEG')
    setPhase('menu')
    try {
      await fetchMenuForView(view, false)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }, [fetchMenuForView])

  useEffect(() => {
    let active = true
    setLoadingRestaurant(true)
    api<Restaurant>(`/public/restaurants/${slug}`)
      .then(async (rest) => {
        if (!active) return
        setRestaurant(rest)
        setRestaurantTimezone(rest.timezone || 'Asia/Kolkata')
        void fetchMenuForView(undefined, true).catch(() => { /* Period banner optional on initial load */ })
        const savedUser = getSavedUser()
        const savedSnapshot = loadCustomerState(slug)
        if (getToken() && savedUser?.role === 'CUSTOMER' && savedSnapshot?.session) {
          try {
            await api<BillSummary>(`/customer/sessions/${savedSnapshot.session.id}/bill`, {}, true)
            if (!active) return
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
            if (savedSnapshot.phase === 'menu') {
              await openCategory(restoredView)
            } else {
              setPhase('categories')
            }
          } catch {
            clearCustomerState(slug)
          }
        }
      })
      .catch((e: Error) => {
        if (active) setError(e.message)
      })
      .finally(() => {
        if (active) setLoadingRestaurant(false)
      })
    const refreshTimer = window.setInterval(() => {
      void api<Restaurant>(`/public/restaurants/${slug}`).then(setRestaurant).catch(() => {})
    }, 30_000)
    return () => {
      active = false
      window.clearInterval(refreshTimer)
    }
  }, [slug, openCategory, fetchMenuForView])

  // Automatic meal-period boundary timer + background sync so menu updates without manual page refresh
  useEffect(() => {
    if (phase !== 'menu' && phase !== 'categories') return
    const targetView = phase === 'menu' ? focusView : undefined
    const boundaryMs = secondsUntilChange > 0 ? Math.min(secondsUntilChange + 1, 1800) * 1000 : 60_000
    const boundaryTimer = window.setTimeout(() => {
      void fetchMenuForView(targetView, true).catch(() => {})
    }, boundaryMs)
    const heartbeatTimer = window.setInterval(() => {
      void fetchMenuForView(targetView, true).catch(() => {})
    }, 30_000)
    return () => {
      window.clearTimeout(boundaryTimer)
      window.clearInterval(heartbeatTimer)
    }
  }, [phase, focusView, secondsUntilChange, fetchMenuForView])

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
    clearCustomerState(slug)
    clearAuth()
    setAccountMenuOpen(false)
    setSession(null)
    setCustomerName('')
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

  const filteredItems = useMemo(() => {
    const query = search.trim().toLowerCase()
    return items.filter(item => {
      if (selectedCategoryId !== null && item.category_id !== selectedCategoryId) return false
      if (!query) return true
      return item.name.toLowerCase().includes(query) || item.description.toLowerCase().includes(query)
    })
  }, [items, search, selectedCategoryId])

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
      setOrderMessage(`Order #${result.id} sent to the kitchen`)
      showToast('Your order is on its way to the kitchen!')
    } catch (e) {
      setError((e as Error).message)
      void fetchMenuForView(focusView, true).catch(() => {})
    } finally {
      setBusy(false)
    }
  }

  const callWaiter = async () => {
    if (!session) return
    if (waiterRequestSent && waiterStatus !== 'COMPLETED' && waiterStatus !== 'CANCELLED') return
    setBusy(true)
    try {
      const result = await api<{ id: number; status: string; message: string }>('/customer/service-requests', {
        method: 'POST',
        body: JSON.stringify({ session_id: session.id, request_type: 'CALL_WAITER' }),
      }, true)
      setWaiterRequestSent(true)
      setWaiterRequestId(result.id)
      setWaiterStatus(result.status)
      showToast(result.message || 'Waiters have been notified.')
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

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
    if (!waiterRequestId || !session) return
    let active = true
    let timer: number | undefined
    const poll = async () => {
      try {
        const res = await api<{ status: string }>(`/customer/service-requests/${waiterRequestId}`, {}, true)
        if (!active) return
        setWaiterStatus(res.status)
        if (res.status === 'COMPLETED' || res.status === 'CANCELLED') {
          setWaiterRequestSent(false)
          setWaiterRequestId(null)
          if (timer) window.clearInterval(timer)
        }
      } catch {
        /* Keep the last known state while the network recovers. */
      }
    }
    poll()
    timer = window.setInterval(poll, 4000)
    return () => {
      active = false
      if (timer) window.clearInterval(timer)
    }
  }, [waiterRequestId, session?.id])

  if (loadingRestaurant && !showSplash) {
    return <div className="loading-screen"><BrandMark /><span>Preparing your table…</span></div>
  }
  if (!restaurant && !loadingRestaurant) {
    return <div className="page-shell"><div className="error-card">Restaurant could not be loaded. {error || 'Please try again.'}</div></div>
  }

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

      <header className="topbar">
        <div className="topbar-brand"><BrandMark /><div><strong>Dine<em className="flow-accent">Flow</em></strong><span>SCAN • EXPLORE • ORDER</span></div></div>
        <div className="topbar-restaurant"><span className="eyebrow">YOU'RE DINING AT</span><strong>{displayRestaurantName}</strong></div>
        <div className="topbar-user-wrap">
          <button
            type="button"
            className="topbar-user topbar-account-btn"
            aria-expanded={accountMenuOpen}
            onClick={() => setAccountMenuOpen(prev => !prev)}
          >
            <div className="user-avatar"><CircleUserRound size={17} /></div>
            <div>
              <span className="eyebrow">CURRENTLY USING</span>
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
                  <ClipboardList size={14} /> Your orders
                </button>
                <button type="button" onClick={() => { setAccountMenuOpen(false); setBillOpen(true) }}>
                  <ReceiptText size={14} /> Digital bill & split
                </button>
                <button type="button" onClick={() => { setAccountMenuOpen(false); setPhase('table') }}>
                  <QrCode size={14} /> Switch table
                </button>
                <button type="button" className="danger-menu-btn" onClick={leaveSession}>
                  <LogOut size={14} /> Sign out
                </button>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </header>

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
                <img src="/food-images/hyderabadi-chicken-dum-biryani.webp" alt="Hyderabadi Chicken Dum Biryani" />
                <span>Royal Biryanis</span>
              </div>
              <div className="hero-showcase-card">
                <img src="/food-images/paneer-tikka.webp" alt="Paneer Tikka" />
                <span>Chef's Signatures</span>
              </div>
              <div className="hero-showcase-card">
                <img src="/food-images/masala-lemonade.webp" alt="Masala Lemonade" />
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
                <p className="privacy-note"><ShieldCheck size={14} /> Next you'll choose your dining table.</p>
              </form>
            ) : (
              <form onSubmit={e => { e.preventDefault(); void verifyOtp() }}>
                <div className="form-intro"><h3>Verify it's you.</h3><p>Enter the 6-digit code sent to <strong>{identifier}</strong>.</p></div>
                {debugOtp && <div className="dev-otp"><span>Local demo OTP</span><strong>{debugOtp}</strong><small>In production this is sent by SMS/email.</small></div>}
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
              <button type="button" className="text-button replay-intro-link" onClick={() => setShowSplash(true)}>Replay intro</button>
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
                  placeholder="e.g. 01, 02, 05"
                  autoFocus
                />
              </div>
              <button type="submit" className="primary-button full-button" disabled={busy}>
                {busy ? 'Validating table…' : 'Open Digital Menu'} <ArrowRight size={18} />
              </button>
            </form>
            {error && <p className="inline-error">{error}</p>}
            <div className="login-footer">Need a different account? <button type="button" className="text-button" onClick={leaveSession}>Sign out</button></div>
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
            <h1>What are you <em>craving today?</em></h1>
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
                <img src="/food-images/paneer-butter-masala.webp" alt="Vegetarian cuisine" />
              </div>
              <span className="category-kicker">FRESH · BRIGHT · DELICIOUS</span>
              <h2>VEG</h2>
              <p>Fresh Choices, Full of Flavour.</p>
              <span className="category-cta">Explore vegetarian <ArrowRight size={17} /></span>
            </motion.button>
            <motion.button type="button" className="category-card nonveg-card" whileHover={{ y: -7, scale: 1.01 }} whileTap={{ scale: .98 }} onClick={() => void openCategory('NON_VEG')}>
              <FloatingFoods type="NON_VEG" />
              <div className="category-glow" />
              <div className="category-photo-badge">
                <img src="/food-images/butter-chicken.webp" alt="Non-vegetarian cuisine" />
              </div>
              <span className="category-kicker">RICH · BOLD · SATISFYING</span>
              <h2>NON-VEG</h2>
              <p>Bold Flavours, Unforgettable Taste.</p>
              <span className="category-cta">Explore non-veg <ArrowRight size={17} /></span>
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
                <strong>All-Day Beverages · Refresh & Recharge</strong>
                <small>All-day coolers, mocktails, lassi and shakes</small>
              </div>
              <ArrowRight size={16} />
            </motion.button>
            <motion.button type="button" className="allday-shortcut-card" whileHover={{ y: -3 }} onClick={() => void openCategory('DESSERTS')}>
              <span className="allday-shortcut-icon"><IceCreamCone size={19} /></span>
              <div>
                <strong>All-Day Desserts · Something Sweet</strong>
                <small>Traditional and modern desserts</small>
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
            <button type="button" className="back-button" onClick={() => setPhase('categories')}><ArrowLeft size={16} /> Food choices</button>
            <div className="menu-badges-row">
              {([
                ['VEG', 'Vegetarian', <Leaf key="v" size={13} />],
                ['NON_VEG', 'Non-Vegetarian', <Flame key="n" size={13} />],
                ['BEVERAGES', 'Beverages', <CupSoda key="b" size={13} />],
                ['DESSERTS', 'Desserts', <IceCreamCone key="d" size={13} />],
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
              <button type="button" className="bill-button" onClick={() => setOrdersOpen(true)}><ClipboardList size={16} /> Orders</button>
              <button type="button" className="bill-button" onClick={() => setBillOpen(true)}><ReceiptText size={16} /> Bill</button>
              <button type="button" className="cart-button" onClick={() => setCartOpen(true)}><ShoppingCart size={17} /> Cart <b>{cartCount}</b></button>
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
            <div className="menu-search"><Search size={17} /><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Find your favourite…" /></div>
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
              {groupedMenuSections.map(({ category, dishes }) => (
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
                            onClick={() => {
                              setSelectedDish(item)
                              if (canOrder) showToast('Ahh! Good selection! 😋')
                            }}
                          >
                            <div className="food-image">
                              <FoodVisual item={item} />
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
                                <span>{item.review_count > 0 ? `${item.review_count} reviews` : 'Tap for details'}</span>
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
                              className={`card-add-btn ${inCartQty > 0 ? 'in-cart' : ''}`}
                              disabled={!canOrder}
                              onClick={() => addToCart(item, activeVar?.id ?? null)}
                            >
                              {unavailable
                                ? 'Currently Unavailable'
                                : unpriced
                                  ? 'Price to be confirmed'
                                  : inCartQty > 0
                                    ? <>Add more ({inCartQty} in cart) <Plus size={14} /></>
                                    : <>Add{activeVar ? ` ${activeVar.label}` : ' to Cart'} <Plus size={14} /></>}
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

      {phase !== 'entry' && phase !== 'table' && (
        <button
          type="button"
          className={`waiter-fab ${waiterRequestSent ? 'sent' : ''}`}
          onClick={() => void callWaiter()}
          disabled={busy || (waiterRequestSent && waiterStatus !== 'COMPLETED' && waiterStatus !== 'CANCELLED')}
        >
          {waiterStatus === 'ACCEPTED' || waiterStatus === 'COMPLETED' ? <Check size={20} /> : <BellRing size={20} />}
          <span>
            {waiterStatus === 'ACCEPTED'
              ? 'Waiter is on the way'
              : waiterStatus === 'COMPLETED'
                ? 'Call waiter again'
                : waiterRequestSent
                  ? 'Waiter notified'
                  : 'CALL WAITER'}
          </span>
        </button>
      )}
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
            onClose={() => setSelectedDish(null)}
            onAdd={(variantId) => addToCart(selectedDish, variantId)}
            onReviewUpdated={handleReviewUpdated}
          />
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
            onNoteChange={setCustomerNote}
            busy={busy}
            onChange={changeQuantity}
            onClose={() => setCartOpen(false)}
            onOrder={() => void placeOrder()}
          />
        )}
      </AnimatePresence>
      <AnimatePresence>
        {ordersOpen && session && <OrdersDrawer sessionId={session.id} onClose={() => setOrdersOpen(false)} />}
      </AnimatePresence>
      <AnimatePresence>
        {billOpen && session && <BillDrawer sessionId={session.id} onClose={() => setBillOpen(false)} />}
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
          <button type="button" className="text-button" onClick={() => setShowSplash(true)}>Replay intro</button>
          <Link to="/staff/login">Staff access</Link>
        </span>
      </footer>
    </div>
  )
}

function DishModal({
  item, initialVariantId, slug, allergyNote, onClose, onAdd, onReviewUpdated,
}: {
  item: MenuItem; initialVariantId: number | null; slug: string; allergyNote: string;
  onClose: () => void; onAdd: (variantId: number | null) => void;
  onReviewUpdated: (menuItemId: number, averageRating: number, reviewCount: number) => void
}) {
  const [selectedVariantId, setSelectedVariantId] = useState<number | null>(initialVariantId)
  const [reviews, setReviews] = useState<DishReview[]>([])
  const [reviewsLoading, setReviewsLoading] = useState(true)
  const [showAllReviews, setShowAllReviews] = useState(false)
  const [rating, setRating] = useState(5)
  const [spiceFeedback, setSpiceFeedback] = useState(3)
  const [reviewText, setReviewText] = useState('')
  const [reviewBusy, setReviewBusy] = useState(false)
  const [reviewMessage, setReviewMessage] = useState('')

  const variants = item.variants || []
  const activeVariant = variants.find(v => v.id === selectedVariantId) || getDefaultVariant(item)
  const activePrice = activeVariant?.price_paise ?? item.price_paise
  const unavailable = !item.is_available || item.availability_status !== 'AVAILABLE' || (activeVariant ? !activeVariant.is_available : false)

  useEffect(() => {
    setSelectedVariantId(initialVariantId)
  }, [initialVariantId, item.id])

  const loadReviews = useCallback(async () => {
    setReviewsLoading(true)
    try {
      setReviews(await api<DishReview[]>(`/public/restaurants/${slug}/menu/items/${item.id}/reviews`))
    } catch {
      setReviews([])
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
      <motion.div className="dish-modal" initial={{ opacity: 0, y: 30, scale: .97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 20 }} onClick={e => e.stopPropagation()}>
        <button type="button" className="modal-close" aria-label="Close dish details" onClick={onClose}><X size={19} /></button>
        <div className="dish-modal-image"><FoodVisual item={item} eager /></div>
        <div className="dish-modal-content">
          <div className="dish-chip-row">
            <span className={`food-type-chip ${item.food_type.toLowerCase()}`}>
              {item.food_type === 'VEG' ? <Leaf size={13} /> : <Flame size={13} />} {item.food_type === 'VEG' ? 'Vegetarian' : 'Non-vegetarian'}
            </span>
            {item.is_chef_signature && (
              <span className="chef-sig-modal-pill"><Award size={13} /> Chef's Signature</span>
            )}
            {unavailable && <span className="unavailable-chip">Currently Unavailable</span>}
          </div>
          <div className="dish-name-row"><h2>{item.name}</h2><strong>{money(activePrice)}</strong></div>
          <p className="dish-description">
            {item.description || 'Not specified in source menu.'}
          </p>
          {variants.length > 0 && (
            <div className="dish-variants-box">
              <h4>CHOOSE OPTION</h4>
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
          <div className="dish-stats">
            <span>
              <Star size={15} fill={item.review_count > 0 ? 'currentColor' : 'none'} />{' '}
              {item.review_count > 0 ? (
                <>{item.average_rating.toFixed(1)} <small>({item.review_count} reviews)</small></>
              ) : (
                <small>No ratings yet</small>
              )}
            </span>
            <span>
              <Flame size={15} />{' '}
              {item.spice_profile && item.spice_profile !== 'Not specified'
                ? item.spice_profile
                : item.spice_level !== null
                  ? `Spice ${item.spice_level}/5`
                  : 'Spice: Not specified in source menu'}
            </span>
          </div>
          {item.spice_level !== null && (
            <div className="spice-meter">{[1, 2, 3, 4, 5].map(n => <i key={n} className={n <= item.spice_level! ? 'active' : ''} />)}</div>
          )}
          <div className="dish-section">
            <h4>THE CHEF SAYS</h4>
            <p>{item.chef_description ? `“${item.chef_description}”` : 'Information not provided by restaurant.'}</p>
          </div>
          <div className="dish-section">
            <h4>WHAT'S INSIDE</h4>
            {item.ingredients.length > 0 ? (
              <div className="ingredient-tags">{item.ingredients.map(x => <span key={x}>{x}</span>)}</div>
            ) : (
              <p className="info-missing-note">Information not provided by restaurant.</p>
            )}
          </div>
          <div className="allergen-note">
            <ShieldCheck size={15} />
            {item.allergens.length > 0
              ? `Contains: ${item.allergens.join(', ')}. ${allergyNote}`
              : allergyNote}
          </div>

          <div className="dish-reviews-section">
            <div className="dish-reviews-heading">
              <div><h4><MessageSquareText size={15} /> DINER REVIEWS</h4><span>Feedback from guests who have tried this dish.</span></div>
              {item.review_count > 0 && <strong>{item.average_rating.toFixed(1)} <Star size={14} fill="currentColor" /></strong>}
            </div>
            {reviewsLoading ? (
              <p className="review-empty">Loading reviews…</p>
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
                      <small>{review.is_verified ? 'Verified order' : 'Guest review'} · {new Date(review.created_at).toLocaleDateString()}</small>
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
              <p className="review-empty">No written reviews yet. Be the first to share your experience after ordering.</p>
            )}
            <div className="review-form">
              <strong>Rate this dish</strong>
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
                {reviewBusy ? 'Submitting…' : 'Submit verified review'} <ArrowRight size={14} />
              </button>
              {reviewMessage && <p className="review-message">{reviewMessage}</p>}
            </div>
          </div>

          <div className="dish-modal-bottom">
            <div>
              <span className="eyebrow">
                {unavailable ? 'STOCK NOTICE' : activePrice === null ? 'PRICE NOTICE' : 'CUSTOMER FAVOURITE'}
              </span>
              <strong>
                {unavailable
                  ? 'Currently Unavailable'
                  : activePrice === null
                    ? 'Price to be confirmed'
                    : 'Ahh! Good selection! 😋'}
              </strong>
            </div>
            <button type="button" className="primary-button" disabled={unavailable || activePrice === null} onClick={() => onAdd(activeVariant?.id ?? null)}>
              {unavailable
                ? 'Currently Unavailable'
                : activePrice === null
                  ? 'Price to be confirmed'
                  : <>Add{activeVariant ? ` (${activeVariant.label})` : ' to Cart'} <Plus size={17} /></>}
            </button>
          </div>
        </div>
      </motion.div>
    </motion.div>
  )
}

function OrdersDrawer({ sessionId, onClose }: { sessionId: number; onClose: () => void }) {
  const [orders, setOrders] = useState<CustomerOrder[]>([])
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')

  const loadOrders = useCallback(async () => {
    try {
      setOrders(await api<CustomerOrder[]>(`/customer/sessions/${sessionId}/orders`, {}, true))
      setError('')
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }, [sessionId])

  useEffect(() => {
    void loadOrders()
    const timer = window.setInterval(() => void loadOrders(), 5000)
    return () => window.clearInterval(timer)
  }, [loadOrders])

  return (
    <motion.div className="modal-backdrop cart-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
      <motion.aside className="cart-drawer bill-drawer" initial={{ x: 420 }} animate={{ x: 0 }} exit={{ x: 420 }} onClick={e => e.stopPropagation()}>
        <div className="cart-heading">
          <div><span className="eyebrow">KITCHEN PROGRESS</span><h2>Your orders</h2></div>
          <button type="button" className="modal-close" aria-label="Close orders" onClick={onClose}><X size={18} /></button>
        </div>
        {busy ? (
          <div className="staff-empty"><span>Loading your orders…</span></div>
        ) : error ? (
          <p className="inline-error">{error}</p>
        ) : orders.length === 0 ? (
          <div className="empty-state"><ClipboardList size={34} /><h3>No orders placed yet</h3><p>Add dishes to your cart and place an order to track kitchen progress here.</p></div>
        ) : (
          <div className="customer-orders-list">
            {orders.map(order => (
              <div className="customer-order-card" key={order.id}>
                <div className="customer-order-head">
                  <div>
                    <strong>Order #{order.id}</strong>
                    <small><Clock3 size={11} /> {new Date(order.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</small>
                  </div>
                  <span className={`status-pill ${order.status.toLowerCase()}`}>{order.status}</span>
                </div>
                {order.customer_note && <p className="customer-order-note">Note: {order.customer_note}</p>}
                <div className="customer-order-items">
                  {order.items.map(line => (
                    <div className="customer-order-item" key={line.id}>
                      <span>{line.quantity}× {line.item_name}{line.variant_label ? ` (${line.variant_label})` : ''}</span>
                      <span className={`status-pill ${line.status.toLowerCase()}`}>{line.status}</span>
                    </div>
                  ))}
                </div>
                <div className="customer-order-foot">
                  <span>Order total</span>
                  <strong>{money(order.total_paise)}</strong>
                </div>
              </div>
            ))}
          </div>
        )}
      </motion.aside>
    </motion.div>
  )
}

function BillDrawer({ sessionId, onClose }: { sessionId: number; onClose: () => void }) {
  const [bill, setBill] = useState<BillSummary | null>(null)
  const [splitMode, setSplitMode] = useState<'EQUAL' | 'ITEM' | 'CUSTOM'>('EQUAL')
  const [people, setPeople] = useState(2)
  const [itemOwners, setItemOwners] = useState<Record<number, number>>({})
  const [customRupees, setCustomRupees] = useState<string[]>(['', ''])
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    api<BillSummary>(`/customer/sessions/${sessionId}/bill`, {}, true)
      .then(data => {
        if (!active) return
        setBill(data)
        const eq = distributeEqualPaise(data.total_paise, 2)
        setCustomRupees(eq.map(p => (p / 100).toFixed(2)))
      })
      .catch((e: Error) => { if (active) setError(e.message) })
      .finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [sessionId])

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
      const owner = Math.min(people - 1, Math.max(0, itemOwners[line.item_id ?? idx] ?? (idx % people)))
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
          <div><span className="eyebrow">{(bill?.restaurant_display_name || 'TABLE SETTLEMENT').toUpperCase()}</span><h2>Your digital bill</h2></div>
          <button type="button" className="modal-close" aria-label="Close bill" onClick={onClose}><X size={18} /></button>
        </div>
        {busy ? (
          <div className="staff-empty"><span>Preparing your bill…</span></div>
        ) : error ? (
          <p className="inline-error">{error}</p>
        ) : bill && (
          <div className="bill-content">
            <div className="bill-meta">
              <span>Table {bill.table_number}</span>
              <span>{bill.orders_count} order(s)</span>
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
              <div><span>Subtotal</span><strong>{money(bill.subtotal_paise)}</strong></div>
              {(bill.discount_paise || 0) > 0 && <div><span>Discounts</span><strong>-{money(bill.discount_paise)}</strong></div>}
              {(bill.additional_charge_paise || 0) > 0 && <div><span>Additional charges</span><strong>{money(bill.additional_charge_paise)}</strong></div>}
              <div><span>{`CGST (${(bill.cgst_rate_bps / 100).toFixed(2)}%${bill.tax_inclusive ? ' incl.' : ''})`}</span><strong>{money(bill.cgst_paise)}</strong></div>
              <div><span>{`SGST (${(bill.sgst_rate_bps / 100).toFixed(2)}%${bill.tax_inclusive ? ' incl.' : ''})`}</span><strong>{money(bill.sgst_paise)}</strong></div>
              <div className="bill-grand-total"><span>Grand total</span><strong>{money(bill.total_paise)}</strong></div>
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
                  const key = line.item_id ?? idx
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
  lines, total, hasUnavailable, customerNote, allergyNote, onNoteChange, busy, onChange, onClose, onOrder,
}: {
  lines: { key: string; item: MenuItem; variantId: number | null; variantLabel: string; unitPricePaise: number | null; quantity: number; unavailable: boolean }[];
  total: number; hasUnavailable: boolean;
  customerNote: string; allergyNote: string; onNoteChange: (note: string) => void; busy: boolean;
  onChange: (key: string, delta: number) => void; onClose: () => void; onOrder: () => void;
}) {
  return (
    <motion.div className="modal-backdrop cart-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
      <motion.aside className="cart-drawer" initial={{ x: 420 }} animate={{ x: 0 }} exit={{ x: 420 }} onClick={e => e.stopPropagation()}>
        <div className="cart-heading">
          <div><span className="eyebrow">YOUR SELECTION</span><h2>Your cart</h2></div>
          <button type="button" className="modal-close" aria-label="Close cart" onClick={onClose}><X size={18} /></button>
        </div>
        {lines.length === 0 ? (
          <div className="empty-state"><ShoppingBag size={34} /><h3>Your cart is waiting</h3><p>Add a dish you love and it will appear here.</p></div>
        ) : (
          <>
            <div className="cart-lines">
              {lines.map(line => (
                <div className="cart-line" key={line.key}>
                  <div className="cart-line-image"><FoodVisual item={line.item} /></div>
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
            <div className="cart-total"><span>Item subtotal</span><strong>{money(total)}</strong></div>
            <p className="cart-tax-note">Applicable taxes, if any, will be calculated in your final bill.</p>
            <button type="button" className="primary-button full-button" onClick={onOrder} disabled={busy || hasUnavailable}>
              {busy ? 'Sending order…' : 'Place order'} <ArrowRight size={17} />
            </button>
          </>
        )}
      </motion.aside>
    </motion.div>
  )
}
