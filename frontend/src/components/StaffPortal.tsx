import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { motion } from 'framer-motion'
import {
  ArrowLeft, ArrowRight, BellRing, Check, ChefHat, Clock3, Flame,
  Leaf, LogOut, Plus, QrCode, Search, ShieldCheck, Users, Utensils, X,
} from 'lucide-react'
import { api, clearAuth, getSavedUser, getStaffWebSocketUrl, getToken, money, saveAuth } from '../api'
import type {
  AuthUser, ManagerMenuResponse, ManagerOverview, ManagerStaffMember,
  ManagerTable, ServiceRequest, StaffMe, StaffOrder, TaxConfig,
} from '../types'
import { BrandMark } from './BrandMark'

function useStaffRealtime(restaurantId: number | undefined, enabled: boolean, onEvent: () => void): boolean {
  const [connected, setConnected] = useState(false)
  const callbackRef = useRef(onEvent)
  callbackRef.current = onEvent

  useEffect(() => {
    if (!restaurantId || !enabled) {
      setConnected(false)
      return
    }
    let cancelled = false
    let ws: WebSocket | null = null
    let retryTimer: number | undefined
    let attempt = 0

    const connect = () => {
      if (cancelled) return
      getStaffWebSocketUrl(restaurantId)
        .then(url => {
          if (cancelled) return
          const socket = new WebSocket(url)
          ws = socket
          socket.onopen = () => {
            attempt = 0
            if (!cancelled) setConnected(true)
          }
          socket.onmessage = () => {
            callbackRef.current()
          }
          socket.onerror = () => {
            socket.close()
          }
          socket.onclose = () => {
            if (cancelled) return
            setConnected(false)
            const delay = Math.min(15000, 2000 * (2 ** attempt))
            attempt = Math.min(attempt + 1, 4)
            retryTimer = window.setTimeout(connect, delay)
          }
        })
        .catch(() => {
          if (cancelled) return
          setConnected(false)
          const delay = Math.min(15000, 2000 * (2 ** attempt))
          attempt = Math.min(attempt + 1, 4)
          retryTimer = window.setTimeout(connect, delay)
        })
    }

    connect()
    return () => {
      cancelled = true
      setConnected(false)
      if (retryTimer) window.clearTimeout(retryTimer)
      ws?.close()
    }
  }, [restaurantId, enabled])

  return connected
}

export function StaffLogin() {
  const navigate = useNavigate()
  const [role, setRole] = useState<'MANAGER' | 'WAITER' | 'KITCHEN'>('MANAGER')
  const [email, setEmail] = useState('manager@dineflow.local')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const demoCredentials: Record<string, string> = {
    MANAGER: 'manager@dineflow.local',
    WAITER: 'waiter@dineflow.local',
    KITCHEN: 'kitchen@dineflow.local',
  }

  const chooseRole = (next: 'MANAGER' | 'WAITER' | 'KITCHEN') => {
    setRole(next)
    setEmail(demoCredentials[next])
    setError('')
  }

  const submit = async () => {
    setBusy(true)
    setError('')
    try {
      const result = await api<{ access_token: string; role: string; name: string; restaurant_id: number }>(
        '/auth/staff/login',
        { method: 'POST', body: JSON.stringify({ email, password }) },
      )
      if (result.role !== role) {
        throw new Error(`This account belongs to ${result.role.toLowerCase()}, not ${role.toLowerCase()}.`)
      }
      saveAuth(result.access_token, result)
      navigate(`/staff/${role.toLowerCase()}`)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="staff-login-page">
      <div className="staff-login-brand"><BrandMark /><div><strong>DineFlow</strong><span>RESTAURANT OPERATIONS</span></div></div>
      <motion.div className="staff-login-card" initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }}>
        <span className="eyebrow">TEAM PORTAL</span>
        <h1>Welcome back.</h1>
        <p>Choose your workspace to sign in.</p>
        <div className="role-tabs">
          <button type="button" className={role === 'MANAGER' ? 'active' : ''} onClick={() => chooseRole('MANAGER')}><ShieldCheck size={16} /> Manager</button>
          <button type="button" className={role === 'WAITER' ? 'active' : ''} onClick={() => chooseRole('WAITER')}><Users size={16} /> Waiter</button>
          <button type="button" className={role === 'KITCHEN' ? 'active' : ''} onClick={() => chooseRole('KITCHEN')}><ChefHat size={16} /> Kitchen</button>
        </div>
        <form onSubmit={e => { e.preventDefault(); void submit() }}>
          <label className="field-label" htmlFor="staff-email">Work email</label>
          <div className="input-wrap"><ShieldCheck size={17} /><input id="staff-email" value={email} onChange={e => setEmail(e.target.value)} /></div>
          <label className="field-label" htmlFor="staff-password">Password</label>
          <div className="input-wrap"><ShieldCheck size={17} /><input id="staff-password" type="password" value={password} onChange={e => setPassword(e.target.value)} /></div>
          <button type="submit" className="primary-button full-button" disabled={busy}>
            {busy ? 'Signing in…' : `Sign in as ${role.toLowerCase()}`} <ArrowRight size={17} />
          </button>
        </form>
        {error && <p className="inline-error">{error}</p>}
        <div className="demo-note"><strong>Local demo account</strong><span>Use the prefilled email and password shown in README.md.</span></div>
        <Link className="text-button back-customer" to="/r/demo-cafe"><ArrowLeft size={15} /> Back to customer menu</Link>
      </motion.div>
    </div>
  )
}

