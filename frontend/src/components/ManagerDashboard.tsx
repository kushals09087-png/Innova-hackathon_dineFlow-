import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Activity, AlertTriangle, BarChart3, BellRing, Building2, Check, Clock3, Edit3,
  MessageSquareText, Plus, QrCode, ShieldCheck, Star, Users, Utensils, X,
} from 'lucide-react'
import { api, money } from '../api'
import type {
  CustomerReviewFeedItem, ManagerMenuResponse, ManagerOverview,
  ManagerReport, ManagerStaffMember, ManagerTable, MealPeriodConfig,
  MealPeriodKey, MenuAuditLogEntry, MenuAvailabilityAlert,
  RestaurantProfile, ServiceRequest, StaffMe, StaffOrder, TaxConfig,
} from '../types'
import { DineFlowPulsePanel } from './DineFlowPulsePanel'
import { FoodManagementStudio, MenuAlertsAndAuditPanel, StatCard } from './FoodManagementStudio'
import { useStaffRealtime } from './staffRealtime'

type ManagerSection = 'overview' | 'pulse' | 'profile' | 'food' | 'schedules' | 'team' | 'reports'

export function ManagerDashboard({
  me,
  refresh,
  onRefresh,
  onSyncIdentity,
}: {
  me: StaffMe
  refresh: number
  onRefresh: () => void
  onSyncIdentity?: (nextMe: StaffMe) => void
}) {
  const [activeSection, setActiveSection] = useState<ManagerSection>('overview')
  const [overview, setOverview] = useState<ManagerOverview | null>(null)
  const [profile, setProfile] = useState<RestaurantProfile | null>(null)
  const [editingProfile, setEditingProfile] = useState(false)
  const [profileName, setProfileName] = useState('')
  const [profileDisplayName, setProfileDisplayName] = useState('')
  const [profileTagline, setProfileTagline] = useState('')
  const [hideUnavailableItems, setHideUnavailableItems] = useState(false)
  const [profileSaving, setProfileSaving] = useState(false)

  const [staff, setStaff] = useState<ManagerStaffMember[]>([])
  const [tables, setTables] = useState<ManagerTable[]>([])
  const [includeArchived, setIncludeArchived] = useState(false)
  const [menu, setMenu] = useState<ManagerMenuResponse>({
    timezone: 'Asia/Kolkata',
    current_time_iso: '',
    active_period: null,
    periods: [],
    categories: [],
    items: [],
  })
  const [alerts, setAlerts] = useState<MenuAvailabilityAlert[]>([])
  const [auditLogs, setAuditLogs] = useState<MenuAuditLogEntry[]>([])
  const [reports, setReports] = useState<ManagerReport | null>(null)
  const [reviews, setReviews] = useState<CustomerReviewFeedItem[]>([])
  const [scheduleTz, setScheduleTz] = useState('Asia/Kolkata')
  const [schedulePeriods, setSchedulePeriods] = useState<MealPeriodConfig[]>([])
  const [editingSchedule, setEditingSchedule] = useState(false)
  const [scheduleSaving, setScheduleSaving] = useState(false)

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
  const [editingTax, setEditingTax] = useState(false)
  const [taxSaving, setTaxSaving] = useState(false)
  const [message, setMessage] = useState('')
  const [notice, setNotice] = useState('')

  // Inline table/staff controls
  const [showAddTable, setShowAddTable] = useState(false)
  const [newTableNumber, setNewTableNumber] = useState('')
  const [newTableCapacity, setNewTableCapacity] = useState('4')

  const [showAddStaff, setShowAddStaff] = useState(false)
  const [newStaffName, setNewStaffName] = useState('')
  const [newStaffEmail, setNewStaffEmail] = useState('')
  const [newStaffPassword, setNewStaffPassword] = useState('')
  const [newStaffRole, setNewStaffRole] = useState<'WAITER' | 'CASHIER' | 'KITCHEN' | 'MANAGER'>('WAITER')

  const activeSectionRef = useRef<ManagerSection>(activeSection)
  activeSectionRef.current = activeSection
  const hasHydratedRef = useRef(false)

  const load = useCallback(async (background = false) => {
    const fullSync = !background || !hasHydratedRef.current
    const sec = activeSectionRef.current
    try {
      const [o, prof, s, t, m, al, logs, tax, reqs, ords, rep, revs, currentMe] = await Promise.all([
        api<ManagerOverview>('/manager/overview', {}, true),
        fullSync || sec === 'profile' ? api<RestaurantProfile>('/manager/restaurant-profile', {}, true) : Promise.resolve(null),
        fullSync || sec === 'team' ? api<ManagerStaffMember[]>('/manager/staff', {}, true) : Promise.resolve(null),
        fullSync || sec === 'team' ? api<ManagerTable[]>('/manager/tables', {}, true) : Promise.resolve(null),
        fullSync || sec === 'food' || sec === 'schedules'
          ? api<ManagerMenuResponse>(`/manager/menu?include_archived=${includeArchived}`, {}, true)
          : Promise.resolve(null),
        api<MenuAvailabilityAlert[]>('/staff/menu-requests', {}, true),
        fullSync || sec === 'food' ? api<MenuAuditLogEntry[]>('/manager/menu/audit-logs', {}, true) : Promise.resolve(null),
        fullSync || sec === 'profile' ? api<TaxConfig>('/manager/tax-config', {}, true) : Promise.resolve(null),
        api<ServiceRequest[]>('/staff/service-requests', {}, true),
        api<StaffOrder[]>('/staff/orders', {}, true),
        fullSync || sec === 'reports' || sec === 'overview' ? api<ManagerReport>('/manager/reports', {}, true) : Promise.resolve(null),
        fullSync || sec === 'reports' ? api<CustomerReviewFeedItem[]>('/manager/reviews', {}, true) : Promise.resolve(null),
        fullSync ? api<StaffMe>('/staff/me', {}, true) : Promise.resolve(null),
      ])
      hasHydratedRef.current = true
      setOverview(o)
      if (prof) {
        setProfile(prof)
        if (!editingProfile) {
          setProfileName(prof.name)
          setProfileDisplayName(prof.display_name)
          setProfileTagline(prof.tagline || '')
          setHideUnavailableItems(Boolean(prof.hide_unavailable_items))
        }
      }
      if (s) setStaff(s)
      if (t) setTables(t)
      if (m) {
        setMenu(m)
        if (!editingSchedule) {
          setScheduleTz(m.timezone || 'Asia/Kolkata')
          setSchedulePeriods(m.periods || [])
        }
      }
      setAlerts(al)
      if (logs) setAuditLogs(logs)
      if (rep) setReports(rep)
      if (revs) setReviews(revs)
      setRequests(reqs)
      setOrders(ords)
      if (tax && !editingTax) {
        setTaxConfig({
          ...tax,
          cgst_rate_percent: (tax.cgst_rate_bps / 100).toFixed(2),
          sgst_rate_percent: (tax.sgst_rate_bps / 100).toFixed(2),
        })
      }
      if (currentMe) onSyncIdentity?.(currentMe)
    } catch (e) {
      setMessage((e as Error).message)
    }
  }, [includeArchived, editingProfile, editingSchedule, editingTax, onSyncIdentity])

  const loadBackground = useCallback(() => {
    void load(true)
  }, [load])

  const wsConnected = useStaffRealtime(me.restaurant_id, true, loadBackground)

  useEffect(() => {
    void load(false)
  }, [refresh, includeArchived, load])

  useEffect(() => {
    if (hasHydratedRef.current && activeSection !== 'overview') {
      void load(true)
    }
  }, [activeSection, load])

  useEffect(() => {
    const pollMs = wsConnected ? 30_000 : 7_000
    const timer = window.setInterval(() => {
      if (typeof document === 'undefined' || document.visibilityState === 'visible') {
        void load(true)
      }
    }, pollMs)
    return () => window.clearInterval(timer)
  }, [load, wsConnected])

  const saveProfile = async () => {
    setProfileSaving(true)
    setMessage('')
    setNotice('')
    try {
      const updated = await api<RestaurantProfile>('/manager/restaurant-profile', {
        method: 'PATCH',
        body: JSON.stringify({
          name: profileName.trim(),
          display_name: profileDisplayName.trim(),
          tagline: profileTagline.trim(),
          hide_unavailable_items: hideUnavailableItems,
        }),
      }, true)
      setProfile(updated)
      setProfileName(updated.name)
      setProfileDisplayName(updated.display_name)
      setProfileTagline(updated.tagline || '')
      setHideUnavailableItems(Boolean(updated.hide_unavailable_items))
      setEditingProfile(false)
      setNotice('Restaurant name & display branding updated across customer and staff interfaces.')
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setProfileSaving(false)
    }
  }

  const cancelProfileEdit = () => {
    setEditingProfile(false)
    if (profile) {
      setProfileName(profile.name)
      setProfileDisplayName(profile.display_name)
      setProfileTagline(profile.tagline || '')
      setHideUnavailableItems(Boolean(profile.hide_unavailable_items))
    }
  }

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

  const updateScheduleField = (
    key: MealPeriodKey,
    patch: Partial<Pick<MealPeriodConfig, 'start_time' | 'end_time' | 'heading' | 'tagline' | 'is_active'>>,
  ) => {
    setEditingSchedule(true)
    setSchedulePeriods(prev => prev.map(p => (p.period_key === key ? { ...p, ...patch } : p)))
  }

  const saveMealSchedule = async () => {
    const parseMinutes = (hhmm: string) => {
      if (hhmm === '24:00') return 1440
      const [h, m] = hhmm.split(':').map(Number)
      return Number.isFinite(h) && Number.isFinite(m) ? h * 60 + m : -1
    }
    for (const p of schedulePeriods) {
      if (!p.is_active) continue
      const sMin = parseMinutes(p.start_time)
      const eMin = parseMinutes(p.end_time)
      if (sMin < 0 || eMin <= 0 || sMin >= eMin) {
        setMessage(`${p.label}: Start time must be strictly before end time.`)
        return
      }
    }
    setScheduleSaving(true)
    setMessage('')
    setNotice('')
    try {
      const saved = await api<{ timezone: string; periods: MealPeriodConfig[] }>('/manager/meal-schedule', {
        method: 'PUT',
        body: JSON.stringify({
          timezone: scheduleTz.trim(),
          periods: schedulePeriods.map(p => ({
            period_key: p.period_key,
            start_time: p.start_time,
            end_time: p.end_time,
            heading: p.heading,
            tagline: p.tagline,
            is_active: p.is_active,
          })),
        }),
      }, true)
      setScheduleTz(saved.timezone)
      setSchedulePeriods(saved.periods)
      setEditingSchedule(false)
      setNotice('Dining period schedule and timezone saved.')
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setScheduleSaving(false)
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
          tax_inclusive: Boolean(taxConfig.tax_inclusive),
          tax_label: 'Restaurant-configured GST rates',
        }),
      }, true)
      setTaxConfig({
        ...saved,
        cgst_rate_percent: (saved.cgst_rate_bps / 100).toFixed(2),
        sgst_rate_percent: (saved.sgst_rate_bps / 100).toFixed(2),
      })
      setEditingTax(false)
      setNotice('Tax configuration saved. Verify applicable rates with your accountant before live billing.')
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setTaxSaving(false)
    }
  }

  const pendingAlertsCount = alerts.filter(a => a.status === 'PENDING').length

  return (
    <main className="staff-content">
      <div className="staff-page-heading">
        <div>
          <span className="eyebrow">MANAGER ADMINISTRATION · {(profile?.display_name || me.restaurant_display_name || 'DINEFLOW').toUpperCase()}</span>
          <h1>Control centre.</h1>
          <p>
            Active window: <strong>{menu.active_period ? `${menu.active_period.label} (${menu.active_period.start_time}–${menu.active_period.end_time})` : 'Outside dining hours'}</strong> · {menu.timezone}
          </p>
        </div>
        <div className="manager-head-actions">
          <span className={`live-dot ${wsConnected ? '' : 'polling'}`}>{wsConnected ? 'LIVE' : 'POLLING'}</span>
          <button type="button" className="subtle-button" onClick={onRefresh}>Refresh</button>
        </div>
      </div>

      <div className="manager-nav-tabs">
        {([
          ['overview', 'Live Operations', <Utensils key="o" size={14} />],
          ['pulse', 'DineFlow Pulse', <Activity key="pulse" size={14} />],
          ['profile', 'Restaurant Profile', <Building2 key="p" size={14} />],
          ['food', `Food & Alerts${pendingAlertsCount ? ` (${pendingAlertsCount})` : ''}`, <AlertTriangle key="f" size={14} />],
          ['schedules', 'Schedules & GST', <Clock3 key="s" size={14} />],
          ['team', 'Team & Tables', <Users key="t" size={14} />],
          ['reports', 'Reports & Reviews', <BarChart3 key="r" size={14} />],
        ] as const).map(([key, label, icon]) => (
          <button
            type="button"
            key={key}
            className={activeSection === key ? 'active' : ''}
            onClick={() => setActiveSection(key)}
          >
            {icon} {label}
          </button>
        ))}
      </div>

      {message && <div className="staff-message">{message}</div>}
      {notice && <div className="order-confirmation"><Check size={16} />{notice}<button type="button" aria-label="Dismiss notice" onClick={() => setNotice('')}><X size={14} /></button></div>}
      {pendingAlertsCount > 0 && activeSection !== 'food' && (
        <div className="kitchen-alert-persistent-banner" role="alert">
          <div>
            <AlertTriangle size={18} />
            <div>
              <strong>{pendingAlertsCount} Pending Kitchen Stock Notification{pendingAlertsCount > 1 ? 's' : ''}</strong>
              <span>
                {alerts.filter(a => a.status === 'PENDING').slice(0, 2).map(a =>
                  `${a.item_name} (${a.kitchen_section} · ${a.requested_by_name}: ${a.reason})`
                ).join(' | ')}
              </span>
            </div>
          </div>
          <button type="button" className="approve-alert-btn" onClick={() => setActiveSection('food')}>
            Review in Food Alerts
          </button>
        </div>
      )}

      <div className="stats-row">
        {overview && (
          <>
            <StatCard icon={<QrCode />} label="Active tables" value={overview.active_tables} tone="blue" />
            <StatCard icon={<Utensils />} label="Open orders" value={overview.open_orders} tone="green" />
            <StatCard icon={<AlertTriangle />} label="Kitchen stock alerts" value={overview.pending_menu_requests || 0} tone="red" />
            <StatCard icon={<Users />} label="Waiters on duty" value={overview.on_duty_waiters} tone="gold" />
          </>
        )}
      </div>

      {activeSection === 'overview' && (
        <div className="staff-two-col">
          <section className="staff-panel">
            <div className="panel-heading">
              <div><span className="eyebrow">GUEST ALERTS & FALLBACK</span><h2>Active service calls</h2></div>
              <span className="muted-label">{requests.length} open</span>
            </div>
            {requests.length === 0 ? (
              <div className="staff-empty"><BellRing size={25} /><strong>No active guest calls</strong><span>Waiter and fallback alerts appear here in real time.</span></div>
            ) : (
              <div className="request-list">
                {requests.map(req => (
                  <div className="request-card" key={req.id}>
                    <div className="request-icon"><BellRing size={19} /></div>
                    <div className="request-main">
                      <strong>Table {req.table_number}</strong>
                      <span>{req.request_type.replace(/_/g, ' ')} · {new Date(req.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
                      {req.note && <small>{req.note}</small>}
                      <em>
                        {req.status === 'PENDING'
                          ? 'Pending response'
                          : req.status === 'IN_PROGRESS'
                            ? `In progress${req.assigned_waiter ? ` · ${req.assigned_waiter}` : ''}`
                            : `Accepted${req.assigned_waiter ? ` by ${req.assigned_waiter}` : ''}`}
                      </em>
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
                            {line.quantity}× {line.item_name}{line.variant_label ? ` (${line.variant_label})` : ''} ({line.status})
                            {line.status !== 'READY' && line.status !== 'COMPLETED' && line.status !== 'CANCELLED' && (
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
      )}

      {activeSection === 'profile' && (
        <section className="staff-panel">
          <div className="panel-heading manager-menu-header">
            <div>
              <span className="eyebrow">RESTAURANT PROFILE & BRANDING</span>
              <h2>Hotel / Restaurant Identity</h2>
            </div>
            {!editingProfile && (
              <button type="button" className="primary-button" onClick={() => setEditingProfile(true)}>
                <Edit3 size={14} /> Edit Profile
              </button>
            )}
          </div>
          <p className="muted-label" style={{ marginBottom: 14 }}>
            Editing your hotel/restaurant name updates all customer screens, staff headers, and future digital invoices while keeping the global <strong>DineFlow</strong> application logo unchanged.
          </p>

          {!editingProfile ? (
            <div className="restaurant-profile-summary">
              <div><span>Current Hotel / Restaurant Name</span><strong>{profile?.name || me.restaurant_name}</strong></div>
              <div><span>Current Display Name</span><strong>{profile?.display_name || me.restaurant_display_name}</strong></div>
              <div><span>QR URL Identifier</span><code>/r/{profile?.slug || 'demo-cafe'}</code></div>
              <div><span>Restaurant Tagline</span><strong>{profile?.tagline || 'Scan • Explore • Order'}</strong></div>
              <div><span>Unavailable Dish Display</span><strong>{profile?.hide_unavailable_items ? 'Hidden from customer menu' : 'Shown as Currently Unavailable'}</strong></div>
            </div>
          ) : (
            <form className="editor-form" onSubmit={e => { e.preventDefault(); void saveProfile() }}>
              <div className="editor-grid">
                <label className="editor-field">Hotel / Restaurant Name
                  <input value={profileName} onChange={e => setProfileName(e.target.value)} required minLength={2} maxLength={160} />
                </label>
                <label className="editor-field">Restaurant Display Name
                  <input value={profileDisplayName} onChange={e => setProfileDisplayName(e.target.value)} required minLength={2} maxLength={160} />
                </label>
              </div>
              <label className="editor-field">Welcome Tagline (optional)
                <input value={profileTagline} onChange={e => setProfileTagline(e.target.value)} maxLength={240} />
              </label>
              <div className="editor-checks">
                <label>
                  <input type="checkbox" checked={hideUnavailableItems} onChange={e => setHideUnavailableItems(e.target.checked)} />
                  Hide temporarily unavailable dishes from customer view (instead of showing "Currently Unavailable")
                </label>
              </div>
              <div className="editor-actions">
                <button type="button" className="subtle-button" onClick={cancelProfileEdit}>Cancel</button>
                <button type="submit" className="primary-button" disabled={profileSaving}>
                  {profileSaving ? 'Saving…' : 'Save Changes'} <Check size={15} />
                </button>
              </div>
            </form>
          )}
        </section>
      )}

      {activeSection === 'food' && (
        <>
          <MenuAlertsAndAuditPanel
            alerts={alerts}
            auditLogs={auditLogs}
            onReviewed={async (msg) => { setNotice(msg); await load() }}
            onError={setMessage}
          />
          <FoodManagementStudio
            menu={menu}
            includeArchived={includeArchived}
            onToggleArchived={setIncludeArchived}
            onReload={load}
            onNotice={setNotice}
            onError={setMessage}
          />
        </>
      )}

      {activeSection === 'schedules' && (
        <>
          <section className="staff-panel manager-schedule-panel">
            <div className="panel-heading manager-menu-header">
              <div>
                <span className="eyebrow">SMART MENU AUTOMATION</span>
                <h2>Dining periods & timezone schedule</h2>
              </div>
              <div className="manager-menu-actions">
                <label className="tz-inline-label">
                  Timezone
                  <input
                    value={scheduleTz}
                    onChange={e => {
                      setEditingSchedule(true)
                      setScheduleTz(e.target.value)
                    }}
                    list="dineflow-timezones"
                    placeholder="Asia/Kolkata"
                  />
                  <datalist id="dineflow-timezones">
                    <option value="Asia/Kolkata" />
                    <option value="Asia/Dubai" />
                    <option value="Asia/Singapore" />
                    <option value="Europe/London" />
                    <option value="America/New_York" />
                    <option value="UTC" />
                  </datalist>
                </label>
                <button type="button" className="primary-button" disabled={scheduleSaving} onClick={() => void saveMealSchedule()}>
                  {scheduleSaving ? 'Saving…' : 'Save schedule'} <Check size={15} />
                </button>
              </div>
            </div>
            <div className="schedule-grid">
              {schedulePeriods.map(period => (
                <div className={`schedule-card ${period.is_active ? '' : 'schedule-disabled'}`} key={period.period_key}>
                  <div className="schedule-card-head">
                    <strong>{period.label}</strong>
                    <label className="schedule-active-toggle">
                      <input
                        type="checkbox"
                        checked={period.is_active}
                        onChange={e => updateScheduleField(period.period_key, { is_active: e.target.checked })}
                      />
                      Active
                    </label>
                  </div>
                  <div className="schedule-times">
                    <label>Start
                      <input type="time" value={period.start_time} onChange={e => updateScheduleField(period.period_key, { start_time: e.target.value })} />
                    </label>
                    <label>End
                      <input type="time" value={period.end_time === '24:00' ? '23:59' : period.end_time} onChange={e => updateScheduleField(period.period_key, { end_time: e.target.value })} />
                    </label>
                  </div>
                  <label className="schedule-text-field">Heading
                    <input value={period.heading} onChange={e => updateScheduleField(period.period_key, { heading: e.target.value })} />
                  </label>
                  <label className="schedule-text-field">Tagline
                    <input value={period.tagline} onChange={e => updateScheduleField(period.period_key, { tagline: e.target.value })} />
                  </label>
                </div>
              ))}
            </div>
          </section>

          <section className="staff-panel manager-tax-panel">
            <div className="panel-heading">
              <div><span className="eyebrow">BILLING CONFIGURATION</span><h2>Restaurant GST settings</h2></div>
              <span className={`tax-config-pill ${taxConfig.is_demo ? 'demo' : 'configured'}`}>{taxConfig.is_demo ? 'DEMO RATES' : 'CONFIGURED'}</span>
            </div>
            <p>Set CGST and SGST percentages applied to digital bills and cashier invoices. Historical finalized invoices remain unchanged.</p>
            <div className="tax-config-fields">
              <label>CGST (%)<input type="number" min="0" max="28" step="0.01" value={taxConfig.cgst_rate_percent ?? '0.00'} onChange={e => { setEditingTax(true); setTaxConfig(current => ({ ...current, cgst_rate_percent: e.target.value })) }} /></label>
              <label>SGST (%)<input type="number" min="0" max="28" step="0.01" value={taxConfig.sgst_rate_percent ?? '0.00'} onChange={e => { setEditingTax(true); setTaxConfig(current => ({ ...current, sgst_rate_percent: e.target.value })) }} /></label>
              <label className="tax-inclusive-toggle">
                <input
                  type="checkbox"
                  checked={Boolean(taxConfig.tax_inclusive)}
                  onChange={e => { setEditingTax(true); setTaxConfig(current => ({ ...current, tax_inclusive: e.target.checked })) }}
                />
                Menu prices are GST-inclusive
              </label>
              <button type="button" className="primary-button" onClick={() => void saveTaxConfig()} disabled={taxSaving}>
                {taxSaving ? 'Saving…' : 'Save tax rates'} <Check size={15} />
              </button>
            </div>
            {taxConfig.is_demo && <small className="tax-warning">The seeded rates are illustrative demo values, not legal tax advice.</small>}
          </section>
        </>
      )}

      {activeSection === 'team' && (
        <div className="staff-two-col">
          <section className="staff-panel">
            <div className="panel-heading">
              <div><span className="eyebrow">YOUR TEAM</span><h2>Cashiers & staff accounts</h2></div>
              <button type="button" className="subtle-button" onClick={() => setShowAddStaff(prev => !prev)}>
                <Plus size={14} /> {showAddStaff ? 'Cancel' : 'Add staff'}
              </button>
            </div>
            {showAddStaff && (
              <form className="manager-inline-form" onSubmit={e => { e.preventDefault(); void createStaff() }}>
                <input value={newStaffName} onChange={e => setNewStaffName(e.target.value)} placeholder="Full name" required />
                <input type="email" value={newStaffEmail} onChange={e => setNewStaffEmail(e.target.value)} placeholder="Work email" required />
                <input type="password" value={newStaffPassword} onChange={e => setNewStaffPassword(e.target.value)} placeholder="Password (12+ chars)" minLength={12} required />
                <select value={newStaffRole} onChange={e => setNewStaffRole(e.target.value as 'WAITER' | 'CASHIER' | 'KITCHEN' | 'MANAGER')}>
                  <option value="WAITER">Waiter</option>
                  <option value="CASHIER">Cashier</option>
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
              <div><span className="eyebrow">DINING FLOOR</span><h2>Tables & sessions</h2></div>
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
      )}

      {activeSection === 'pulse' && <DineFlowPulsePanel refresh={refresh} />}

      {activeSection === 'reports' && (
        <div className="staff-two-col">
          <section className="staff-panel">
            <div className="panel-heading">
              <div><span className="eyebrow">PERFORMANCE METRICS</span><h2>Restaurant reports</h2></div>
              <span className="muted-label">{reports?.invoices_count ?? 0} invoices</span>
            </div>
            {reports && (
              <>
                <div className="restaurant-profile-summary" style={{ marginBottom: 14 }}>
                  <div><span>Paid Invoiced Revenue</span><strong>{money(reports.paid_revenue_paise)}</strong></div>
                  <div><span>Pending Invoice Balance</span><strong>{money(reports.pending_revenue_paise)}</strong></div>
                  <div><span>Total CGST + SGST Invoiced</span><strong>{money(reports.total_tax_collected_paise)}</strong></div>
                  <div><span>Orders (Completed / Total)</span><strong>{reports.completed_orders} / {reports.total_orders}</strong></div>
                </div>
                <h3 className="sub-section-title">Top selling dishes</h3>
                {reports.top_dishes.length === 0 ? (
                  <p className="review-empty">No order statistics recorded yet.</p>
                ) : (
                  <div className="bill-lines">
                    {reports.top_dishes.map(d => (
                      <div className="bill-line" key={`${d.name}-${d.food_type}`}>
                        <div><strong>{d.name}</strong><small>{d.food_type} · {d.quantity_sold} sold</small></div>
                        <b>{money(d.revenue_paise)}</b>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </section>

          <section className="staff-panel">
            <div className="panel-heading">
              <div><span className="eyebrow">VERIFIED GUEST OPINIONS</span><h2>Customer feedback</h2></div>
              <span className="muted-label">{reviews.length} reviews</span>
            </div>
            {reviews.length === 0 ? (
              <div className="staff-empty"><MessageSquareText size={24} /><strong>No verified customer reviews yet</strong><span>Verified dish feedback submitted by guests appears here.</span></div>
            ) : (
              <div className="order-list">
                {reviews.slice(0, 15).map(rev => (
                  <div className="review-card" key={rev.id}>
                    <div className="review-card-top">
                      <strong>{rev.dish_name} <small>({rev.reviewer_name})</small></strong>
                      <span className="review-stars">{Array.from({ length: rev.rating }, (_, i) => <Star key={i} size={12} fill="currentColor" />)}</span>
                    </div>
                    {rev.comment && <p>{rev.comment}</p>}
                    <small>{rev.is_verified && <><ShieldCheck size={11} /> Verified order · </>}{new Date(rev.created_at).toLocaleString()}</small>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </main>
  )
}
