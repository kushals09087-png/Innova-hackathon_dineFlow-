import { useCallback, useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import {
  Check, ChefHat, ClipboardCheck, Clock3, Flame, Sparkles, UtensilsCrossed, X,
} from 'lucide-react'
import { api, money } from '../api'
import type { TranslationDictionary } from '../i18n'
import type { CustomerOrder } from '../types'

const LIVETRACK_STAGES = [
  'PLACED',
  'ACCEPTED',
  'PREPARING',
  'READY',
  'SERVED',
  'COMPLETED',
] as const

type LiveTrackStage = (typeof LIVETRACK_STAGES)[number]

function normaliseStageIndex(status: string): number {
  const s = status === 'NEW' ? 'PLACED' : status
  return LIVETRACK_STAGES.indexOf(s as LiveTrackStage)
}

function getStageTimestamp(order: CustomerOrder, stage: LiveTrackStage): string | null | undefined {
  switch (stage) {
    case 'PLACED':
      return order.created_at
    case 'ACCEPTED':
      return order.accepted_at
    case 'PREPARING':
      return order.preparing_at
    case 'READY':
      return order.ready_at
    case 'SERVED':
      return order.served_at
    case 'COMPLETED':
      return order.completed_at
  }
}

function formatStageTime(iso?: string | null): string {
  if (!iso) return ''
  return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

function stageIcon(stage: LiveTrackStage) {
  switch (stage) {
    case 'PLACED':
      return <ClipboardCheck size={14} />
    case 'ACCEPTED':
      return <Check size={14} />
    case 'PREPARING':
      return <Flame size={14} />
    case 'READY':
      return <ChefHat size={14} />
    case 'SERVED':
      return <UtensilsCrossed size={14} />
    case 'COMPLETED':
      return <Sparkles size={14} />
  }
}

export function LiveTrackDrawer({
  sessionId,
  wsConnected,
  realtimeTick,
  highlightOrderId,
  t,
  onClose,
}: {
  sessionId: number
  wsConnected: boolean
  realtimeTick: number
  highlightOrderId?: number | null
  t: TranslationDictionary
  onClose: () => void
}) {
  const [orders, setOrders] = useState<CustomerOrder[]>([])
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')

  const loadOrders = useCallback(async (isInitial = false) => {
    try {
      setOrders(await api<CustomerOrder[]>(`/customer/sessions/${sessionId}/orders`, {}, true))
      setError('')
    } catch (e) {
      setError((e as Error).message)
    } finally {
      if (isInitial) setBusy(false)
    }
  }, [sessionId])

  useEffect(() => {
    void loadOrders(orders.length === 0)
    const pollMs = wsConnected ? 25_000 : 5_000
    const timer = window.setInterval(() => {
      if (typeof document === 'undefined' || document.visibilityState === 'visible') {
        void loadOrders(false)
      }
    }, pollMs)
    return () => window.clearInterval(timer)
  }, [loadOrders, realtimeTick, wsConnected])

  return (
    <motion.div
      className="modal-backdrop cart-backdrop"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      onClick={onClose}
    >
      <motion.aside
        className="cart-drawer bill-drawer livetrack-drawer"
        initial={{ x: 420 }}
        animate={{ x: 0 }}
        exit={{ x: 420 }}
        onClick={e => e.stopPropagation()}
      >
        <div className="cart-heading">
          <div>
            <span className="eyebrow">{t.liveTrack.eyebrow}</span>
            <h2>{t.liveTrack.title}</h2>
            <p className="drawer-subtitle">{t.liveTrack.subtitle}</p>
          </div>
          <div className="drawer-heading-actions">
            <span className={`live-dot ${wsConnected ? '' : 'polling'}`}>
              {wsConnected ? t.liveTrack.liveConnected : t.liveTrack.pollingFallback}
            </span>
            <button type="button" className="modal-close" aria-label="Close LiveTrack" onClick={onClose}>
              <X size={18} />
            </button>
          </div>
        </div>

        {busy && orders.length === 0 ? (
          <div className="staff-empty"><span>Loading orders…</span></div>
        ) : error && orders.length === 0 ? (
          <div className="inline-error-retry">
            <p className="inline-error">{error}</p>
            <button type="button" className="subtle-button" onClick={() => { setBusy(true); void loadOrders(true) }}>Retry</button>
          </div>
        ) : orders.length === 0 ? (
          <div className="empty-state">
            <ClipboardCheck size={34} />
            <h3>{t.liveTrack.noOrdersTitle}</h3>
            <p>{t.liveTrack.noOrdersBody}</p>
          </div>
        ) : (
          <div className="customer-orders-list">
            {orders.map(order => {
              const currentIdx = normaliseStageIndex(order.status)
              const isCancelled = order.status === 'CANCELLED'
              return (
                <div
                  className={`customer-order-card livetrack-card ${highlightOrderId === order.id ? 'highlighted' : ''}`}
                  key={order.id}
                >
                  <div className="customer-order-head">
                    <div>
                      <strong>Order #{order.id}</strong>
                      <small>
                        <Clock3 size={11} /> {formatStageTime(order.created_at)} · Table {order.table_number}
                      </small>
                    </div>
                    <span className={`status-pill ${order.status.toLowerCase()}`}>
                      {t.liveTrack.stages[order.status === 'NEW' ? 'PLACED' : (order.status as LiveTrackStage)] || order.status}
                    </span>
                  </div>

                  {order.customer_note && (
                    <p className="customer-order-note">Note: {order.customer_note}</p>
                  )}

                  {isCancelled ? (
                    <div className="livetrack-cancelled-banner">
                      <span>This order was cancelled{order.cancelled_at ? ` at ${formatStageTime(order.cancelled_at)}` : ''}.</span>
                    </div>
                  ) : (
                    <div className="livetrack-stepper" role="list" aria-label={`Progress for order ${order.id}`}>
                      {LIVETRACK_STAGES.map((stage, idx) => {
                        const reached = currentIdx >= idx
                        const isCurrent = currentIdx === idx
                        const stamp = getStageTimestamp(order, stage)
                        return (
                          <div
                            key={stage}
                            role="listitem"
                            className={`livetrack-step ${reached ? 'reached' : ''} ${isCurrent ? 'current' : ''}`}
                          >
                            <div className="livetrack-node">
                              {stageIcon(stage)}
                            </div>
                            <div className="livetrack-copy">
                              <strong>{t.liveTrack.stages[stage]}</strong>
                              <small>{stamp ? formatStageTime(stamp) : reached ? 'Done' : t.liveTrack.stagePending}</small>
                            </div>
                          </div>
                        )
                      })}
                    </div>
                  )}

                  <div className="customer-order-items">
                    <span className="livetrack-sublabel">{t.liveTrack.dishProgress}</span>
                    {order.items.map(line => (
                      <div className="customer-order-item" key={line.id}>
                        <span>
                          {line.quantity}× {line.item_name}
                          {line.variant_label ? ` (${line.variant_label})` : ''}
                        </span>
                        <span className={`status-pill ${line.status.toLowerCase()}`}>
                          {t.liveTrack.stages[(line.status === 'NEW' ? 'PLACED' : line.status) as LiveTrackStage] || line.status}
                        </span>
                      </div>
                    ))}
                  </div>

                  <div className="customer-order-foot">
                    <span>{t.liveTrack.orderTotal}</span>
                    <strong>{money(order.total_paise)}</strong>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </motion.aside>
    </motion.div>
  )
}
