import { useCallback, useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { AlertTriangle, Check, ChefHat, Clock3, Flame, Leaf, Utensils, X } from 'lucide-react'
import { api } from '../api'
import type { MenuAvailabilityAlert, StaffKitchenMenuItem, StaffMe, StaffOrder } from '../types'
import { KITCHEN_ALERT_REASONS, useStaffRealtime } from './staffRealtime'

const STATUS_DISPLAY: Record<string, string> = {
  PLACED: 'NEW',
  NEW: 'NEW',
  ACCEPTED: 'ACCEPTED',
  PREPARING: 'PREPARING',
  READY: 'READY',
  COMPLETED: 'COMPLETED',
}

function formatElapsedTime(createdAtIso: string, nowMs: number): { label: string; isLong: boolean } {
  const diffSec = Math.max(0, Math.floor((nowMs - new Date(createdAtIso).getTime()) / 1000))
  const mins = Math.floor(diffSec / 60)
  const secs = diffSec % 60
  return {
    label: mins > 0 ? `${mins}m ${secs}s elapsed` : `${secs}s elapsed`,
    isLong: mins >= 15,
  }
}

export function KitchenDashboard({
  me,
  refresh,
  onSyncIdentity,
}: {
  me: StaffMe
  refresh: number
  onSyncIdentity?: (nextMe: StaffMe) => void
}) {
  const [section, setSection] = useState<'VEG' | 'NON_VEG'>('VEG')
  const [orders, setOrders] = useState<StaffOrder[]>([])
  const [sectionDishes, setSectionDishes] = useState<StaffKitchenMenuItem[]>([])
  const [alerts, setAlerts] = useState<MenuAvailabilityAlert[]>([])
  const [busyItemId, setBusyItemId] = useState<number | null>(null)
  const [nowMs, setNowMs] = useState(() => Date.now())
  const [message, setMessage] = useState('')
  const [notice, setNotice] = useState('')

  // Out-of-stock / menu removal modal state
  const [requestTarget, setRequestTarget] = useState<{ id: number; name: string } | null>(null)
  const [requestType, setRequestType] = useState<'MARK_UNAVAILABLE' | 'REQUEST_REMOVAL'>('MARK_UNAVAILABLE')
  const [requestReason, setRequestReason] = useState<string>(KITCHEN_ALERT_REASONS[0])
  const [requestNote, setRequestNote] = useState('')
  const [requestBusy, setRequestBusy] = useState(false)

  const loadSeqRef = useRef(0)

  const load = useCallback(async () => {
    const seq = ++loadSeqRef.current
    try {
      const [ords, dishes, reqs, currentMe] = await Promise.all([
        api<StaffOrder[]>(`/staff/orders?section=${section}`, {}, true),
        api<StaffKitchenMenuItem[]>(`/staff/menu-items?section=${section}`, {}, true),
        api<MenuAvailabilityAlert[]>('/staff/menu-requests', {}, true),
        api<StaffMe>('/staff/me', {}, true),
      ])
      if (seq !== loadSeqRef.current) return
      setOrders(ords)
      setSectionDishes(dishes)
      setAlerts(reqs)
      onSyncIdentity?.(currentMe)
    } catch (e) {
      if (seq === loadSeqRef.current) {
        setMessage((e as Error).message)
      }
    }
  }, [section, onSyncIdentity])

  const wsConnected = useStaffRealtime(me.restaurant_id, true, load)

  useEffect(() => {
    void load()
    const pollMs = wsConnected ? 20_000 : 4_000
    const timer = window.setInterval(() => {
      if (typeof document === 'undefined' || document.visibilityState === 'visible') {
        void load()
      }
    }, pollMs)
    const clock = window.setInterval(() => setNowMs(Date.now()), 10_000)
    return () => {
      window.clearInterval(timer)
      window.clearInterval(clock)
    }
  }, [section, refresh, load, wsConnected])

  useEffect(() => {
    if (!requestTarget) return
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') setRequestTarget(null)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [requestTarget])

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

  const openStockDialog = (dishId: number, dishName: string, mode: 'MARK_UNAVAILABLE' | 'REQUEST_REMOVAL') => {
    setRequestTarget({ id: dishId, name: dishName })
    setRequestType(mode)
    setRequestReason(mode === 'MARK_UNAVAILABLE' ? 'Ingredients unavailable' : 'Item discontinued')
    setRequestNote('')
    setMessage('')
  }

  const submitKitchenAlert = async () => {
    if (!requestTarget) return
    setRequestBusy(true)
    setMessage('')
    setNotice('')
    try {
      await api('/staff/menu-requests', {
        method: 'POST',
        body: JSON.stringify({
          menu_item_id: requestTarget.id,
          request_type: requestType,
          reason: requestReason,
          note: requestNote.trim(),
          kitchen_section: section,
        }),
      }, true)
      setNotice(
        requestType === 'MARK_UNAVAILABLE'
          ? `${requestTarget.name} marked temporarily unavailable and Manager & Cashier notified.`
          : `Menu removal request for ${requestTarget.name} sent to Manager & Cashier for approval.`,
      )
      setRequestTarget(null)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setRequestBusy(false)
    }
  }

  const sectionAlerts = alerts.filter(a => a.kitchen_section === section || a.kitchen_section === 'ALL')

  return (
    <main className="staff-content kitchen-content">
      <div className="staff-page-heading">
        <div>
          <span className="eyebrow">KITCHEN DISPLAY · {(me.restaurant_display_name || me.restaurant_name || 'DINEFLOW').toUpperCase()}</span>
          <h1>Let's get cooking.</h1>
          <p>Separate VEG & NON-VEG preparation queues with instant stock alerts to Manager and Cashier.</p>
        </div>
        <span className={`live-dot ${wsConnected ? '' : 'polling'}`}>{wsConnected ? 'LIVE UPDATES' : 'AUTO REFRESH'}</span>
      </div>
      <div className="kitchen-tabs">
        <button type="button" className={section === 'VEG' ? 'active veg-active' : ''} onClick={() => setSection('VEG')}><Leaf size={19} /> VEG ORDERS</button>
        <button type="button" className={section === 'NON_VEG' ? 'active nonveg-active' : ''} onClick={() => setSection('NON_VEG')}><Flame size={19} /> NON-VEG ORDERS</button>
      </div>
      {message && <div className="staff-message">{message}</div>}
      {notice && (
        <div className="order-confirmation">
          <Check size={16} />{notice}
          <button type="button" aria-label="Dismiss notice" onClick={() => setNotice('')}><X size={14} /></button>
        </div>
      )}

      <div className="kitchen-orders">
        {orders.map(order => (
          <article className={`kitchen-order-card section-${section.toLowerCase()}`} key={order.id}>
            <div className="kitchen-order-head">
              <div><span className="eyebrow">ORDER #{order.id}</span><h3>Table {order.table_number}</h3></div>
              <span className={`status-pill ${order.status.toLowerCase()}`}>{STATUS_DISPLAY[order.status] || order.status}</span>
            </div>
            {order.customer_note && <div className="kitchen-customer-note"><strong>Guest note:</strong> {order.customer_note}</div>}
            <div className="kitchen-order-items">
              {order.items.map(item => (
                <div className="kitchen-item" key={item.id}>
                  <div>
                    <strong>{item.quantity}× {item.item_name}{item.variant_label ? ` · ${item.variant_label}` : ''}</strong>
                    {item.note && <span>{item.note}</span>}
                    <small>{STATUS_DISPLAY[item.status] || item.status}</small>
                  </div>
                  <div className="kitchen-item-actions">
                    {(item.status === 'PLACED' || item.status === 'NEW') && (
                      <>
                        <button type="button" disabled={busyItemId === item.id} onClick={() => void updateItem(item.id, 'ACCEPTED')}>
                          Accept
                        </button>
                        <button type="button" disabled={busyItemId === item.id} onClick={() => void updateItem(item.id, 'PREPARING')}>
                          Start Preparing
                        </button>
                      </>
                    )}
                    {item.status === 'ACCEPTED' && (
                      <button type="button" disabled={busyItemId === item.id} onClick={() => void updateItem(item.id, 'PREPARING')}>
                        Start Preparing
                      </button>
                    )}
                    {item.status === 'PREPARING' && (
                      <button type="button" className="ready-action" disabled={busyItemId === item.id} onClick={() => void updateItem(item.id, 'READY')}>
                        Mark Ready
                      </button>
                    )}
                    {item.status === 'READY' && (
                      <span className="ready-label kitchen-handed-pill">
                        <Check size={14} /> Ready · Sent to Waiter
                      </span>
                    )}
                    {item.status === 'COMPLETED' && <span className="ready-label"><Check size={14} /> Delivered</span>}
                    <button
                      type="button"
                      className="kitchen-alert-mini-btn"
                      title="Mark temporarily unavailable"
                      onClick={() => openStockDialog(item.menu_item_id, item.item_name, 'MARK_UNAVAILABLE')}
                    >
                      MARK TEMPORARILY UNAVAILABLE
                    </button>
                  </div>
                </div>
              ))}
            </div>
            <div className="kitchen-order-foot">
              <span><Clock3 size={14} /> {new Date(order.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
              {(() => {
                const elapsed = formatElapsedTime(order.created_at, nowMs)
                return <strong className={`kitchen-elapsed-pill ${elapsed.isLong ? 'long' : ''}`}>{elapsed.label}</strong>
              })()}
            </div>
          </article>
        ))}
      </div>
      {orders.length === 0 && (
        <div className="staff-empty large">
          <ChefHat size={32} />
          <strong>No {section === 'VEG' ? 'vegetarian' : 'non-vegetarian'} orders right now</strong>
          <span>New orders will appear here automatically.</span>
        </div>
      )}

      <div className="staff-two-col kitchen-stock-grid">
        <section className="staff-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">{section} KITCHEN STOCK CONTROL</span>
              <h2>Dish availability & removal alerts</h2>
            </div>
            <span className="muted-label">{sectionDishes.length} dishes</span>
          </div>
          {sectionDishes.length === 0 ? (
            <div className="staff-empty"><Utensils size={24} /><strong>No dishes in {section} section</strong></div>
          ) : (
            <div className="kitchen-dish-stock-list">
              {sectionDishes.map(dish => (
                <div className="kitchen-dish-row" key={dish.id}>
                  <div className="kitchen-dish-info">
                    <strong>{dish.name}</strong>
                    <span>
                      {dish.category_name} ·{' '}
                      <em className={`status-inline ${dish.availability_status.toLowerCase()}`}>
                        {dish.availability_status === 'OUT_OF_STOCK' ? 'Currently Unavailable' : dish.availability_status.replace(/_/g, ' ')}
                      </em>
                    </span>
                  </div>
                  <div className="kitchen-dish-btns">
                    <button
                      type="button"
                      className="stock-oos-btn"
                      disabled={dish.availability_status === 'OUT_OF_STOCK'}
                      onClick={() => openStockDialog(dish.id, dish.name, 'MARK_UNAVAILABLE')}
                    >
                      MARK ITEM UNAVAILABLE
                    </button>
                    <button
                      type="button"
                      className="subtle-button kitchen-remove-btn"
                      onClick={() => openStockDialog(dish.id, dish.name, 'REQUEST_REMOVAL')}
                    >
                      REQUEST MENU REMOVAL
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="staff-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">ALERT STATUS TRACKER</span>
              <h2>Sent to Manager & Cashier</h2>
            </div>
            <span className="muted-label">{sectionAlerts.length} alerts</span>
          </div>
          {sectionAlerts.length === 0 ? (
            <div className="staff-empty"><AlertTriangle size={24} /><strong>No kitchen alerts submitted</strong><span>Flagged unavailable items appear here with review status.</span></div>
          ) : (
            <div className="kitchen-alerts-history">
              {sectionAlerts.slice(0, 10).map(alert => (
                <div className={`alert-status-row status-${alert.status.toLowerCase()}`} key={alert.id}>
                  <div>
                    <strong>{alert.item_name}</strong>
                    <span>
                      {alert.request_type === 'MARK_UNAVAILABLE' ? 'Temporarily Unavailable' : 'Removal Request'} · {alert.reason}
                    </span>
                    {alert.review_note && <small>Decision note: {alert.review_note}</small>}
                  </div>
                  <span className={`status-pill ${alert.status.toLowerCase()}`}>{alert.status}</span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <AnimatePresence>
        {requestTarget && (
          <motion.div className="modal-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setRequestTarget(null)}>
            <motion.div className="editor-modal kitchen-alert-modal" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 12 }} onClick={e => e.stopPropagation()}>
              <div className="editor-modal-head">
                <div>
                  <span className="eyebrow">KITCHEN SECTION · {section}</span>
                  <h2>{requestType === 'MARK_UNAVAILABLE' ? 'MARK TEMPORARILY UNAVAILABLE' : 'REQUEST MENU REMOVAL'}</h2>
                </div>
                <button type="button" className="modal-close" aria-label="Close modal" onClick={() => setRequestTarget(null)}><X size={18} /></button>
              </div>
              <p className="kitchen-modal-desc">
                <strong>{requestTarget.name}</strong> —{' '}
                {requestType === 'MARK_UNAVAILABLE'
                  ? 'Immediately hides/blocks new customer orders and marks this dish Currently Unavailable while notifying Manager & Cashier.'
                  : 'Sends a permanent removal request to Manager & Cashier for approval. Kitchen staff cannot permanently delete items directly.'}
              </p>
              <form className="editor-form" onSubmit={e => { e.preventDefault(); void submitKitchenAlert() }}>
                <label className="editor-field">Action type
                  <select value={requestType} onChange={e => setRequestType(e.target.value as 'MARK_UNAVAILABLE' | 'REQUEST_REMOVAL')}>
                    <option value="MARK_UNAVAILABLE">Mark Temporarily Unavailable (Immediate)</option>
                    <option value="REQUEST_REMOVAL">Request Permanent Menu Removal (Approval Needed)</option>
                  </select>
                </label>
                <label className="editor-field">Reason
                  <select value={requestReason} onChange={e => setRequestReason(e.target.value)}>
                    {KITCHEN_ALERT_REASONS.map(r => <option key={r} value={r}>{r}</option>)}
                  </select>
                </label>
                <label className="editor-field">Additional kitchen note (optional)
                  <textarea value={requestNote} onChange={e => setRequestNote(e.target.value)} placeholder="e.g. Fresh paneer exhausted during lunch rush" maxLength={500} />
                </label>
                <div className="editor-actions">
                  <button type="button" className="subtle-button" onClick={() => setRequestTarget(null)}>Cancel</button>
                  <button type="submit" className="primary-button" disabled={requestBusy}>
                    {requestBusy ? 'Sending…' : requestType === 'MARK_UNAVAILABLE' ? 'Confirm MARK TEMPORARILY UNAVAILABLE' : 'Send Removal Request'}
                  </button>
                </div>
              </form>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </main>
  )
}
