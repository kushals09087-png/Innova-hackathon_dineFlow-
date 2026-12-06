import { useState } from 'react'
import { motion } from 'framer-motion'
import {
  BellRing, Check, ClipboardList, Clock3, Droplets, HelpCircle,
  Loader2, ReceiptText, Send, Utensils, UtensilsCrossed, X,
} from 'lucide-react'
import type { TranslationDictionary } from '../i18n'
import type { ServiceRequest } from '../types'

export type QuickAssistType =
  | 'CALL_WAITER'
  | 'WATER'
  | 'EXTRA_PLATES'
  | 'CUTLERY'
  | 'BILL'
  | 'ASK_ABOUT_ORDER'
  | 'ASK_ABOUT_FOOD'

const QUICK_OPTIONS: { type: QuickAssistType; icon: typeof Droplets }[] = [
  { type: 'WATER', icon: Droplets },
  { type: 'EXTRA_PLATES', icon: UtensilsCrossed },
  { type: 'CUTLERY', icon: Utensils },
  { type: 'BILL', icon: ReceiptText },
  { type: 'ASK_ABOUT_ORDER', icon: ClipboardList },
  { type: 'ASK_ABOUT_FOOD', icon: HelpCircle },
]

export function QuickAssistDrawer({
  requests,
  wsConnected,
  busy,
  t,
  onSend,
  onClose,
}: {
  requests: ServiceRequest[]
  wsConnected: boolean
  busy: boolean
  t: TranslationDictionary
  onSend: (requestType: QuickAssistType, note: string) => Promise<void>
  onClose: () => void
}) {
  const [note, setNote] = useState('')
  const [sendingType, setSendingType] = useState<QuickAssistType | null>(null)

  const openByType = new Map<string, ServiceRequest>()
  for (const r of requests) {
    if (r.status === 'PENDING' || r.status === 'ACCEPTED' || r.status === 'IN_PROGRESS') {
      openByType.set(r.request_type, r)
    }
  }

  const trigger = async (type: QuickAssistType) => {
    setSendingType(type)
    try {
      await onSend(type, note.trim())
      setNote('')
    } finally {
      setSendingType(null)
    }
  }

  const activeCallWaiter = openByType.get('CALL_WAITER')

  return (
    <motion.div
      className="modal-backdrop cart-backdrop"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      onClick={onClose}
    >
      <motion.aside
        className="cart-drawer quickassist-drawer"
        initial={{ x: 420 }}
        animate={{ x: 0 }}
        exit={{ x: 420 }}
        onClick={e => e.stopPropagation()}
      >
        <div className="cart-heading">
          <div>
            <span className="eyebrow">{t.nav.quickAssist.toUpperCase()}</span>
            <h2>{t.quickAssist.title}</h2>
            <p className="drawer-subtitle">{t.quickAssist.subtitle}</p>
          </div>
          <div className="drawer-heading-actions">
            <span className={`live-dot ${wsConnected ? '' : 'polling'}`}>
              {wsConnected ? 'LIVE' : 'AUTO'}
            </span>
            <button type="button" className="modal-close" aria-label="Close QuickAssist" onClick={onClose}>
              <X size={18} />
            </button>
          </div>
        </div>

        <button
          type="button"
          className={`quickassist-hero-call ${activeCallWaiter ? 'active' : ''}`}
          disabled={busy || sendingType !== null || Boolean(activeCallWaiter)}
          onClick={() => void trigger('CALL_WAITER')}
        >
          <BellRing size={20} />
          <div>
            <strong>{t.quickAssist.actions.CALL_WAITER.label}</strong>
            <small>
              {activeCallWaiter
                ? t.quickAssist.statuses[activeCallWaiter.status as keyof typeof t.quickAssist.statuses] || activeCallWaiter.status
                : t.quickAssist.actions.CALL_WAITER.hint}
            </small>
          </div>
          {sendingType === 'CALL_WAITER' ? <Loader2 size={18} className="spin" /> : activeCallWaiter ? <Check size={18} /> : <Send size={16} />}
        </button>

        <div className="quickassist-note-wrap">
          <input
            type="text"
            value={note}
            onChange={e => setNote(e.target.value)}
            maxLength={500}
            placeholder={t.quickAssist.notePlaceholder}
          />
        </div>

        <div className="quickassist-grid">
          {QUICK_OPTIONS.map(({ type, icon: Icon }) => {
            const openReq = openByType.get(type)
            const copy = t.quickAssist.actions[type]
            const statusText = openReq
              ? (t.quickAssist.statuses[openReq.status as keyof typeof t.quickAssist.statuses] || openReq.status)
              : null
            return (
              <button
                type="button"
                key={type}
                className={`quickassist-action-card ${openReq ? 'is-open' : ''}`}
                disabled={busy || sendingType !== null || Boolean(openReq)}
                onClick={() => void trigger(type)}
              >
                <span className="quickassist-icon"><Icon size={18} /></span>
                <div className="quickassist-copy">
                  <strong>{copy.label}</strong>
                  <small>{statusText || copy.hint}</small>
                </div>
                {sendingType === type && <Loader2 size={15} className="spin" />}
              </button>
            )
          })}
        </div>

        <div className="quickassist-tracker">
          <div className="quickassist-tracker-head">
            <h4>{t.quickAssist.activeRequestsTitle}</h4>
            <span>{requests.length}</span>
          </div>
          {requests.length === 0 ? (
            <p className="quickassist-empty">{t.quickAssist.emptyRequests}</p>
          ) : (
            <div className="quickassist-status-list">
              {requests.slice(0, 8).map(req => {
                const actionMeta = t.quickAssist.actions[req.request_type as QuickAssistType]
                const statusLabel = t.quickAssist.statuses[req.status as keyof typeof t.quickAssist.statuses] || req.status
                return (
                  <div className={`quickassist-status-row status-${req.status.toLowerCase()}`} key={req.id}>
                    <div>
                      <strong>{actionMeta?.label || req.request_type.replace(/_/g, ' ')}</strong>
                      {req.note && <p>{req.note}</p>}
                      <small>
                        <Clock3 size={11} />{' '}
                        {new Date(req.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                        {req.assigned_waiter ? ` · ${req.assigned_waiter}` : ''}
                      </small>
                    </div>
                    <span className={`status-pill ${req.status.toLowerCase()}`}>{statusLabel}</span>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </motion.aside>
    </motion.div>
  )
}
