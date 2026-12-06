import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { motion } from 'framer-motion'
import {
  ArrowRightLeft,
  BellRing,
  Check,
  CheckCircle2,
  ClipboardCheck,
  History,
  LogOut,
  Power,
  RefreshCw,
  Utensils,
} from 'lucide-react'
import { api, getStaffWebSocketUrl, money } from '../api'
import type {
  OnDutyWaiter,
  OrderItem,
  ServiceRequest,
  StaffMe,
  StaffOrder,
  StaffTableSession,
} from '../types'

type ReadyQueueEntry = {
  orderId: number
  tableNumber: string
  createdAt: string
  customerNote: string
  item: OrderItem
}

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
  const [tables, setTables] = useState<StaffTableSession[]>([])
  const [waiters, setWaiters] = useState<OnDutyWaiter[]>([])
  const [handoverTargets, setHandoverTargets] = useState<Record<number, number>>({})
  const [onDuty, setOnDuty] = useState<boolean>(me.is_on_duty)
  const [loading, setLoading] = useState<boolean>(true)
  const [busyKey, setBusyKey] = useState<string | null>(null)
  const [message, setMessage] = useState<string>('')
  const [wsLive, setWsLive] = useState<boolean>(false)
  const wsRef = useRef<WebSocket | null>(null)

  const load = useCallback(async () => {
    try {
      const [reqs, ords, tbls, peers, currentMe] = await Promise.all([
        api<ServiceRequest[]>('/staff/service-requests', {}, true),
        api<StaffOrder[]>('/staff/orders?include_completed=true', {}, true),
        api<StaffTableSession[]>('/staff/tables', {}, true),
        api<OnDutyWaiter[]>('/staff/waiters/on-duty', {}, true),
        api<StaffMe>('/staff/me', {}, true),
      ])
      setRequests(reqs)
      setOrders(ords)
      setTables(tbls)
      setWaiters(peers)
      setOnDuty(Boolean(currentMe.is_on_duty))
      onSyncIdentity?.(currentMe)
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setLoading(false)
    }
  }, [onSyncIdentity])

  useEffect(() => {
    void load()
  }, [load, refresh])

  useEffect(() => {
    const timer = window.setInterval(() => {
      void load()
    }, 6000)
    return () => window.clearInterval(timer)
  }, [load])

  useEffect(() => {
    let closed = false
    let retryTimer: number | null = null

    const connect = async () => {
      try {
        const wsUrl = await getStaffWebSocketUrl(me.restaurant_id)
        if (closed) return
        const ws = new WebSocket(wsUrl)
        wsRef.current = ws
        ws.onopen = () => setWsLive(true)
        ws.onclose = () => {
          setWsLive(false)
          if (!closed) {
            retryTimer = window.setTimeout(() => void connect(), 3500)
          }
        }
        ws.onmessage = () => {
          void load()
        }
      } catch {
        setWsLive(false)
        if (!closed) {
          retryTimer = window.setTimeout(() => void connect(), 5000)
        }
      }
    }

    void connect()
    return () => {
      closed = true
      if (retryTimer) window.clearTimeout(retryTimer)
      wsRef.current?.close()
    }
  }, [me.restaurant_id, load])

  const toggleDuty = async () => {
    setBusyKey('duty')
    setMessage('')
    try {
      const res = await api<{ is_on_duty: boolean }>('/staff/duty', {
        method: 'PUT',
        body: JSON.stringify({ is_on_duty: !onDuty }),
      }, true)
      setOnDuty(Boolean(res.is_on_duty))
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setBusyKey(null)
    }
  }

  const actRequest = async (id: number, action: 'claim' | 'in-progress' | 'complete') => {
    setBusyKey(`req:${id}`)
    setMessage('')
    try {
      await api(`/staff/service-requests/${id}/${action}`, { method: 'POST' }, true)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setBusyKey(null)
    }
  }

  const handoverRequest = async (req: ServiceRequest) => {
    const otherOnDuty = waiters.filter(w => w.is_on_duty && w.name !== req.assigned_waiter && !w.is_self)
    const chosenId = handoverTargets[req.id] || otherOnDuty[0]?.id
    if (!chosenId) {
      setMessage('No other active on-duty waiter is available to hand over this request.')
      return
    }
    setBusyKey(`handover:${req.id}`)
    setMessage('')
    try {
      const res = await api<{ assigned_waiter: string; table_number: string }>(
        `/staff/service-requests/${req.id}/handover`,
        {
          method: 'POST',
          body: JSON.stringify({ target_waiter_id: chosenId, note: `Handed over by ${me.name}` }),
        },
        true,
      )
      setMessage(`Table ${res.table_number} request handed over to ${res.assigned_waiter}.`)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setBusyKey(null)
    }
  }

  const deliverOrderItem = async (itemId: number, label: string, tableNum: string) => {
    setBusyKey(`item:${itemId}`)
    setMessage('')
    try {
      await api(`/staff/order-items/${itemId}/status`, {
        method: 'PATCH',
        body: JSON.stringify({ status: 'COMPLETED' }),
      }, true)
      setMessage(`Delivered ${label} to Table ${tableNum}.`)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setBusyKey(null)
    }
  }

  const updateOrderStatus = async (orderId: number, status: 'SERVED' | 'COMPLETED') => {
    setBusyKey(`order:${orderId}`)
    setMessage('')
    try {
      await api(`/staff/orders/${orderId}/status`, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      }, true)
      setMessage(status === 'SERVED' ? `Order #${orderId} marked Served.` : `Order #${orderId} completed.`)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setBusyKey(null)
    }
  }

  const closeTableSession = async (tbl: StaffTableSession) => {
    if (!window.confirm(`Close dining visit for Table ${tbl.table_number}?`)) return
    setBusyKey(`table:${tbl.id}`)
    setMessage('')
    try {
      const res = await api<{ message?: string }>(`/staff/tables/${tbl.id}/close-session`, {
        method: 'POST',
      }, true)
      setMessage(res.message || `Table ${tbl.table_number} session closed.`)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setBusyKey(null)
    }
  }

  const readyQueue = useMemo<ReadyQueueEntry[]>(() => {
    const out: ReadyQueueEntry[] = []
    for (const order of orders) {
      if (order.status === 'COMPLETED' || order.status === 'CANCELLED') continue
      for (const item of order.items) {
        if (item.status === 'READY') {
          out.push({
            orderId: order.id,
            tableNumber: order.table_number,
            createdAt: item.ready_at || order.updated_at || order.created_at,
            customerNote: order.customer_note,
            item,
          })
        }
      }
    }
    return out
  }, [orders])

  const activeOrders = useMemo(
    () => orders.filter(o => !['COMPLETED', 'CANCELLED'].includes(o.status)),
    [orders],
  )

  const deliveredHistory = useMemo(
    () =>
      orders
        .filter(o => o.status === 'COMPLETED' || o.items.some(i => i.status === 'COMPLETED'))
        .slice(0, 12),
    [orders],
  )

  const otherOnDutyWaiters = useMemo(
    () => waiters.filter(w => w.is_on_duty && !w.is_self),
    [waiters],
  )

  return (
    <div className="staff-workspace">
      <div className="staff-page-heading">
        <div>
          <span className="eyebrow">FLOOR SERVICE & DELIVERY</span>
          <h1>Waiter Command Deck</h1>
          <p>
            Track ready kitchen dishes item-by-item, respond to table requests, hand over open calls, and close completed table visits.
          </p>
        </div>
        <div className="staff-action-row">
          <span className={`ws-pill ${wsLive ? 'live' : ''}`}>
            {wsLive ? 'Live updates' : 'Auto refresh'}
          </span>
          <button
            type="button"
            className={`duty-toggle-btn ${onDuty ? 'on' : 'off'}`}
            disabled={busyKey === 'duty'}
            onClick={() => void toggleDuty()}
          >
            <Power size={15} /> {onDuty ? 'On Duty' : 'Off Duty'}
          </button>
          <button type="button" className="subtle-button" onClick={onRefresh}>
            <RefreshCw size={14} /> Refresh
          </button>
        </div>
      </div>

      {!onDuty && (
        <div className="inline-warning">
          You are currently marked Off Duty. Switch to On Duty to claim new guest table calls.
        </div>
      )}
      {message && <div className="inline-banner">{message}</div>}

      <div className="stats-row">
        <div className="stat-card">
          <span>Ready to Deliver</span>
          <strong>{readyQueue.length}</strong>
        </div>
        <div className="stat-card">
          <span>Open Table Calls</span>
          <strong>{requests.length}</strong>
        </div>
        <div className="stat-card">
          <span>Active Floor Orders</span>
          <strong>{activeOrders.length}</strong>
        </div>
        <div className="stat-card">
          <span>Active Tables</span>
          <strong>{tables.filter(t => t.has_open_session).length}</strong>
        </div>
      </div>

      {/* Persistent Food Delivery Checklist */}
      <section className="staff-panel waiter-ready-queue">
        <div className="panel-heading">
          <div>
            <span className="eyebrow">KITCHEN TO TABLE HANDOFF</span>
            <h2>Ready Dishes Delivery Checklist</h2>
          </div>
          <span className="muted-label">{readyQueue.length} item(s) waiting pickup</span>
        </div>
        {loading ? (
          <div className="staff-empty"><span>Loading floor queue…</span></div>
        ) : readyQueue.length === 0 ? (
          <div className="staff-empty">
            <ClipboardCheck size={24} />
            <strong>All ready dishes are delivered</strong>
            <span>New items prepared by Kitchen will appear here immediately with Table & Serve actions.</span>
          </div>
        ) : (
          <div className="waiter-item-checklist">
            {readyQueue.map(entry => (
              <motion.div
                layout
                key={entry.item.id}
                className="waiter-ready-item-card"
              >
                <div className="waiter-ready-meta">
                  <span className="table-pill">Table {entry.tableNumber}</span>
                  <span className={`diet-dot-badge ${entry.item.food_type.toLowerCase()}`}>
                    {entry.item.food_type}
                  </span>
                  <strong>
                    {entry.item.quantity} × {entry.item.item_name}
                    {entry.item.variant_label ? ` (${entry.item.variant_label})` : ''}
                  </strong>
                  <small>
                    Order #{entry.orderId} · Ready {new Date(entry.createdAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                    {entry.item.note ? ` · Note: ${entry.item.note}` : ''}
                  </small>
                </div>
                <button
                  type="button"
                  className="primary-button waiter-step-btn"
                  disabled={busyKey === `item:${entry.item.id}`}
                  onClick={() => void deliverOrderItem(entry.item.id, entry.item.item_name, entry.tableNumber)}
                >
                  <Check size={14} /> Mark Item Delivered
                </button>
              </motion.div>
            ))}
          </div>
        )}
      </section>

      <div className="staff-two-col">
        {/* Service Requests + Handover */}
        <section className="staff-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">GUEST ASSISTANCE</span>
              <h2>Table Calls & Handover</h2>
            </div>
            <span className="muted-label">{requests.length} open</span>
          </div>
          {requests.length === 0 ? (
            <div className="staff-empty">
              <BellRing size={24} />
              <strong>No pending waiter calls</strong>
              <span>Guest calls for water, plates, cutlery, or bills appear here in real time.</span>
            </div>
          ) : (
            <div className="request-stack">
              {requests.map(req => {
                const isMine = req.assigned_waiter === me.name
                const selectedPeerId = handoverTargets[req.id] ?? otherOnDutyWaiters[0]?.id ?? ''
                return (
                  <div className={`request-card status-${req.status.toLowerCase()}`} key={req.id}>
                    <div className="request-top">
                      <span className="table-pill">Table {req.table_number}</span>
                      <span className="status-pill">{req.status.replace('_', ' ')}</span>
                    </div>
                    <strong>{req.request_type.replace(/_/g, ' ')}</strong>
                    {req.note && <p>{req.note}</p>}
                    <small>
                      {req.assigned_waiter ? `Assigned: ${req.assigned_waiter}` : 'Unassigned'} ·{' '}
                      {new Date(req.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                    </small>
                    <div className="request-actions">
                      {req.status === 'PENDING' && (
                        <button
                          type="button"
                          className="primary-button waiter-step-btn"
                          disabled={!onDuty || busyKey === `req:${req.id}`}
                          onClick={() => void actRequest(req.id, 'claim')}
                        >
                          Accept Call
                        </button>
                      )}
                      {req.status === 'ACCEPTED' && isMine && (
                        <button
                          type="button"
                          className="primary-button waiter-step-btn"
                          disabled={busyKey === `req:${req.id}`}
                          onClick={() => void actRequest(req.id, 'in-progress')}
                        >
                          Start Serving
                        </button>
                      )}
                      {(req.status === 'IN_PROGRESS' || (req.status === 'ACCEPTED' && isMine)) && (
                        <button
                          type="button"
                          className="ready-action waiter-step-btn"
                          disabled={busyKey === `req:${req.id}`}
                          onClick={() => void actRequest(req.id, 'complete')}
                        >
                          <CheckCircle2 size={14} /> Complete
                        </button>
                      )}
                    </div>
                    {(req.status === 'ACCEPTED' || req.status === 'IN_PROGRESS') && isMine && otherOnDutyWaiters.length > 0 && (
                      <div className="waiter-handover-bar">
                        <select
                          aria-label={`Hand over Table ${req.table_number} request`}
                          value={selectedPeerId}
                          onChange={e => setHandoverTargets(prev => ({ ...prev, [req.id]: Number(e.target.value) }))}
                        >
                          {otherOnDutyWaiters.map(peer => (
                            <option key={peer.id} value={peer.id}>
                              Hand over to {peer.name}
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          className="subtle-button"
                          disabled={busyKey === `handover:${req.id}` || !selectedPeerId}
                          onClick={() => void handoverRequest(req)}
                        >
                          <ArrowRightLeft size={13} /> Hand Over
                        </button>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </section>

        {/* Active Floor Orders (Order & Item Breakdown) */}
        <section className="staff-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">TABLE ORDERS</span>
              <h2>Order & Partial Delivery Status</h2>
            </div>
            <span className="muted-label">{activeOrders.length} active</span>
          </div>
          {activeOrders.length === 0 ? (
            <div className="staff-empty">
              <Utensils size={24} />
              <strong>No active table orders</strong>
            </div>
          ) : (
            <div className="request-stack">
              {activeOrders.map(order => {
                const activeLines = order.items.filter(i => i.status !== 'CANCELLED')
                const completedCount = activeLines.filter(i => i.status === 'COMPLETED').length
                const allReadyOrDone =
                  activeLines.length > 0 && activeLines.every(i => i.status === 'READY' || i.status === 'COMPLETED')
                return (
                  <div className="request-card" key={order.id}>
                    <div className="request-top">
                      <span className="table-pill">Table {order.table_number}</span>
                      <span className="status-pill">{order.status}</span>
                    </div>
                    <strong>
                      Order #{order.id} · {money(order.total_paise)}
                    </strong>
                    <small>
                      Delivered {completedCount}/{activeLines.length} item(s)
                    </small>
                    <ul className="waiter-order-lines">
                      {order.items.map(line => (
                        <li key={line.id} className={`line-state-${line.status.toLowerCase()}`}>
                          <span>
                            {line.quantity}× {line.item_name}
                            {line.variant_label ? ` (${line.variant_label})` : ''}
                          </span>
                          <div className="waiter-line-right">
                            <em>
                              {line.status}
                              {line.delivered_by_waiter ? ` · ${line.delivered_by_waiter}` : ''}
                            </em>
                            {line.status === 'READY' && (
                              <button
                                type="button"
                                className="mini-deliver-btn"
                                disabled={busyKey === `item:${line.id}`}
                                onClick={() => void deliverOrderItem(line.id, line.item_name, order.table_number)}
                              >
                                Deliver
                              </button>
                            )}
                          </div>
                        </li>
                      ))}
                    </ul>
                    {allReadyOrDone && order.status !== 'COMPLETED' && (
                      <div className="request-actions">
                        {order.status !== 'SERVED' && (
                          <button
                            type="button"
                            className="subtle-button"
                            disabled={busyKey === `order:${order.id}`}
                            onClick={() => void updateOrderStatus(order.id, 'SERVED')}
                          >
                            Mark Table Served
                          </button>
                        )}
                        <button
                          type="button"
                          className="primary-button waiter-step-btn"
                          disabled={busyKey === `order:${order.id}`}
                          onClick={() => void updateOrderStatus(order.id, 'COMPLETED')}
                        >
                          <CheckCircle2 size={14} /> Serve All Ready Items
                        </button>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </section>
      </div>

      {/* Floor Tables Session Closure + Delivery History */}
      <div className="staff-two-col">
        <section className="staff-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">TABLE VISITS</span>
              <h2>Active Tables & Close Session</h2>
            </div>
            <span className="muted-label">{tables.filter(t => t.has_open_session).length} open</span>
          </div>
          <div className="waiter-table-grid">
            {tables.map(tbl => {
              const blocked = tbl.unsettled_orders > 0 || tbl.open_requests > 0
              return (
                <div className={`waiter-table-card ${tbl.has_open_session ? 'open' : 'idle'}`} key={tbl.id}>
                  <div className="waiter-table-head">
                    <strong>Table {tbl.table_number}</strong>
                    <span className={`status-pill ${tbl.has_open_session ? '' : 'muted'}`}>
                      {tbl.has_open_session ? 'Occupied' : 'Free'}
                    </span>
                  </div>
                  <small>
                    {tbl.has_open_session
                      ? `${tbl.unsettled_orders} active order(s) · ${tbl.open_requests} open call(s)`
                      : `Seats ${tbl.seating_capacity}`}
                  </small>
                  {tbl.has_open_session && (
                    <button
                      type="button"
                      className="subtle-button waiter-step-btn"
                      disabled={blocked || busyKey === `table:${tbl.id}`}
                      title={blocked ? 'Deliver active orders and close open calls before ending session' : 'Close customer dining session'}
                      onClick={() => void closeTableSession(tbl)}
                    >
                      <LogOut size={13} /> Close Table Visit
                    </button>
                  )}
                </div>
              )
            })}
          </div>
        </section>

        <section className="staff-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">FLOOR AUDIT LOG</span>
              <h2>Recent Delivery History</h2>
            </div>
            <span className="muted-label">{deliveredHistory.length} recent</span>
          </div>
          {deliveredHistory.length === 0 ? (
            <div className="staff-empty">
              <History size={22} />
              <strong>No completed deliveries yet</strong>
              <span>Completed dishes and table orders persist here across reloads.</span>
            </div>
          ) : (
            <div className="request-stack">
              {deliveredHistory.map(order => (
                <div className="request-card history-card" key={order.id}>
                  <div className="request-top">
                    <span className="table-pill">Table {order.table_number}</span>
                    <span className="status-pill">{order.status}</span>
                  </div>
                  <strong>
                    Order #{order.id} · {money(order.total_paise)}
                  </strong>
                  <ul className="waiter-order-lines">
                    {order.items
                      .filter(i => i.status === 'COMPLETED')
                      .map(line => (
                        <li key={line.id}>
                          <span>
                            {line.quantity}× {line.item_name}
                            {line.variant_label ? ` (${line.variant_label})` : ''}
                          </span>
                          <em>
                            {line.delivered_by_waiter ? `Delivered by ${line.delivered_by_waiter}` : 'Delivered'}
                          </em>
                        </li>
                      ))}
                  </ul>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