export function StaffWorkspace() {
  const { area = 'waiter' } = useParams()
  const navigate = useNavigate()
  const user = getSavedUser() as AuthUser | null
  const token = getToken()
  const [me, setMe] = useState<StaffMe | null>(null)
  const [error, setError] = useState('')
  const [refresh, setRefresh] = useState(0)

  useEffect(() => {
    if (!token || !user || user.role !== area.toUpperCase()) {
      clearAuth()
      navigate('/staff/login')
      return
    }
    api<StaffMe>('/staff/me', {}, true)
      .then(setMe)
      .catch((e: Error) => {
        setError(e.message)
        clearAuth()
        navigate('/staff/login')
      })
  }, [area, navigate, token, user?.role])

  const logout = () => {
    clearAuth()
    navigate('/staff/login')
  }

  if (!me) return <div className="loading-screen"><BrandMark /><span>Opening your workspace…</span></div>

  return (
    <div className="staff-app">
      <header className="staff-topbar">
        <div className="topbar-brand"><BrandMark /><div><strong>DineFlow</strong><span>TEAM WORKSPACE</span></div></div>
        <div className="staff-top-center"><span className="staff-role-pill">{me.role}</span><strong>{me.name}</strong></div>
        <button type="button" className="logout-button" onClick={logout}><LogOut size={16} /> Sign out</button>
      </header>
      {error && <div className="inline-error">{error}</div>}
      {area === 'waiter' && <WaiterDashboard me={me} refresh={refresh} onRefresh={() => setRefresh(x => x + 1)} />}
      {area === 'kitchen' && <KitchenDashboard me={me} refresh={refresh} />}
      {area === 'manager' && <ManagerDashboard me={me} refresh={refresh} onRefresh={() => setRefresh(x => x + 1)} />}
    </div>
  )
}

