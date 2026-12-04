import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import {
  ArrowLeft, ArrowRight, BellRing, Check, CircleUserRound, ClipboardList,
  Clock3, Flame, Leaf, MessageSquareText, Minus, Plus, QrCode, ReceiptText,
  Search, Send, ShieldCheck, ShoppingBag, ShoppingCart, Sparkles, Star, X,
} from 'lucide-react'
import {
  api, clearAuth, clearCustomerState, getSavedUser, getToken,
  loadCustomerState, money, saveAuth, saveCustomerState,
} from '../api'
import type {
  BillSummary, CustomerOrder, DiningSession, DishReview,
  MenuCategory, MenuItem, Restaurant,
} from '../types'
import { BrandMark, FoodVisual } from './BrandMark'

function FloatingFoods({ type }: { type: 'VEG' | 'NON_VEG' }) {
  const foods = type === 'VEG'
    ? [{ e: '🥑', x: '7%', y: '15%', d: '0s' }, { e: '🍅', x: '86%', y: '13%', d: '1s' }, { e: '🥦', x: '13%', y: '72%', d: '2s' }, { e: '🥕', x: '88%', y: '76%', d: '.5s' }, { e: '🌽', x: '48%', y: '4%', d: '1.5s' }]
    : [{ e: '🍗', x: '7%', y: '15%', d: '.4s' }, { e: '🍤', x: '86%', y: '13%', d: '1.2s' }, { e: '🥩', x: '13%', y: '72%', d: '1.7s' }, { e: '🍖', x: '88%', y: '76%', d: '.2s' }, { e: '🐟', x: '48%', y: '4%', d: '1.8s' }]
  return (
    <div className="floating-foods" aria-hidden="true">
      {foods.map((f, i) => (
        <span key={i} style={{ left: f.x, top: f.y, animationDelay: f.d }}>{f.e}</span>
      ))}
    </div>
  )
}

