import { useCallback, useEffect, useMemo, useState } from 'react'
import { BellRing, Check, History, QrCode, Utensils } from 'lucide-react'
import { api } from '../api'
import type { ServiceRequest, StaffMe, StaffOrder } from '../types'
import { StatCard } from './FoodManagementStudio'
import { useStaffRealtime } from './staffRealtime'

export function WaiterDashboard({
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
  const [requests, setRequests] = useState<ServiceRequest[]>([])
  const [orders, setOrders] = useState<StaffOrder[]>([])
  const [onDuty, setOnDuty] = useState(Boolean(me.is_on_duty))
  const [busyId, setBusyId] = useState<number | null>(null)
  const [message, setMessage] = useState('')

  const load = useCallback(async () => {
    try {
      const [r, o, currentMe] = await Promise.all([
        api<ServiceRequest[]>('/staff/service-requests?include_completed=true', {}, true),
        api<StaffOrder[]>('/staff/orders', {}, true),
        api<StaffMe>('/staff/me', {}, true),
      ])
      setRequests(r)
      setOrders(o)
      setOnDuty(Boolean(currentMe.is_on_duty))
      onSyncIdentity?.(currentMe)
    } catch (e) {
      setMessage((e as Error).message)
    }
  }, [onSyncIdentity])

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
  const completed = requests.filter(r => r.status === 'COMPLETED')
  const activeTables = useMemo(
    () => Array.from(new Set([...orders.map(o => o.table_number), ...assigned.map(a => a.table_number)])).sort(),
    [orders, assigned],
  )

  return (
    <main className="staff-content">
      <div className="staff-page-heading">
        <div>
          <span className="eyebrow">FRONT OF HOUSE · {(me.restaurant_display_name || me.restaurant_name || 'DINEFLOW').toUpperCase()}</span>
          <h1>Your service desk.</h1>
          <p>Respond to guest Call Waiter notifications, manage your active tables, and track kitchen orders.</p>
        </div>
        <button type="button" className={`duty-toggle ${onDuty ? 'on' : ''}`} onClick={() => void toggleDuty()}>
          <i />{onDuty ? 'On duty' : 'Off duty'}
        </button>
      </div>
      {message && <div className="staff-message">{message}</div>}
      <div className="stats-row">
        <StatCard icon={<BellRing />} label="Waiting requests" value={pending.length} tone="red" />
        <StatCard icon={<Check />} label="Your active calls" value={assigned.length} tone="green" />
        <StatCard icon={<QrCode />} label="Assigned tables" value={activeTables.length} tone="gold" />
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
                        <Check size={14} /> Complete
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
            <div><span className="eyebrow">KITCHEN ACTIVITY & ASSIGNED TABLES</span><h2>Recent floor orders</h2></div>
            <button type="button" className="subtle-button" onClick={onRefresh}>Refresh</button>
          </div>
          {activeTables.length > 0 && (
            <div className="waiter-table-chips">
              <span>Active tables:</span>
              {activeTables.map(t => <strong key={t}>Table {t}</strong>)}
            </div>
          )}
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

      <section className="staff-panel" style={{ marginTop: 20 }}>
        <div className="panel-heading">
          <div><span className="eyebrow">SERVICE HISTORY</span><h2>Previously completed requests</h2></div>
          <span className="muted-label">{completed.length} completed</span>
        </div>
        {completed.length === 0 ? (
          <div className="staff-empty compact-empty"><History size={20} /><strong>No completed service calls yet</strong><span>Completed table requests appear here.</span></div>
        ) : (
          <div className="resolved-alerts-strip">
            {completed.slice(0, 12).map(req => (
              <div className="resolved-alert-chip" key={req.id}>
                <span>Table {req.table_number} · {req.request_type.replace(/_/g, ' ')}</span>
                <strong className="approved">COMPLETED</strong>
              </div>
            ))}
          </div>
        )}
      </section>
    </main>
  )
}