function WaiterDashboard({ me, refresh, onRefresh }: { me: StaffMe; refresh: number; onRefresh: () => void }) {
  const [requests, setRequests] = useState<ServiceRequest[]>([])
  const [orders, setOrders] = useState<StaffOrder[]>([])
  const [onDuty, setOnDuty] = useState(Boolean(me.is_on_duty))
  const [busyId, setBusyId] = useState<number | null>(null)
  const [message, setMessage] = useState('')

  const load = useCallback(async () => {
    try {
      const [r, o, currentMe] = await Promise.all([
        api<ServiceRequest[]>('/staff/service-requests', {}, true),
        api<StaffOrder[]>('/staff/orders', {}, true),
        api<StaffMe>('/staff/me', {}, true),
      ])
      setRequests(r)
      setOrders(o)
      setOnDuty(Boolean(currentMe.is_on_duty))
    } catch (e) {
      setMessage((e as Error).message)
    }
  }, [])

  const wsConnected = useStaffRealtime(me.restaurant_id, onDuty, load)

  useEffect(() => {
    void load()
    const timer = window.setInterval(() => void load(), 5000)
    return () => window.clearInterval(timer)
  }, [refresh, load])

  const toggleDuty = async () => {
    setMessage('')
    try {
      const result = await api<{ is_on_duty: boolean }>('/staff/duty', {
        method: 'PUT',
        body: JSON.stringify({ is_on_duty: !onDuty }),
      }, true)
      setOnDuty(result.is_on_duty)
    } catch (e) {
      setMessage((e as Error).message)
    }
  }

  const action = async (id: number, type: 'claim' | 'complete') => {
    setBusyId(id)
    setMessage('')
    try {
      await api(`/staff/service-requests/${id}/${type}`, { method: 'POST' }, true)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setBusyId(null)
    }
  }

  const markServed = async (id: number) => {
    setBusyId(id)
    setMessage('')
    try {
      await api(`/staff/orders/${id}/status`, {
        method: 'PATCH',
        body: JSON.stringify({ status: 'SERVED' }),
      }, true)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setBusyId(null)
    }
  }

  const pending = requests.filter(r => r.status === 'PENDING')
  const assigned = requests.filter(r => r.status === 'ACCEPTED')

  return (
    <main className="staff-content">
      <div className="staff-page-heading">
        <div>
          <span className="eyebrow">FRONT OF HOUSE</span>
          <h1>Your service desk.</h1>
          <p>Keep an eye on guest requests and the orders moving through the restaurant.</p>
        </div>
        <button type="button" className={`duty-toggle ${onDuty ? 'on' : ''}`} onClick={() => void toggleDuty()}>
          <i />{onDuty ? 'On duty' : 'Off duty'}
        </button>
      </div>
      {message && <div className="staff-message">{message}</div>}
      <div className="stats-row">
        <StatCard icon={<BellRing />} label="Waiting requests" value={pending.length} tone="red" />
        <StatCard icon={<Check />} label="Your active calls" value={assigned.length} tone="green" />
        <StatCard icon={<Utensils />} label="Open orders" value={orders.length} tone="blue" />
      </div>
      <div className="staff-two-col">
        <section className="staff-panel">
          <div className="panel-heading">
            <div><span className="eyebrow">LIVE GUEST SUPPORT</span><h2>Waiter calls</h2></div>
            <span className={`live-dot ${wsConnected ? '' : 'polling'}`}>{wsConnected ? 'LIVE' : 'POLLING'}</span>
          </div>
          {[...pending, ...assigned].length === 0 ? (
            <div className="staff-empty"><BellRing size={25} /><strong>All caught up</strong><span>New table requests will appear here automatically.</span></div>
          ) : (
            <div className="request-list">
              {[...pending, ...assigned].map(req => (
                <div className="request-card" key={req.id}>
                  <div className="request-icon"><BellRing size={19} /></div>
                  <div className="request-main">
                    <strong>Table {req.table_number}</strong>
                    <span>{req.request_type.replace(/_/g, ' ')} · {new Date(req.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
                    {req.note && <small>{req.note}</small>}
                    <em>{req.status === 'PENDING' ? 'Waiting for a waiter' : `Accepted${req.assigned_waiter ? ` by ${req.assigned_waiter}` : ''}`}</em>
                  </div>
                  <div className="request-actions">
                    {req.status === 'PENDING' ? (
                      <button type="button" className="accept-button" disabled={!onDuty || busyId === req.id} onClick={() => void action(req.id, 'claim')}>
                        {busyId === req.id ? '…' : 'Accept'}
                      </button>
                    ) : (
                      <button type="button" className="complete-button" disabled={busyId === req.id} onClick={() => void action(req.id, 'complete')}>
                        <Check size={14} /> Done
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="staff-panel">
          <div className="panel-heading">
            <div><span className="eyebrow">KITCHEN ACTIVITY</span><h2>Recent orders</h2></div>
            <button type="button" className="subtle-button" onClick={onRefresh}>Refresh</button>
          </div>
          {orders.length === 0 ? (
            <div className="staff-empty"><Utensils size={25} /><strong>No open orders</strong><span>New orders will appear as customers place them.</span></div>
          ) : (
            <div className="order-list">
              {orders.slice(0, 12).map(order => (
                <div className="order-row" key={order.id}>
                  <div>
                    <strong>Table {order.table_number} <small>#{order.id}</small></strong>
                    <span>{order.items.map(i => `${i.quantity}× ${i.item_name}`).join(', ')}</span>
                    {order.customer_note && <small className="order-note-inline">Note: {order.customer_note}</small>}
                  </div>
                  <div className="order-row-actions">
                    <span className={`status-pill ${order.status.toLowerCase()}`}>{order.status}</span>
                    {order.status === 'READY' && (
                      <button type="button" className="serve-button" disabled={busyId === order.id} onClick={() => void markServed(order.id)}>
                        Mark served
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </main>
  )
}

function KitchenDashboard({ me, refresh }: { me: StaffMe; refresh: number }) {
  const [section, setSection] = useState<'VEG' | 'NON_VEG'>('VEG')
  const [orders, setOrders] = useState<StaffOrder[]>([])
  const [busyItemId, setBusyItemId] = useState<number | null>(null)
  const [message, setMessage] = useState('')

  const load = useCallback(async () => {
    try {
      setOrders(await api<StaffOrder[]>(`/staff/orders?section=${section}`, {}, true))
    } catch (e) {
      setMessage((e as Error).message)
    }
  }, [section])

  const wsConnected = useStaffRealtime(me.restaurant_id, true, load)

  useEffect(() => {
    void load()
    const timer = window.setInterval(() => void load(), 4000)
    return () => window.clearInterval(timer)
  }, [section, refresh, load])

  const updateItem = async (id: number, status: string) => {
    setBusyItemId(id)
    setMessage('')
    try {
      await api(`/staff/order-items/${id}/status`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      }, true)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setBusyItemId(null)
    }
  }

  return (
    <main className="staff-content kitchen-content">
      <div className="staff-page-heading">
        <div>
          <span className="eyebrow">KITCHEN DISPLAY SYSTEM</span>
          <h1>Let's get cooking.</h1>
          <p>Incoming dishes, clearly divided by kitchen section.</p>
        </div>
        <span className={`live-dot ${wsConnected ? '' : 'polling'}`}>{wsConnected ? 'LIVE UPDATES' : 'AUTO REFRESH'}</span>
      </div>
      <div className="kitchen-tabs">
        <button type="button" className={section === 'VEG' ? 'active veg-active' : ''} onClick={() => setSection('VEG')}><Leaf size={19} /> VEG SECTION</button>
        <button type="button" className={section === 'NON_VEG' ? 'active nonveg-active' : ''} onClick={() => setSection('NON_VEG')}><Flame size={19} /> NON-VEG SECTION</button>
      </div>
      {message && <div className="staff-message">{message}</div>}
      <div className="kitchen-orders">
        {orders.map(order => (
          <article className="kitchen-order-card" key={order.id}>
            <div className="kitchen-order-head">
              <div><span className="eyebrow">ORDER #{order.id}</span><h3>Table {order.table_number}</h3></div>
              <span className={`status-pill ${order.status.toLowerCase()}`}>{order.status}</span>
            </div>
            {order.customer_note && <div className="kitchen-customer-note"><strong>Guest note:</strong> {order.customer_note}</div>}
            <div className="kitchen-order-items">
              {order.items.map(item => (
                <div className="kitchen-item" key={item.id}>
                  <div>
                    <strong>{item.quantity}× {item.item_name}</strong>
                    {item.note && <span>{item.note}</span>}
                    <small>{item.status}</small>
                  </div>
                  <div className="kitchen-item-actions">
                    {item.status === 'PLACED' && (
                      <button type="button" disabled={busyItemId === item.id} onClick={() => void updateItem(item.id, 'PREPARING')}>
                        {busyItemId === item.id ? '…' : 'Start'}
                      </button>
                    )}
                    {item.status === 'PREPARING' && (
                      <button type="button" className="ready-action" disabled={busyItemId === item.id} onClick={() => void updateItem(item.id, 'READY')}>
                        {busyItemId === item.id ? '…' : 'Mark ready'}
                      </button>
                    )}
                    {item.status === 'READY' && <span className="ready-label"><Check size={14} /> Ready</span>}
                  </div>
                </div>
              ))}
            </div>
            <div className="kitchen-order-foot"><Clock3 size={14} /> {new Date(order.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</div>
          </article>
        ))}
      </div>
      {orders.length === 0 && (
        <div className="staff-empty large">
          <ChefHat size={32} />
          <strong>No {section === 'VEG' ? 'vegetarian' : 'non-vegetarian'} orders right now</strong>
          <span>New orders will show up here automatically.</span>
        </div>
      )}
    </main>
  )
}

function ManagerDashboard({ me, refresh, onRefresh }: { me: StaffMe; refresh: number; onRefresh: () => void }) {
  const [overview, setOverview] = useState<ManagerOverview | null>(null)
  const [staff, setStaff] = useState<ManagerStaffMember[]>([])
  const [tables, setTables] = useState<ManagerTable[]>([])
  const [menu, setMenu] = useState<ManagerMenuResponse>({ categories: [], items: [] })
  const [requests, setRequests] = useState<ServiceRequest[]>([])
  const [orders, setOrders] = useState<StaffOrder[]>([])
  const [taxConfig, setTaxConfig] = useState<TaxConfig>({
    cgst_rate_bps: 250,
    sgst_rate_bps: 250,
    tax_label: 'Demo GST configuration',
    is_demo: true,
    cgst_rate_percent: '2.50',
    sgst_rate_percent: '2.50',
  })
  const [taxSaving, setTaxSaving] = useState(false)
  const [message, setMessage] = useState('')
  const [notice, setNotice] = useState('')

  // Inline forms state
  const [showAddTable, setShowAddTable] = useState(false)
  const [newTableNumber, setNewTableNumber] = useState('')
  const [newTableCapacity, setNewTableCapacity] = useState('4')

  const [showAddStaff, setShowAddStaff] = useState(false)
  const [newStaffName, setNewStaffName] = useState('')
  const [newStaffEmail, setNewStaffEmail] = useState('')
  const [newStaffPassword, setNewStaffPassword] = useState('')
  const [newStaffRole, setNewStaffRole] = useState<'WAITER' | 'KITCHEN' | 'MANAGER'>('WAITER')

  const [menuSearch, setMenuSearch] = useState('')
  const [showAddCategory, setShowAddCategory] = useState(false)
  const [newCategoryName, setNewCategoryName] = useState('')
  const [newCategoryType, setNewCategoryType] = useState<'VEG' | 'NON_VEG' | 'BOTH'>('BOTH')

  const [showAddDish, setShowAddDish] = useState(false)
  const [newDishName, setNewDishName] = useState('')
  const [newDishCategoryId, setNewDishCategoryId] = useState('')
  const [newDishFoodType, setNewDishFoodType] = useState<'VEG' | 'NON_VEG'>('VEG')
  const [newDishPriceRupees, setNewDishPriceRupees] = useState('')
  const [newDishSpice, setNewDishSpice] = useState('2')
  const [newDishDescription, setNewDishDescription] = useState('')
  const [newDishImageUrl, setNewDishImageUrl] = useState('')

  const load = useCallback(async () => {
    try {
      const [o, s, t, m, tax, reqs, ords] = await Promise.all([
        api<ManagerOverview>('/manager/overview', {}, true),
        api<ManagerStaffMember[]>('/manager/staff', {}, true),
        api<ManagerTable[]>('/manager/tables', {}, true),
        api<ManagerMenuResponse>('/manager/menu', {}, true),
        api<TaxConfig>('/manager/tax-config', {}, true),
        api<ServiceRequest[]>('/staff/service-requests', {}, true),
        api<StaffOrder[]>('/staff/orders', {}, true),
      ])
      setOverview(o)
      setStaff(s)
      setTables(t)
      setMenu(m)
      setRequests(reqs)
      setOrders(ords)
      setTaxConfig({
        ...tax,
        cgst_rate_percent: (tax.cgst_rate_bps / 100).toFixed(2),
        sgst_rate_percent: (tax.sgst_rate_bps / 100).toFixed(2),
      })
      if (!newDishCategoryId && m.categories.length > 0) {
        setNewDishCategoryId(String(m.categories[0].id))
      }
    } catch (e) {
      setMessage((e as Error).message)
    }
  }, [newDishCategoryId])

  const wsConnected = useStaffRealtime(me.restaurant_id, true, load)

  useEffect(() => {
    void load()
    const timer = window.setInterval(() => void load(), 6000)
    return () => window.clearInterval(timer)
  }, [refresh, load])

  const filteredMenuItems = useMemo(() => {
    const q = menuSearch.trim().toLowerCase()
    if (!q) return menu.items
    return menu.items.filter(item => item.name.toLowerCase().includes(q) || item.food_type.toLowerCase().includes(q))
  }, [menu.items, menuSearch])

  const setDuty = async (id: number, active: boolean) => {
    setMessage('')
    try {
      await api(`/manager/staff/${id}/duty`, { method: 'PATCH', body: JSON.stringify({ is_on_duty: active }) }, true)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    }
  }

  const toggleStaffActive = async (id: number, isActive: boolean) => {
    setMessage('')
    try {
      await api(`/manager/staff/${id}/active`, { method: 'PATCH', body: JSON.stringify({ is_active: isActive }) }, true)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    }
  }

  const createStaff = async () => {
    setMessage('')
    setNotice('')
    try {
      await api('/manager/staff', {
        method: 'POST',
        body: JSON.stringify({
          name: newStaffName.trim(),
          email: newStaffEmail.trim(),
          password: newStaffPassword,
          role: newStaffRole,
          is_on_duty: newStaffRole === 'WAITER',
        }),
      }, true)
      setNewStaffName('')
      setNewStaffEmail('')
      setNewStaffPassword('')
      setShowAddStaff(false)
      setNotice('Staff account added.')
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    }
  }

  const createTable = async () => {
    setMessage('')
    setNotice('')
    const cap = Number(newTableCapacity)
    try {
      await api('/manager/tables', {
        method: 'POST',
        body: JSON.stringify({ table_number: newTableNumber.trim(), capacity: Number.isFinite(cap) ? cap : 4 }),
      }, true)
      setNewTableNumber('')
      setNewTableCapacity('4')
      setShowAddTable(false)
      setNotice('Table added.')
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    }
  }

  const closeTableSession = async (tableId: number) => {
    setMessage('')
    setNotice('')
    try {
      const res = await api<{ message: string }>(`/manager/tables/${tableId}/close-session`, { method: 'POST' }, true)
      setNotice(res.message)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    }
  }

  const resolveServiceRequest = async (requestId: number) => {
    setMessage('')
    try {
      await api(`/staff/service-requests/${requestId}/complete`, { method: 'POST' }, true)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    }
  }

  const markOrderServed = async (orderId: number) => {
    setMessage('')
    try {
      await api(`/staff/orders/${orderId}/status`, { method: 'PATCH', body: JSON.stringify({ status: 'SERVED' }) }, true)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    }
  }

  const cancelOrderItem = async (itemId: number) => {
    setMessage('')
    try {
      await api(`/staff/order-items/${itemId}/status`, { method: 'PATCH', body: JSON.stringify({ status: 'CANCELLED' }) }, true)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    }
  }

  const toggleMenuAvailability = async (itemId: number, nextAvailable: boolean) => {
    setMessage('')
    try {
      await api(`/manager/menu/items/${itemId}/availability`, {
        method: 'PATCH',
        body: JSON.stringify({ is_available: nextAvailable }),
      }, true)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    }
  }

  const createCategory = async () => {
    setMessage('')
    setNotice('')
    try {
      const created = await api<{ id: number }>('/manager/menu/categories', {
        method: 'POST',
        body: JSON.stringify({ name: newCategoryName.trim(), food_type: newCategoryType, display_order: menu.categories.length + 1 }),
      }, true)
      setNewCategoryName('')
      setShowAddCategory(false)
      setNewDishCategoryId(String(created.id))
      setNotice('Category added.')
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    }
  }

  const createDish = async () => {
    setMessage('')
    setNotice('')
    const priceRupees = Number(newDishPriceRupees)
    if (!Number.isFinite(priceRupees) || priceRupees < 0) {
      setMessage('Enter a valid non-negative price in rupees.')
      return
    }
    try {
      await api('/manager/menu/items', {
        method: 'POST',
        body: JSON.stringify({
          category_id: Number(newDishCategoryId),
          name: newDishName.trim(),
          description: newDishDescription.trim(),
          food_type: newDishFoodType,
          price_paise: Math.round(priceRupees * 100),
          spice_level: Number(newDishSpice) || 1,
          image_url: newDishImageUrl.trim() || null,
          is_available: true,
        }),
      }, true)
      setNewDishName('')
      setNewDishPriceRupees('')
      setNewDishDescription('')
      setNewDishImageUrl('')
      setShowAddDish(false)
      setNotice('Dish added to menu.')
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    }
  }

  const saveTaxConfig = async () => {
    const cgst = Number(taxConfig.cgst_rate_percent)
    const sgst = Number(taxConfig.sgst_rate_percent)
    if (!Number.isFinite(cgst) || !Number.isFinite(sgst) || cgst < 0 || sgst < 0 || cgst > 28 || sgst > 28) {
      setMessage('Enter valid tax rates between 0% and 28%.')
      return
    }
    setTaxSaving(true)
    setMessage('')
    setNotice('')
    try {
      const saved = await api<TaxConfig>('/manager/tax-config', {
        method: 'PUT',
        body: JSON.stringify({
          cgst_rate_bps: Math.round(cgst * 100),
          sgst_rate_bps: Math.round(sgst * 100),
          tax_label: 'Restaurant-configured GST rates',
        }),
      }, true)
      setTaxConfig({
        ...saved,
        cgst_rate_percent: (saved.cgst_rate_bps / 100).toFixed(2),
        sgst_rate_percent: (saved.sgst_rate_bps / 100).toFixed(2),
      })
      setNotice('Tax configuration saved. Verify the applicable rates with your accountant before live billing.')
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setTaxSaving(false)
    }
  }

  return (
    <main className="staff-content">
      <div className="staff-page-heading">
        <div>
          <span className="eyebrow">RESTAURANT CONTROL CENTRE</span>
          <h1>Control centre.</h1>
          <p>Your restaurant at a glance. Keep the team, floor, orders and menu flowing.</p>
        </div>
        <div className="manager-head-actions">
          <span className={`live-dot ${wsConnected ? '' : 'polling'}`}>{wsConnected ? 'LIVE' : 'POLLING'}</span>
          <button type="button" className="subtle-button" onClick={onRefresh}>Refresh overview</button>
        </div>
      </div>

      {message && <div className="staff-message">{message}</div>}
      {notice && <div className="order-confirmation"><Check size={16} />{notice}<button type="button" aria-label="Dismiss notice" onClick={() => setNotice('')}><X size={14} /></button></div>}

      <div className="stats-row">
        {overview && (
          <>
            <StatCard icon={<QrCode />} label="Active tables" value={overview.active_tables} tone="blue" />
            <StatCard icon={<Utensils />} label="Open orders" value={overview.open_orders} tone="green" />
            <StatCard icon={<BellRing />} label="Service requests" value={overview.pending_service_requests} tone="red" />
            <StatCard icon={<Users />} label="Waiters on duty" value={overview.on_duty_waiters} tone="gold" />
          </>
        )}
      </div>

      <div className="staff-two-col">
        <section className="staff-panel">
          <div className="panel-heading">
            <div><span className="eyebrow">GUEST ALERTS & FALLBACK</span><h2>Active service calls</h2></div>
            <span className="muted-label">{requests.length} open</span>
          </div>
          {requests.length === 0 ? (
            <div className="staff-empty"><BellRing size={25} /><strong>No active guest calls</strong><span>Waiter and fallback manager alerts appear here in real time.</span></div>
          ) : (
            <div className="request-list">
              {requests.map(req => (
                <div className="request-card" key={req.id}>
                  <div className="request-icon"><BellRing size={19} /></div>
                  <div className="request-main">
                    <strong>Table {req.table_number}</strong>
                    <span>{req.request_type.replace(/_/g, ' ')} · {new Date(req.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
                    {req.note && <small>{req.note}</small>}
                    <em>{req.status === 'PENDING' ? 'Pending response' : `Accepted${req.assigned_waiter ? ` by ${req.assigned_waiter}` : ''}`}</em>
                  </div>
                  <div className="request-actions">
                    <button type="button" className="complete-button" onClick={() => void resolveServiceRequest(req.id)}>
                      <Check size={14} /> Resolve
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="staff-panel">
          <div className="panel-heading">
            <div><span className="eyebrow">FLOOR ORDERS</span><h2>Open orders</h2></div>
            <span className="muted-label">{orders.length} active</span>
          </div>
          {orders.length === 0 ? (
            <div className="staff-empty"><Utensils size={25} /><strong>No open orders</strong><span>Active table orders appear here.</span></div>
          ) : (
            <div className="order-list">
              {orders.slice(0, 10).map(order => (
                <div className="order-row manager-order-row" key={order.id}>
                  <div className="manager-order-info">
                    <strong>Table {order.table_number} <small>#{order.id} · {money(order.total_paise)}</small></strong>
                    {order.customer_note && <small className="order-note-inline">Note: {order.customer_note}</small>}
                    <div className="manager-order-items">
                      {order.items.map(line => (
                        <span key={line.id} className="manager-order-line">
                          {line.quantity}× {line.item_name} ({line.status})
                          {line.status !== 'READY' && line.status !== 'CANCELLED' && (
                            <button type="button" className="inline-cancel-btn" onClick={() => void cancelOrderItem(line.id)}>Cancel</button>
                          )}
                        </span>
                      ))}
                    </div>
                  </div>
                  <div className="order-row-actions">
                    <span className={`status-pill ${order.status.toLowerCase()}`}>{order.status}</span>
                    {order.status === 'READY' && (
                      <button type="button" className="serve-button" onClick={() => void markOrderServed(order.id)}>Mark served</button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <div className="staff-two-col">
        <section className="staff-panel">
          <div className="panel-heading">
            <div><span className="eyebrow">YOUR TEAM</span><h2>Staff & waiter shifts</h2></div>
            <button type="button" className="subtle-button" onClick={() => setShowAddStaff(prev => !prev)}>
              <Plus size={14} /> {showAddStaff ? 'Cancel' : 'Add staff'}
            </button>
          </div>
          {showAddStaff && (
            <form className="manager-inline-form" onSubmit={e => { e.preventDefault(); void createStaff() }}>
              <input value={newStaffName} onChange={e => setNewStaffName(e.target.value)} placeholder="Full name" required />
              <input type="email" value={newStaffEmail} onChange={e => setNewStaffEmail(e.target.value)} placeholder="Work email" required />
              <input type="password" value={newStaffPassword} onChange={e => setNewStaffPassword(e.target.value)} placeholder="Password (12+ chars)" minLength={12} required />
              <select value={newStaffRole} onChange={e => setNewStaffRole(e.target.value as 'WAITER' | 'KITCHEN' | 'MANAGER')}>
                <option value="WAITER">Waiter</option>
                <option value="KITCHEN">Kitchen</option>
                <option value="MANAGER">Manager</option>
              </select>
              <button type="submit" className="primary-button">Create account</button>
            </form>
          )}
          {staff.map(person => (
            <div className="manager-staff-row" key={person.id}>
              <div className="user-avatar">{person.name.slice(0, 1)}</div>
              <div className="manager-staff-name">
                <strong>{person.name} <small className="staff-role-tag">{person.role}</small></strong>
                <span>{person.email}</span>
              </div>
              {person.role === 'WAITER' && (
                <button
                  type="button"
                  disabled={!person.is_active}
                  className={`mini-duty ${person.is_on_duty ? 'active' : ''}`}
                  onClick={() => void setDuty(person.id, !person.is_on_duty)}
                >
                  {person.is_on_duty ? 'On duty' : 'Off duty'}
                </button>
              )}
              {person.id !== me.id && (
                <button
                  type="button"
                  className={`mini-duty ${person.is_active ? 'active' : 'inactive-btn'}`}
                  onClick={() => void toggleStaffActive(person.id, !person.is_active)}
                >
                  {person.is_active ? 'Active' : 'Disabled'}
                </button>
              )}
            </div>
          ))}
        </section>

        <section className="staff-panel">
          <div className="panel-heading">
            <div><span className="eyebrow">DINING FLOOR</span><h2>Tables</h2></div>
            <button type="button" className="subtle-button" onClick={() => setShowAddTable(prev => !prev)}>
              <Plus size={14} /> {showAddTable ? 'Cancel' : 'Add table'}
            </button>
          </div>
          {showAddTable && (
            <form className="manager-inline-form" onSubmit={e => { e.preventDefault(); void createTable() }}>
              <input value={newTableNumber} onChange={e => setNewTableNumber(e.target.value)} placeholder="Table # (e.g. 09)" required />
              <input type="number" min={1} max={30} value={newTableCapacity} onChange={e => setNewTableCapacity(e.target.value)} placeholder="Seats" required />
              <button type="submit" className="primary-button">Save table</button>
            </form>
          )}
          <div className="table-grid">
            {tables.map(t => (
              <div className={`table-tile ${t.is_active ? '' : 'table-inactive'}`} key={t.id}>
                <span>TABLE</span>
                <strong>{t.table_number}</strong>
                <small>{t.capacity} seats</small>
                <em>{t.has_open_session ? 'In use' : t.is_active ? 'Available' : 'Inactive'}</em>
                {t.has_open_session && (
                  <button type="button" className="table-close-btn" onClick={() => void closeTableSession(t.id)}>
                    Close session
                  </button>
                )}
              </div>
            ))}
          </div>
        </section>
      </div>

      <section className="staff-panel manager-menu-panel">
        <div className="panel-heading manager-menu-header">
          <div><span className="eyebrow">MENU OVERVIEW</span><h2>Your dishes</h2></div>
          <div className="manager-menu-actions">
            <div className="menu-search manager-menu-search">
              <Search size={15} />
              <input value={menuSearch} onChange={e => setMenuSearch(e.target.value)} placeholder="Filter dishes…" />
            </div>
            <button type="button" className="subtle-button" onClick={() => setShowAddCategory(prev => !prev)}>
              <Plus size={14} /> Category
            </button>
            <button type="button" className="subtle-button" onClick={() => setShowAddDish(prev => !prev)}>
              <Plus size={14} /> Add dish
            </button>
          </div>
        </div>

        {showAddCategory && (
          <form className="manager-inline-form" onSubmit={e => { e.preventDefault(); void createCategory() }}>
            <input value={newCategoryName} onChange={e => setNewCategoryName(e.target.value)} placeholder="Category name (e.g. Beverages)" required />
            <select value={newCategoryType} onChange={e => setNewCategoryType(e.target.value as 'VEG' | 'NON_VEG' | 'BOTH')}>
              <option value="BOTH">Both VEG & NON-VEG</option>
              <option value="VEG">VEG only</option>
              <option value="NON_VEG">NON-VEG only</option>
            </select>
            <button type="submit" className="primary-button">Add category</button>
          </form>
        )}

        {showAddDish && (
          <form className="manager-inline-form manager-dish-form" onSubmit={e => { e.preventDefault(); void createDish() }}>
            <input value={newDishName} onChange={e => setNewDishName(e.target.value)} placeholder="Dish name" required />
            <select value={newDishCategoryId} onChange={e => setNewDishCategoryId(e.target.value)} required>
              {menu.categories.map(cat => <option key={cat.id} value={cat.id}>{cat.name} ({cat.food_type})</option>)}
            </select>
            <select value={newDishFoodType} onChange={e => setNewDishFoodType(e.target.value as 'VEG' | 'NON_VEG')}>
              <option value="VEG">VEG</option>
              <option value="NON_VEG">NON_VEG</option>
            </select>
            <input type="number" min="0" step="0.01" value={newDishPriceRupees} onChange={e => setNewDishPriceRupees(e.target.value)} placeholder="Price (₹)" required />
            <input type="number" min="0" max="5" value={newDishSpice} onChange={e => setNewDishSpice(e.target.value)} placeholder="Spice (0-5)" required />
            <input value={newDishImageUrl} onChange={e => setNewDishImageUrl(e.target.value)} placeholder="Image URL or /food/..." />
            <input className="full-span" value={newDishDescription} onChange={e => setNewDishDescription(e.target.value)} placeholder="Short dish description" />
            <button type="submit" className="primary-button">Save dish</button>
          </form>
        )}

        <div className="manager-menu-list">
          {filteredMenuItems.map(item => (
            <div className="manager-menu-row" key={item.id}>
              <span className={`food-dot ${item.food_type.toLowerCase()}`} />
              <strong>{item.name}</strong>
              <span>{item.food_type === 'VEG' ? 'Vegetarian' : 'Non-veg'}</span>
              <b>{money(item.price_paise)}</b>
              <button
                type="button"
                className={`mini-duty ${item.is_available ? 'active' : 'inactive-btn'}`}
                onClick={() => void toggleMenuAvailability(item.id, !item.is_available)}
              >
                {item.is_available ? 'Available' : 'Unavailable'}
              </button>
            </div>
          ))}
        </div>
      </section>

      <section className="staff-panel manager-tax-panel">
        <div className="panel-heading">
          <div><span className="eyebrow">BILLING CONFIGURATION</span><h2>Restaurant tax rates</h2></div>
          <span className={`tax-config-pill ${taxConfig.is_demo ? 'demo' : 'configured'}`}>{taxConfig.is_demo ? 'DEMO RATES' : 'CONFIGURED'}</span>
        </div>
        <p>Set the CGST and SGST percentages used in customer bill previews. Confirm the correct tax treatment for your restaurant before issuing live invoices.</p>
        <div className="tax-config-fields">
          <label>CGST (%)<input type="number" min="0" max="28" step="0.01" value={taxConfig.cgst_rate_percent ?? '0.00'} onChange={e => setTaxConfig(current => ({ ...current, cgst_rate_percent: e.target.value }))} /></label>
          <label>SGST (%)<input type="number" min="0" max="28" step="0.01" value={taxConfig.sgst_rate_percent ?? '0.00'} onChange={e => setTaxConfig(current => ({ ...current, sgst_rate_percent: e.target.value }))} /></label>
          <button type="button" className="primary-button" onClick={() => void saveTaxConfig()} disabled={taxSaving}>
            {taxSaving ? 'Saving…' : 'Save tax rates'} <Check size={15} />
          </button>
        </div>
        {taxConfig.is_demo && <small className="tax-warning">The seeded rates are illustrative demo values, not legal tax advice.</small>}
      </section>
    </main>
  )
}

function StatCard({ icon, label, value, tone }: { icon: ReactNode; label: string; value: number; tone: string }) {
  return <div className="stat-card"><div className={`stat-icon ${tone}`}>{icon}</div><span>{label}</span><strong>{value}</strong></div>
}