export function CustomerExperience() {
  const { slug = 'demo-cafe' } = useParams()
  const [restaurant, setRestaurant] = useState<Restaurant | null>(null)
  const [loadingRestaurant, setLoadingRestaurant] = useState(true)
  const [phase, setPhase] = useState<'entry' | 'categories' | 'menu'>('entry')
  const [tableNumber, setTableNumber] = useState('01')
  const [name, setName] = useState('')
  const [identifier, setIdentifier] = useState('')
  const [otp, setOtp] = useState('')
  const [debugOtp, setDebugOtp] = useState<string | null>(null)
  const [otpSent, setOtpSent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [customerName, setCustomerName] = useState('')
  const [session, setSession] = useState<DiningSession | null>(null)
  const [foodType, setFoodType] = useState<'VEG' | 'NON_VEG'>('VEG')
  const [categories, setCategories] = useState<MenuCategory[]>([])
  const [selectedCategoryId, setSelectedCategoryId] = useState<number | null>(null)
  const [items, setItems] = useState<MenuItem[]>([])
  const [itemCatalog, setItemCatalog] = useState<Record<number, MenuItem>>({})
  const [selectedDish, setSelectedDish] = useState<MenuItem | null>(null)
  const [search, setSearch] = useState('')
  const [cart, setCart] = useState<Record<number, number>>({})
  const [customerNote, setCustomerNote] = useState('')
  const [cartOpen, setCartOpen] = useState(false)
  const [billOpen, setBillOpen] = useState(false)
  const [ordersOpen, setOrdersOpen] = useState(false)
  const [toast, setToast] = useState('')
  const [waiterRequestSent, setWaiterRequestSent] = useState(false)
  const [waiterRequestId, setWaiterRequestId] = useState<number | null>(null)
  const [waiterStatus, setWaiterStatus] = useState('')
  const [orderMessage, setOrderMessage] = useState('')
  const [orderRequestKey, setOrderRequestKey] = useState<string | null>(null)
  const toastTimerRef = useRef<number | null>(null)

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
      if (selectedDish) setSelectedDish(null)
      else if (cartOpen) setCartOpen(false)
      else if (billOpen) setBillOpen(false)
      else if (ordersOpen) setOrdersOpen(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [selectedDish, cartOpen, billOpen, ordersOpen])

  const openCategory = useCallback(async (type: 'VEG' | 'NON_VEG') => {
    setError('')
    setBusy(true)
    try {
      const menu = await api<{ categories: MenuCategory[]; items: MenuItem[] }>(`/public/restaurants/${slug}/menu?food_type=${type}`)
      setCategories(menu.categories)
      setSelectedCategoryId(null)
      setItems(menu.items)
      setItemCatalog(prev => {
        const next = { ...prev }
        for (const item of menu.items) next[item.id] = item
        return next
      })
      setFoodType(type)
      setPhase('menu')
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }, [slug])

  useEffect(() => {
    let active = true
    setLoadingRestaurant(true)
    api<Restaurant>(`/public/restaurants/${slug}`)
      .then(async (rest) => {
        if (!active) return
        setRestaurant(rest)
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
            setCart(savedSnapshot.cart || {})
            setItemCatalog(savedSnapshot.itemCatalog || {})
            setWaiterRequestId(savedSnapshot.waiterRequestId ?? null)
            setWaiterRequestSent(Boolean(savedSnapshot.waiterRequestSent))
            setWaiterStatus(savedSnapshot.waiterStatus || '')
            if (savedSnapshot.phase === 'menu') {
              await openCategory(savedSnapshot.foodType)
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
    return () => {
      active = false
    }
  }, [slug, openCategory])

  useEffect(() => {
    if (!session || phase === 'entry') return
    saveCustomerState(slug, {
      customerName,
      tableNumber,
      session,
      foodType,
      phase,
      cart,
      itemCatalog,
      waiterRequestId,
      waiterRequestSent,
      waiterStatus,
    })
  }, [slug, session, phase, customerName, tableNumber, foodType, cart, itemCatalog, waiterRequestId, waiterRequestSent, waiterStatus])

  const leaveSession = () => {
    clearCustomerState(slug)
    clearAuth()
    setSession(null)
    setCustomerName('')
    setCart({})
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
    if (!tableNumber.trim() || !name.trim() || !identifier.trim()) {
      setError('Enter your table number, name and phone number or email.')
      return
    }
    setBusy(true)
    try {
      const check = await api<{ valid: boolean; table_number: string; message: string }>(
        `/public/restaurants/${slug}/tables/${encodeURIComponent(tableNumber.trim())}/validate`,
      )
      if (!check.valid) throw new Error(check.message)
      const result = await api<{ message: string; debug_otp?: string }>('/auth/customer/request-otp', {
        method: 'POST',
        body: JSON.stringify({ name: name.trim(), identifier: identifier.trim() }),
      })
      setTableNumber(check.table_number)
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
      const dining = await api<DiningSession>('/customer/sessions', {
        method: 'POST',
        body: JSON.stringify({ restaurant_slug: slug, table_number: tableNumber.trim() }),
      }, true)
      setCustomerName(auth.name)
      setTableNumber(dining.table_number)
      setSession(dining)
      setPhase('categories')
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

  const cartItems = useMemo(
    () => Object.keys(cart)
      .map(id => itemCatalog[Number(id)])
      .filter((item): item is MenuItem => Boolean(item && cart[item.id] > 0)),
    [cart, itemCatalog],
  )
  const cartCount = Object.values(cart).reduce<number>((sum, quantity) => sum + Number(quantity), 0)
  const cartTotal = cartItems.reduce((sum, item) => sum + item.price_paise * cart[item.id], 0)

  const addToCart = (item: MenuItem) => {
    setOrderRequestKey(null)
    setItemCatalog(prev => ({ ...prev, [item.id]: item }))
    setCart(prev => ({ ...prev, [item.id]: (prev[item.id] || 0) + 1 }))
    setSelectedDish(null)
    showToast('Ahh! Good selection 😋 Added to your cart.')
  }

  const changeQuantity = (id: number, delta: number) => {
    setOrderRequestKey(null)
    setCart(prev => {
      const nextQty = Math.min(20, Math.max(0, (prev[id] || 0) + delta))
      const next = { ...prev, [id]: nextQty }
      if (nextQty === 0) delete next[id]
      return next
    })
  }

  const placeOrder = async () => {
    if (!session || !cartItems.length) return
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
          items: cartItems.map(item => ({ menu_item_id: item.id, quantity: cart[item.id], note: '' })),
          customer_note: customerNote.trim(),
        }),
      }, true)
      setCart({})
      setCustomerNote('')
      setCartOpen(false)
      setOrderRequestKey(null)
      setOrderMessage(`Order #${result.id} sent to the kitchen`)
      showToast('Your order is on its way to the kitchen!')
    } catch (e) {
      setError((e as Error).message)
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

  if (loadingRestaurant) return <div className="loading-screen"><BrandMark /><span>Preparing your table…</span></div>
  if (!restaurant) return <div className="page-shell"><div className="error-card">Restaurant could not be loaded. {error || 'Please try again.'}</div></div>

  return (
    <div className={`customer-app ${phase === 'menu' ? `theme-${foodType.toLowerCase()}` : ''}`}>
      <header className="topbar">
        <div className="topbar-brand"><BrandMark /><div><strong>DineFlow</strong><span>SCAN · EXPLORE · ORDER</span></div></div>
        <div className="topbar-restaurant"><span className="eyebrow">YOU'RE DINING AT</span><strong>{restaurant.name}</strong></div>
        <div className="topbar-user">
          <div className="user-avatar"><CircleUserRound size={17} /></div>
          <div>
            <span className="eyebrow">CURRENTLY USING</span>
            <strong>{customerName || 'Guest'}{phase !== 'entry' && tableNumber ? ` · Table ${tableNumber}` : ''}</strong>
          </div>
          {phase !== 'entry' && (
            <button type="button" className="switch-table-link" onClick={leaveSession}>Switch table</button>
          )}
        </div>
      </header>

      {phase === 'entry' && (
        <main className="entry-layout">
          <div className="entry-hero">
            <div className="hero-orb orb-one" /><div className="hero-orb orb-two" />
            <span className="pill eyebrow-pill"><Sparkles size={13} /> A FRESH WAY TO DINE</span>
            <h1>Good food.<br /><em>Great moments.</em></h1>
            <p>Explore the menu, discover your next favourite and enjoy a smoother dining experience at {restaurant.name}.</p>
            <div className="entry-perks">
              <span><Check size={15} /> Detailed dish information</span>
              <span><Check size={15} /> Easy table ordering</span>
              <span><Check size={15} /> Help is one tap away</span>
            </div>
            <div className="hero-food-collage">
              <span className="food-plate">🍲</span>
              <span className="food-tomato">🍅</span>
              <span className="food-leaf">🌿</span>
              <span className="food-bowl">🥗</span>
            </div>
          </div>

          <motion.section className="entry-card" initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .5 }}>
            <div className="entry-card-heading">
              <div className="mini-logo"><BrandMark small /></div>
              <div><span className="eyebrow">WELCOME TO</span><h2>{restaurant.name}</h2></div>
            </div>
            {!otpSent ? (
              <form onSubmit={e => { e.preventDefault(); void requestOtp() }}>
                <div className="form-intro"><h3>Let's get you seated.</h3><p>Enter your table and a few details to start exploring.</p></div>
                <label className="field-label" htmlFor="table-input">Your table number</label>
                <div className="input-wrap"><QrCode size={18} /><input id="table-input" value={tableNumber} onChange={e => setTableNumber(e.target.value)} placeholder="e.g. 01" /></div>
                <label className="field-label" htmlFor="name-input">Your name</label>
                <div className="input-wrap"><CircleUserRound size={18} /><input id="name-input" value={name} onChange={e => setName(e.target.value)} placeholder="How should we call you?" /></div>
                <label className="field-label" htmlFor="identifier-input">Phone number or email</label>
                <div className="input-wrap"><Send size={17} /><input id="identifier-input" value={identifier} onChange={e => setIdentifier(e.target.value)} placeholder="you@example.com or +91…" /></div>
                <button type="submit" className="primary-button full-button" disabled={busy}>
                  {busy ? 'Please wait…' : 'Continue to DineFlow'} <ArrowRight size={18} />
                </button>
                <p className="privacy-note"><ShieldCheck size={14} /> Your details are used to manage this dining session.</p>
              </form>
            ) : (
              <form onSubmit={e => { e.preventDefault(); void verifyOtp() }}>
                <div className="form-intro"><h3>Verify it's you.</h3><p>Enter the 6-digit code for <strong>{identifier}</strong>.</p></div>
                {debugOtp && <div className="dev-otp"><span>Local demo OTP</span><strong>{debugOtp}</strong><small>In production this is sent by SMS/email.</small></div>}
                <label className="field-label" htmlFor="otp-input">Verification code</label>
                <div className="input-wrap"><ShieldCheck size={18} /><input id="otp-input" value={otp} onChange={e => setOtp(e.target.value)} inputMode="numeric" maxLength={6} placeholder="6-digit code" /></div>
                <button type="submit" className="primary-button full-button" disabled={busy}>
                  {busy ? 'Verifying…' : 'Verify and enter'} <ArrowRight size={18} />
                </button>
                <button type="button" className="text-button" onClick={() => { setOtpSent(false); setOtp(''); setError('') }}>Change details</button>
              </form>
            )}
            {error && <p className="inline-error">{error}</p>}
            <div className="login-footer">Powered by <strong>DineFlow</strong></div>
          </motion.section>
        </main>
      )}

      {phase === 'categories' && (
        <main className="category-page page-pad">
          <div className="section-heading">
            <span className="eyebrow accent-eyebrow">HELLO, {customerName.toUpperCase()} · TABLE {tableNumber}</span>
            <h1>What are you <em>craving today?</em></h1>
            <p>Choose your food preference to explore the menu.</p>
          </div>
          <div className="category-grid">
            <motion.button type="button" className="category-card veg-card" whileHover={{ y: -7, scale: 1.01 }} whileTap={{ scale: .98 }} onClick={() => void openCategory('VEG')}>
              <FloatingFoods type="VEG" /><div className="category-glow" /><div className="category-symbol"><span>🥬</span></div>
              <span className="category-kicker">FRESH · BRIGHT · DELICIOUS</span>
              <h2>VEG</h2><p>Fresh Choices, Full of Flavour.</p>
              <span className="category-cta">Explore vegetarian <ArrowRight size={17} /></span>
            </motion.button>
            <motion.button type="button" className="category-card nonveg-card" whileHover={{ y: -7, scale: 1.01 }} whileTap={{ scale: .98 }} onClick={() => void openCategory('NON_VEG')}>
              <FloatingFoods type="NON_VEG" /><div className="category-glow" /><div className="category-symbol"><span>🍗</span></div>
              <span className="category-kicker">RICH · BOLD · SATISFYING</span>
              <h2>NON-VEG</h2><p>Bold Flavours, Unforgettable Taste.</p>
              <span className="category-cta">Explore non-veg <ArrowRight size={17} /></span>
            </motion.button>
          </div>
          <div className="category-bottom-note"><Sparkles size={16} /> Every dish has a story. Find yours.</div>
        </main>
      )}

      {phase === 'menu' && (
        <main className="menu-page page-pad">
          <div className="menu-topline">
            <button type="button" className="back-button" onClick={() => setPhase('categories')}><ArrowLeft size={16} /> Food choices</button>
            <span className={`food-type-chip ${foodType.toLowerCase()}`}>
              {foodType === 'VEG' ? <Leaf size={13} /> : <Flame size={13} />} {foodType === 'VEG' ? 'Vegetarian' : 'Non-vegetarian'} menu
            </span>
            <div className="menu-actions">
              <button type="button" className="bill-button" onClick={() => setOrdersOpen(true)}><ClipboardList size={16} /> Orders</button>
              <button type="button" className="bill-button" onClick={() => setBillOpen(true)}><ReceiptText size={16} /> Bill</button>
              <button type="button" className="cart-button" onClick={() => setCartOpen(true)}><ShoppingCart size={17} /> Cart <b>{cartCount}</b></button>
            </div>
          </div>

          <div className="menu-heading">
            <div>
              <span className="eyebrow accent-eyebrow">MADE WITH CARE AT {restaurant.name.toUpperCase()}</span>
              <h1>{foodType === 'VEG' ? 'Fresh & flavourful.' : 'Bold & delicious.'}</h1>
              <p>{foodType === 'VEG' ? 'Plant-powered favourites, made fresh for you.' : 'Satisfying classics and signature favourites.'}</p>
            </div>
            <div className="menu-search"><Search size={17} /><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Find your favourite…" /></div>
          </div>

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

          <div className="food-grid">
            {filteredItems.map((item, i) => (
              <motion.button
                type="button"
                className="food-card"
                key={item.id}
                onClick={() => { setSelectedDish(item); showToast('Ahh! Good selection 😋') }}
                initial={{ opacity: 0, y: 14 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: Math.min(i * .04, .35) }}
                whileHover={{ y: -5 }}
              >
                <div className="food-image">
                  <FoodVisual item={item} />
                  <span className={`food-dot ${item.food_type.toLowerCase()}`} />
                  <span className="food-rating"><Star size={12} fill="currentColor" /> {item.average_rating.toFixed(1)}</span>
                </div>
                <div className="food-card-copy">
                  <div className="food-title-row"><h3>{item.name}</h3><strong>{money(item.price_paise)}</strong></div>
                  <p>{item.description}</p>
                  <div className="food-card-foot">
                    <span><Flame size={13} /> {item.spice_level}/5 spice</span>
                    <span>{item.review_count} reviews</span>
                  </div>
                </div>
                {cart[item.id] > 0 && <span className="food-quantity-badge">{cart[item.id]} in cart</span>}
              </motion.button>
            ))}
          </div>
          {filteredItems.length === 0 && (
            <div className="empty-state"><span>🍽️</span><h3>No dishes found</h3><p>Try another search or category.</p></div>
          )}
        </main>
      )}

      {phase !== 'entry' && (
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
            slug={slug}
            onClose={() => setSelectedDish(null)}
            onAdd={() => addToCart(selectedDish)}
            onReviewUpdated={handleReviewUpdated}
          />
        )}
      </AnimatePresence>
      <AnimatePresence>
        {cartOpen && (
          <CartDrawer
            items={cartItems}
            quantities={cart}
            total={cartTotal}
            customerNote={customerNote}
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
      {error && phase !== 'entry' && (
        <div className="floating-error">
          <span>{error}</span>
          <button type="button" aria-label="Dismiss error" onClick={() => setError('')}><X size={14} /></button>
        </div>
      )}
      <footer className="customer-footer">
        <span>© {new Date().getFullYear()} DineFlow</span>
        <span>Made for good food & better moments</span>
        <Link to="/staff/login">Staff access</Link>
      </footer>
    </div>
  )
}

function DishModal({
  item, slug, onClose, onAdd, onReviewUpdated,
}: {
  item: MenuItem; slug: string; onClose: () => void; onAdd: () => void;
  onReviewUpdated: (menuItemId: number, averageRating: number, reviewCount: number) => void
}) {
  const [reviews, setReviews] = useState<DishReview[]>([])
  const [reviewsLoading, setReviewsLoading] = useState(true)
  const [showAllReviews, setShowAllReviews] = useState(false)
  const [rating, setRating] = useState(5)
  const [spiceFeedback, setSpiceFeedback] = useState(3)
  const [reviewText, setReviewText] = useState('')
  const [reviewBusy, setReviewBusy] = useState(false)
  const [reviewMessage, setReviewMessage] = useState('')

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
        <div className="dish-modal-image"><FoodVisual item={item} /></div>
        <div className="dish-modal-content">
          <span className={`food-type-chip ${item.food_type.toLowerCase()}`}>
            {item.food_type === 'VEG' ? <Leaf size={13} /> : <Flame size={13} />} {item.food_type === 'VEG' ? 'Vegetarian' : 'Non-vegetarian'}
          </span>
          <div className="dish-name-row"><h2>{item.name}</h2><strong>{money(item.price_paise)}</strong></div>
          <p className="dish-description">{item.description}</p>
          <div className="dish-stats">
            <span><Star size={15} fill="currentColor" /> {item.average_rating.toFixed(1)} <small>({item.review_count} reviews)</small></span>
            <span><Flame size={15} /> Spice {item.spice_level}/5</span>
          </div>
          <div className="spice-meter">{[1, 2, 3, 4, 5].map(n => <i key={n} className={n <= item.spice_level ? 'active' : ''} />)}</div>
          <div className="dish-section"><h4>THE CHEF SAYS</h4><p>“{item.chef_description || item.description}”</p></div>
          <div className="dish-section"><h4>WHAT'S INSIDE</h4><div className="ingredient-tags">{item.ingredients.map(x => <span key={x}>{x}</span>)}</div></div>
          {item.allergens.length > 0 && (
            <div className="allergen-note"><ShieldCheck size={15} /> Contains: {item.allergens.join(', ')}. Please tell your server about any allergies.</div>
          )}
          <div className="dish-reviews-section">
            <div className="dish-reviews-heading">
              <div><h4><MessageSquareText size={15} /> DINER REVIEWS</h4><span>Feedback from guests who have tried this dish.</span></div>
              <strong>{item.average_rating.toFixed(1)} <Star size={14} fill="currentColor" /></strong>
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
            <div><span className="eyebrow">CUSTOMER FAVOURITE</span><strong>Ahh! Good selection 😋</strong></div>
            <button type="button" className="primary-button" onClick={onAdd}>Add to cart <Plus size={17} /></button>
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
          <div className="empty-state"><span>🍳</span><h3>No orders placed yet</h3><p>Add dishes to your cart and place an order to track kitchen progress here.</p></div>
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
                      <span>{line.quantity}× {line.item_name}</span>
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
  const [people, setPeople] = useState(2)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    api<BillSummary>(`/customer/sessions/${sessionId}/bill`, {}, true)
      .then(data => { if (active) setBill(data) })
      .catch((e: Error) => { if (active) setError(e.message) })
      .finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [sessionId])

  const shares = bill
    ? Array.from({ length: people }, (_, index) => Math.floor(bill.total_paise / people) + (index < bill.total_paise % people ? 1 : 0))
    : []

  return (
    <motion.div className="modal-backdrop cart-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
      <motion.aside className="cart-drawer bill-drawer" initial={{ x: 420 }} animate={{ x: 0 }} exit={{ x: 420 }} onClick={e => e.stopPropagation()}>
        <div className="cart-heading">
          <div><span className="eyebrow">TABLE SETTLEMENT</span><h2>Your digital bill</h2></div>
          <button type="button" className="modal-close" aria-label="Close bill" onClick={onClose}><X size={18} /></button>
        </div>
        {busy ? (
          <div className="staff-empty"><span>Preparing your bill…</span></div>
        ) : error ? (
          <p className="inline-error">{error}</p>
        ) : bill && (
          <div className="bill-content">
            <div className="bill-meta"><span>{`Table ${bill.table_number}`}</span><span>{bill.orders_count} order(s)</span></div>
            {bill.items.length ? (
              <div className="bill-lines">
                {bill.items.map((line, index) => (
                  <div className="bill-line" key={`${line.order_id}-${line.item_id ?? index}`}>
                    <div><strong>{line.item_name}</strong><small>{line.quantity} × {money(line.unit_price_paise)} · {line.status}</small></div>
                    <b>{money(line.line_total_paise)}</b>
                  </div>
                ))}
              </div>
            ) : (
              <div className="empty-state"><span>🧾</span><h3>No orders yet</h3><p>Your bill will appear here after an order is placed.</p></div>
            )}
            <div className="bill-totals">
              <div><span>Subtotal</span><strong>{money(bill.subtotal_paise)}</strong></div>
              <div><span>{`CGST (${(bill.cgst_rate_bps / 100).toFixed(2)}%)`}</span><strong>{money(bill.cgst_paise)}</strong></div>
              <div><span>{`SGST (${(bill.sgst_rate_bps / 100).toFixed(2)}%)`}</span><strong>{money(bill.sgst_paise)}</strong></div>
              <div className="bill-grand-total"><span>Grand total</span><strong>{money(bill.total_paise)}</strong></div>
            </div>
            {bill.is_demo_tax_config && (
              <p className="bill-demo-note"><ShieldCheck size={14} /> {bill.tax_label}. The restaurant must enter its verified tax configuration before issuing live invoices.</p>
            )}
            <div className="split-panel">
              <div><span className="eyebrow">GROUP DINING</span><h3>Split equally</h3><p>Divide the current table total among the people dining together.</p></div>
              <label>People <input type="number" min={1} max={30} value={people} onChange={e => setPeople(Math.min(30, Math.max(1, Number(e.target.value) || 1)))} /></label>
            </div>
            <div className="split-shares">{shares.map((amount, index) => <div key={index}><span>Person {index + 1}</span><strong>{money(amount)}</strong></div>)}</div>
            <p className="bill-demo-note">This is a bill preview and split calculation. Online payment settlement and official tax invoice issuance require payment-gateway and restaurant tax configuration.</p>
          </div>
        )}
      </motion.aside>
    </motion.div>
  )
}

function CartDrawer({
  items, quantities, total, customerNote, onNoteChange, busy, onChange, onClose, onOrder,
}: {
  items: MenuItem[]; quantities: Record<number, number>; total: number; customerNote: string;
  onNoteChange: (note: string) => void; busy: boolean; onChange: (id: number, delta: number) => void;
  onClose: () => void; onOrder: () => void;
}) {
  return (
    <motion.div className="modal-backdrop cart-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
      <motion.aside className="cart-drawer" initial={{ x: 420 }} animate={{ x: 0 }} exit={{ x: 420 }} onClick={e => e.stopPropagation()}>
        <div className="cart-heading">
          <div><span className="eyebrow">YOUR SELECTION</span><h2>Your cart</h2></div>
          <button type="button" className="modal-close" aria-label="Close cart" onClick={onClose}><X size={18} /></button>
        </div>
        {items.length === 0 ? (
          <div className="empty-state"><span>🛍️</span><h3>Your cart is waiting</h3><p>Add a dish you love and it will appear here.</p></div>
        ) : (
          <>
            <div className="cart-lines">
              {items.map(item => (
                <div className="cart-line" key={item.id}>
                  <div className="cart-line-image"><FoodVisual item={item} /></div>
                  <div className="cart-line-info">
                    <strong>{item.name}</strong>
                    <span>{money(item.price_paise)}</span>
                    <div className="quantity-control">
                      <button type="button" aria-label={`Decrease ${item.name}`} onClick={() => onChange(item.id, -1)}><Minus size={13} /></button>
                      <b>{quantities[item.id]}</b>
                      <button type="button" aria-label={`Increase ${item.name}`} onClick={() => onChange(item.id, 1)}><Plus size={13} /></button>
                    </div>
                  </div>
                  <strong>{money(item.price_paise * quantities[item.id])}</strong>
                </div>
              ))}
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
            <button type="button" className="primary-button full-button" onClick={onOrder} disabled={busy}>
              {busy ? 'Sending order…' : 'Place order'} <ArrowRight size={17} />
            </button>
          </>
        )}
      </motion.aside>
    </motion.div>
  )
}
