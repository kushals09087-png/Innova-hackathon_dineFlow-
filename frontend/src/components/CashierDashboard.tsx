import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle, Check, CreditCard, Download, Edit3, Printer,
  ReceiptText, Search, Split, Utensils, X,
} from 'lucide-react'
import { api, computeTaxBreakdownPaise, distributeByWeightsPaise, distributeEqualPaise, money } from '../api'
import type {
  BillableOrder, Invoice, ManagerMenuResponse, MenuAuditLogEntry,
  MenuAvailabilityAlert, StaffMe, TaxConfig,
} from '../types'
import { FoodManagementStudio, MenuAlertsAndAuditPanel, StatCard } from './FoodManagementStudio'
import { useStaffRealtime } from './staffRealtime'

export function CashierDashboard({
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
  const [sectionTab, setSectionTab] = useState<'BILLING' | 'FOOD'>('BILLING')
  const [menu, setMenu] = useState<ManagerMenuResponse>({
    timezone: 'Asia/Kolkata',
    current_time_iso: '',
    active_period: null,
    periods: [],
    categories: [],
    items: [],
  })
  const [includeArchived, setIncludeArchived] = useState(false)
  const [alerts, setAlerts] = useState<MenuAvailabilityAlert[]>([])
  const [auditLogs, setAuditLogs] = useState<MenuAuditLogEntry[]>([])
  const [billableOrders, setBillableOrders] = useState<BillableOrder[]>([])
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [taxInfo, setTaxInfo] = useState<TaxConfig>({
    cgst_rate_bps: 250,
    sgst_rate_bps: 250,
    tax_label: 'Configured GST',
    is_demo: true,
  })
  const [message, setMessage] = useState('')
  const [notice, setNotice] = useState('')

  // Billing search & builder state
  const [orderSearch, setOrderSearch] = useState('')
  const [invoiceSearch, setInvoiceSearch] = useState('')
  const [debouncedOrderSearch, setDebouncedOrderSearch] = useState('')
  const [debouncedInvoiceSearch, setDebouncedInvoiceSearch] = useState('')
  const [invoiceStatusFilter, setInvoiceStatusFilter] = useState<'ALL' | 'PENDING' | 'PARTIAL' | 'PAID'>('ALL')
  const orderTableMapRef = useRef<Record<number, string>>({})
  const [selectedOrderIds, setSelectedOrderIds] = useState<number[]>([])
  const [discountRupees, setDiscountRupees] = useState('')
  const [discountLabel, setDiscountLabel] = useState('')
  const [chargeRupees, setChargeRupees] = useState('')
  const [chargeLabel, setChargeLabel] = useState('')
  const [splitMode, setSplitMode] = useState<'NONE' | 'EQUAL' | 'ITEM' | 'CUSTOM'>('NONE')
  const [splitCount, setSplitCount] = useState(2)
  const [itemOwners, setItemOwners] = useState<Record<number, number>>({})
  const [customRupees, setCustomRupees] = useState<string[]>(['', ''])
  const [payerLabels, setPayerLabels] = useState<string[]>(['Guest 1', 'Guest 2'])
  const [paymentMethod, setPaymentMethod] = useState<'CASH' | 'CARD' | 'UPI' | 'SPLIT' | 'UNPAID'>('CASH')
  const [markPaidNow, setMarkPaidNow] = useState(true)
  const [invoiceNotes, setInvoiceNotes] = useState('')
  const [creatingInvoice, setCreatingInvoice] = useState(false)
  const [activeInvoice, setActiveInvoice] = useState<Invoice | null>(null)

  useEffect(() => {
    const t = window.setTimeout(() => setDebouncedOrderSearch(orderSearch.trim()), 260)
    return () => window.clearTimeout(t)
  }, [orderSearch])

  useEffect(() => {
    const t = window.setTimeout(() => setDebouncedInvoiceSearch(invoiceSearch.trim()), 260)
    return () => window.clearTimeout(t)
  }, [invoiceSearch])

  const load = useCallback(async () => {
    try {
      const [m, reqs, logs, bOrders, invs, taxCfg, currentMe] = await Promise.all([
        api<ManagerMenuResponse>(`/manager/menu?include_archived=${includeArchived}`, {}, true),
        api<MenuAvailabilityAlert[]>('/staff/menu-requests', {}, true),
        api<MenuAuditLogEntry[]>('/manager/menu/audit-logs', {}, true),
        api<BillableOrder[]>(`/billing/orders?q=${encodeURIComponent(debouncedOrderSearch)}`, {}, true),
        api<Invoice[]>(
          `/billing/invoices?q=${encodeURIComponent(debouncedInvoiceSearch)}${invoiceStatusFilter !== 'ALL' ? `&payment_status=${invoiceStatusFilter}` : ''}`,
          {},
          true,
        ),
        api<TaxConfig>('/billing/tax-config', {}, true),
        api<StaffMe>('/staff/me', {}, true),
      ])
      setMenu(m)
      setAlerts(reqs)
      setAuditLogs(logs)
      bOrders.forEach(o => {
        orderTableMapRef.current[o.id] = o.table_number
      })
      setBillableOrders(bOrders)
      setInvoices(invs)
      setActiveInvoice(prev => (prev ? invs.find(i => i.id === prev.id) ?? prev : null))
      setTaxInfo(taxCfg)
      onSyncIdentity?.(currentMe)
    } catch (e) {
      setMessage((e as Error).message)
    }
  }, [includeArchived, debouncedOrderSearch, debouncedInvoiceSearch, invoiceStatusFilter, onSyncIdentity])

  const wsConnected = useStaffRealtime(me.restaurant_id, true, load)

  useEffect(() => {
    void load()
    const pollMs = wsConnected ? 25_000 : 6_000
    const timer = window.setInterval(() => {
      if (typeof document === 'undefined' || document.visibilityState === 'visible') {
        void load()
      }
    }, pollMs)
    return () => window.clearInterval(timer)
  }, [refresh, load, wsConnected])

  const selectedOrders = useMemo(
    () => billableOrders.filter(o => selectedOrderIds.includes(o.id) && !o.is_billed),
    [billableOrders, selectedOrderIds],
  )

  const selectedItems = useMemo(
    () => selectedOrders.flatMap(o => o.items.map(it => ({ ...it, order_id: o.id }))),
    [selectedOrders],
  )

  const subtotalPaise = useMemo(
    () => selectedItems.reduce((sum, line) => sum + line.line_total_paise, 0),
    [selectedItems],
  )

  const discountPaise = Math.max(0, Math.round((Number(discountRupees) || 0) * 100))
  const chargePaise = Math.max(0, Math.round((Number(chargeRupees) || 0) * 100))
  const taxBreakdown = computeTaxBreakdownPaise(
    subtotalPaise,
    discountPaise,
    chargePaise,
    taxInfo.cgst_rate_bps,
    taxInfo.sgst_rate_bps,
    Boolean(taxInfo.tax_inclusive),
  )
  const cgstPreviewPaise = taxBreakdown.cgstPaise
  const sgstPreviewPaise = taxBreakdown.sgstPaise
  const grandTotalPreviewPaise = taxBreakdown.totalPaise

  const toggleOrderSelect = (order: BillableOrder) => {
    if (order.is_billed) return
    setMessage('')
    setSelectedOrderIds(prev => {
      if (prev.includes(order.id)) return prev.filter(id => id !== order.id)
      const firstId = prev[0]
      const currentTable =
        firstId !== undefined
          ? (billableOrders.find(o => o.id === firstId)?.table_number ?? orderTableMapRef.current[firstId])
          : undefined
      if (currentTable && currentTable !== order.table_number) {
        setMessage(`Combined invoices must belong to one table (currently Table ${currentTable}). Clear selection first to switch tables.`)
        return prev
      }
      return [...prev, order.id]
    })
  }

  const syncGuestArrays = (nextCount: number) => {
    const safe = Math.min(30, Math.max(2, nextCount))
    setSplitCount(safe)
    const eq = distributeEqualPaise(grandTotalPreviewPaise, safe)
    setCustomRupees(eq.map(p => (p / 100).toFixed(2)))
    setPayerLabels(prev => Array.from({ length: safe }, (_, i) => prev[i] || `Guest ${i + 1}`))
  }

  const itemSplitPreview = useMemo(() => {
    if (splitMode !== 'ITEM' || selectedItems.length === 0) return []
    const weights = Array.from({ length: splitCount }, () => 0)
    const itemGroups: number[][] = Array.from({ length: splitCount }, () => [])
    selectedItems.forEach((line, idx) => {
      const owner = Math.min(splitCount - 1, Math.max(0, itemOwners[line.id] ?? (idx % splitCount)))
      weights[owner] += line.line_total_paise
      itemGroups[owner].push(line.id)
    })
    const amounts = distributeByWeightsPaise(grandTotalPreviewPaise, weights)
    return amounts.map((amount, idx) => ({
      payer_label: payerLabels[idx] || `Guest ${idx + 1}`,
      amount_paise: amount,
      order_item_ids: itemGroups[idx],
    }))
  }, [splitMode, selectedItems, splitCount, itemOwners, grandTotalPreviewPaise, payerLabels])

  const equalSplitPreview = useMemo(() => {
    if (splitMode !== 'EQUAL') return []
    return distributeEqualPaise(grandTotalPreviewPaise, splitCount).map((amount, idx) => ({
      payer_label: payerLabels[idx] || `Guest ${idx + 1}`,
      amount_paise: amount,
      order_item_ids: [],
    }))
  }, [splitMode, grandTotalPreviewPaise, splitCount, payerLabels])

  const customSplitPaise = customRupees.map(v => Math.max(0, Math.round((Number(v) || 0) * 100)))
  const customSplitDiff = grandTotalPreviewPaise - customSplitPaise.reduce((a, b) => a + b, 0)

  const handleGenerateInvoice = async () => {
    if (selectedOrders.length === 0) {
      setMessage('Select at least one unbilled order to generate an invoice.')
      return
    }
    if (discountPaise > subtotalPaise) {
      setMessage('Discount cannot exceed subtotal.')
      return
    }

    let splitsPayload: { payer_label: string; amount_paise: number; order_item_ids: number[] }[] = []
    if (splitMode === 'EQUAL') {
      splitsPayload = equalSplitPreview
    } else if (splitMode === 'ITEM') {
      splitsPayload = itemSplitPreview
    } else if (splitMode === 'CUSTOM') {
      if (customSplitDiff !== 0) {
        setMessage(`Custom split amounts must equal the final payable total (${money(grandTotalPreviewPaise)}).`)
        return
      }
      splitsPayload = customSplitPaise.map((amt, idx) => ({
        payer_label: payerLabels[idx] || `Guest ${idx + 1}`,
        amount_paise: amt,
        order_item_ids: [],
      }))
    }

    setCreatingInvoice(true)
    setMessage('')
    setNotice('')
    try {
      const created = await api<Invoice>('/billing/invoices', {
        method: 'POST',
        body: JSON.stringify({
          order_ids: selectedOrders.map(o => o.id),
          discount_paise: discountPaise,
          discount_label: discountLabel.trim(),
          additional_charge_paise: chargePaise,
          additional_charge_label: chargeLabel.trim(),
          split_mode: splitMode,
          split_count: splitMode === 'NONE' ? null : splitCount,
          splits: splitsPayload,
          mark_paid: markPaidNow,
          payment_method: markPaidNow ? (splitMode !== 'NONE' ? 'SPLIT' : paymentMethod) : 'UNPAID',
          notes: invoiceNotes.trim(),
        }),
      }, true)
      setActiveInvoice(created)
      setSelectedOrderIds([])
      setDiscountRupees('')
      setDiscountLabel('')
      setChargeRupees('')
      setChargeLabel('')
      setInvoiceNotes('')
      setSplitMode('NONE')
      setNotice(`Generated invoice ${created.invoice_number} for Table ${created.table_number}.`)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    } finally {
      setCreatingInvoice(false)
    }
  }

  const updatePaymentStatus = async (invoiceId: number, paymentStatus: 'PAID' | 'PENDING', method: string, splitId?: number) => {
    setMessage('')
    setNotice('')
    try {
      const updated = await api<Invoice>(`/billing/invoices/${invoiceId}/payment`, {
        method: 'PATCH',
        body: JSON.stringify({
          payment_status: paymentStatus,
          payment_method: method,
          split_id: splitId || null,
        }),
      }, true)
      if (activeInvoice?.id === updated.id) setActiveInvoice(updated)
      setNotice(`Updated payment status for ${updated.invoice_number} (${updated.payment_status}).`)
      await load()
    } catch (e) {
      setMessage((e as Error).message)
    }
  }

  const downloadInvoiceReceipt = (inv: Invoice) => {
    const content = [
      `${inv.restaurant_display_name} (${inv.restaurant_name})`,
      `Powered by DineFlow · Scan • Explore • Order`,
      `==========================================`,
      `Invoice: ${inv.invoice_number} | Table: ${inv.table_number}`,
      `Date: ${new Date(inv.created_at).toLocaleString()}`,
      `Cashier: ${inv.created_by_name} | Status: ${inv.payment_status} (${inv.payment_method})`,
      `Orders: ${inv.order_ids.map(id => `#${id}`).join(', ')}`,
      `------------------------------------------`,
      ...inv.items.map(it => `${it.quantity}x ${it.item_name}${it.variant_label ? ` (${it.variant_label})` : ''} @ ${money(it.unit_price_paise)} = ${money(it.line_total_paise)}`),
      `------------------------------------------`,
      `Subtotal: ${money(inv.subtotal_paise)}`,
      inv.discount_paise > 0 ? `Discount (${inv.discount_label || 'Applied'}): -${money(inv.discount_paise)}` : '',
      inv.additional_charge_paise > 0 ? `Charges (${inv.additional_charge_label || 'Service'}): ${money(inv.additional_charge_paise)}` : '',
      `CGST (${(inv.cgst_rate_bps / 100).toFixed(2)}%${inv.tax_inclusive ? ', incl.' : ''}): ${money(inv.cgst_paise)}`,
      `SGST (${(inv.sgst_rate_bps / 100).toFixed(2)}%${inv.tax_inclusive ? ', incl.' : ''}): ${money(inv.sgst_paise)}`,
      `GRAND TOTAL: ${money(inv.total_paise)}`,
      inv.splits.length > 0 ? `\nSplit Breakdown (${inv.split_mode}):` : '',
      ...inv.splits.map(s => ` - ${s.payer_label}: ${money(s.amount_paise)} [${s.payment_status}]`),
    ].filter(Boolean).join('\n')

    const blob = new Blob([content], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${inv.invoice_number}-table-${inv.table_number}.txt`
    a.click()
    URL.revokeObjectURL(url)
  }

  const pendingAlerts = alerts.filter(a => a.status === 'PENDING').length
  const unbilledCount = billableOrders.filter(o => !o.is_billed).length
  const paidInvoicesCount = invoices.filter(i => i.payment_status === 'PAID').length
  const availableCount = menu.items.filter(i => i.availability_status === 'AVAILABLE' && !i.is_archived).length

  return (
    <main className="staff-content">
      <div className="staff-page-heading">
        <div>
          <span className="eyebrow">CASHIER WORKSPACE · {(me.restaurant_display_name || me.restaurant_name || 'DINEFLOW').toUpperCase()}</span>
          <h1>Billing & Food Desk.</h1>
          <p>
            Active menu window: <strong>{menu.active_period ? `${menu.active_period.label} (${menu.active_period.start_time}–${menu.active_period.end_time})` : 'Outside dining hours'}</strong> · {menu.timezone}
          </p>
        </div>
        <div className="manager-head-actions">
          <span className={`live-dot ${wsConnected ? '' : 'polling'}`}>{wsConnected ? 'LIVE' : 'POLLING'}</span>
          <button type="button" className="subtle-button" onClick={onRefresh}>Refresh</button>
        </div>
      </div>

      <div className="cashier-primary-nav">
        <button
          type="button"
          className={sectionTab === 'BILLING' ? 'active' : ''}
          onClick={() => setSectionTab('BILLING')}
        >
          <ReceiptText size={16} /> BILLING ({unbilledCount} unbilled)
        </button>
        <button
          type="button"
          className={sectionTab === 'FOOD' ? 'active' : ''}
          onClick={() => setSectionTab('FOOD')}
        >
          <Utensils size={16} /> FOOD MANAGEMENT {pendingAlerts > 0 && <span className="pending-count-pill">{pendingAlerts}</span>}
        </button>
      </div>

      {message && <div className="staff-message">{message}</div>}
      {notice && <div className="order-confirmation"><Check size={16} />{notice}<button type="button" aria-label="Dismiss notice" onClick={() => setNotice('')}><X size={14} /></button></div>}
      {pendingAlerts > 0 && sectionTab !== 'FOOD' && (
        <div className="kitchen-alert-persistent-banner" role="alert">
          <div>
            <AlertTriangle size={18} />
            <div>
              <strong>FOOD AVAILABILITY ALERT ({pendingAlerts} pending)</strong>
              <span>
                {alerts.filter(a => a.status === 'PENDING').slice(0, 2).map(a =>
                  `${a.item_name} · ${a.kitchen_section} (${a.requested_by_name}): ${a.reason}`
                ).join(' | ')}
              </span>
            </div>
          </div>
          <button type="button" className="approve-alert-btn" onClick={() => setSectionTab('FOOD')}>
            Open Food Alerts
          </button>
        </div>
      )}

      <div className="stats-row">
        <StatCard icon={<ReceiptText />} label="Unbilled orders" value={unbilledCount} tone="blue" />
        <StatCard icon={<CreditCard />} label="Settled invoices" value={paidInvoicesCount} tone="green" />
        <StatCard icon={<AlertTriangle />} label="Kitchen stock alerts" value={pendingAlerts} tone="red" />
        <StatCard icon={<Edit3 />} label="Available food items" value={availableCount} tone="gold" />
      </div>

      {sectionTab === 'BILLING' && (
        <>
          <div className="staff-two-col cashier-billing-grid">
            <section className="staff-panel">
              <div className="panel-heading manager-menu-header">
                <div>
                  <span className="eyebrow">STEP 1 · SELECT ORDERS</span>
                  <h2>Active restaurant orders</h2>
                </div>
                <div className="menu-search manager-menu-search">
                  <Search size={15} />
                  <input
                    value={orderSearch}
                    onChange={e => setOrderSearch(e.target.value)}
                    placeholder="Search table # or order #…"
                  />
                </div>
              </div>

              {billableOrders.length === 0 ? (
                <div className="staff-empty"><ReceiptText size={24} /><strong>No matching active orders</strong><span>Customer orders appear here ready for billing.</span></div>
              ) : (
                <div className="order-list cashier-orders-scroll">
                  {billableOrders.map(order => {
                    const isSelected = selectedOrderIds.includes(order.id)
                    return (
                      <div
                        className={`order-row cashier-order-card ${isSelected ? 'selected' : ''} ${order.is_billed ? 'already-billed' : ''}`}
                        key={order.id}
                      >
                        <div className="manager-order-info">
                          <strong>
                            Table {order.table_number} <small>Order #{order.id} · {money(order.total_paise)}</small>
                          </strong>
                          <span>{order.items.map(i => `${i.quantity}× ${i.item_name}`).join(', ')}</span>
                          <small>{new Date(order.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} · {order.status}</small>
                        </div>
                        <div className="order-row-actions">
                          {order.is_billed ? (
                            <button
                              type="button"
                              className="subtle-button"
                              onClick={() => {
                                const found = invoices.find(i => i.id === order.invoice_id)
                                if (found) setActiveInvoice(found)
                              }}
                            >
                              {order.invoice_number} ({order.invoice_payment_status})
                            </button>
                          ) : (
                            <button
                              type="button"
                              className={isSelected ? 'primary-button' : 'subtle-button'}
                              onClick={() => toggleOrderSelect(order)}
                            >
                              {isSelected ? <><Check size={14} /> Selected</> : 'Select for bill'}
                            </button>
                          )}
                        </div>
                      </div>
                    )
                  })}
                </div>
              )}
            </section>

            <section className="staff-panel">
              <div className="panel-heading">
                <div>
                  <span className="eyebrow">STEP 2 · GENERATE ITEMIZED INVOICE</span>
                  <h2>Bill builder & settlement</h2>
                </div>
                {selectedOrders.length > 0 && (
                  <span className="staff-role-pill">Table {selectedOrders[0].table_number} · {selectedOrders.length} order(s)</span>
                )}
              </div>

              {selectedOrders.length === 0 ? (
                <div className="staff-empty"><CreditCard size={24} /><strong>Select an unbilled order</strong><span>Select one or more orders from the same table to generate an itemized digital bill.</span></div>
              ) : (
                <div className="cashier-bill-builder">
                  <div className="bill-lines">
                    {selectedItems.map(line => (
                      <div className="bill-line" key={line.id}>
                        <div><strong>{line.item_name}{line.variant_label ? ` (${line.variant_label})` : ''}</strong><small>Order #{line.order_id} · {line.quantity} × {money(line.unit_price_paise)}</small></div>
                        <b>{money(line.line_total_paise)}</b>
                      </div>
                    ))}
                  </div>

                  <div className="editor-grid" style={{ marginTop: 12 }}>
                    <label className="editor-field">Discount (₹)
                      <input type="number" min="0" step="0.01" value={discountRupees} onChange={e => setDiscountRupees(e.target.value)} placeholder="0.00" />
                    </label>
                    <label className="editor-field">Discount reason
                      <input value={discountLabel} onChange={e => setDiscountLabel(e.target.value)} placeholder="e.g. Loyalty / Campus promo" />
                    </label>
                    <label className="editor-field">Additional charge (₹)
                      <input type="number" min="0" step="0.01" value={chargeRupees} onChange={e => setChargeRupees(e.target.value)} placeholder="0.00" />
                    </label>
                    <label className="editor-field">Charge description
                      <input value={chargeLabel} onChange={e => setChargeLabel(e.target.value)} placeholder="e.g. Packing / Banquet fee" />
                    </label>
                  </div>

                  <div className="bill-totals">
                    <div><span>Subtotal</span><strong>{money(subtotalPaise)}</strong></div>
                    {discountPaise > 0 && <div><span>Discount</span><strong>-{money(discountPaise)}</strong></div>}
                    {chargePaise > 0 && <div><span>Additional charge</span><strong>{money(chargePaise)}</strong></div>}
                    <div><span>CGST ({(taxInfo.cgst_rate_bps / 100).toFixed(2)}%{taxInfo.tax_inclusive ? ' incl.' : ''})</span><strong>{money(cgstPreviewPaise)}</strong></div>
                    <div><span>SGST ({(taxInfo.sgst_rate_bps / 100).toFixed(2)}%{taxInfo.tax_inclusive ? ' incl.' : ''})</span><strong>{money(sgstPreviewPaise)}</strong></div>
                    <div className="bill-grand-total"><span>Final payable total</span><strong>{money(grandTotalPreviewPaise)}</strong></div>
                  </div>

                  <div className="split-config-block">
                    <div className="split-panel">
                      <div><span className="eyebrow">OPTIONAL BILL SPLITTING</span><h3>Split settlement</h3></div>
                      {splitMode !== 'NONE' && (
                        <label>Payers <input type="number" min={2} max={30} value={splitCount} onChange={e => syncGuestArrays(Number(e.target.value) || 2)} /></label>
                      )}
                    </div>
                    <div className="split-mode-tabs">
                      {(['NONE', 'EQUAL', 'ITEM', 'CUSTOM'] as const).map(mode => (
                        <button
                          type="button"
                          key={mode}
                          className={splitMode === mode ? 'active' : ''}
                          onClick={() => {
                            setSplitMode(mode)
                            if (mode !== 'NONE') {
                              syncGuestArrays(splitCount)
                              setPaymentMethod('SPLIT')
                            } else if (paymentMethod === 'SPLIT') {
                              setPaymentMethod('CASH')
                            }
                          }}
                        >
                          {mode === 'NONE' ? 'Full Bill' : mode === 'EQUAL' ? 'Equal Split' : mode === 'ITEM' ? 'Item Split' : 'Custom Split'}
                        </button>
                      ))}
                    </div>

                    {splitMode === 'EQUAL' && (
                      <div className="split-shares">
                        {equalSplitPreview.map((s, idx) => <div key={idx}><span>{s.payer_label}</span><strong>{money(s.amount_paise)}</strong></div>)}
                      </div>
                    )}

                    {splitMode === 'ITEM' && (
                      <div className="split-item-box">
                        {selectedItems.map((line, idx) => (
                          <div className="split-item-assign-row" key={line.id}>
                            <span>{line.quantity}× {line.item_name} ({money(line.line_total_paise)})</span>
                            <select
                              value={Math.min(splitCount - 1, Math.max(0, itemOwners[line.id] ?? (idx % splitCount)))}
                              onChange={e => setItemOwners(prev => ({ ...prev, [line.id]: Number(e.target.value) }))}
                            >
                              {Array.from({ length: splitCount }, (_, pIdx) => (
                                <option key={pIdx} value={pIdx}>{payerLabels[pIdx] || `Guest ${pIdx + 1}`}</option>
                              ))}
                            </select>
                          </div>
                        ))}
                        <div className="split-shares">
                          {itemSplitPreview.map((s, idx) => <div key={idx}><span>{s.payer_label}</span><strong>{money(s.amount_paise)}</strong></div>)}
                        </div>
                      </div>
                    )}

                    {splitMode === 'CUSTOM' && (
                      <div className="split-custom-box">
                        {customRupees.map((val, idx) => (
                          <div key={idx} className="split-custom-cashier-row">
                            <input
                              value={payerLabels[idx] || `Guest ${idx + 1}`}
                              onChange={e => {
                                const next = [...payerLabels]
                                next[idx] = e.target.value
                                setPayerLabels(next)
                              }}
                              placeholder={`Guest ${idx + 1}`}
                            />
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
                          </div>
                        ))}
                        <div className={`split-diff-banner ${customSplitDiff === 0 ? 'balanced' : 'unbalanced'}`}>
                          {customSplitDiff === 0 ? 'Balanced cleanly to invoice total' : `Difference: ${money(Math.abs(customSplitDiff))}`}
                        </div>
                      </div>
                    )}
                  </div>

                  <div className="editor-grid">
                    <label className="editor-field">Payment method
                      <select
                        value={paymentMethod}
                        onChange={e => {
                          const next = e.target.value as 'CASH' | 'CARD' | 'UPI' | 'SPLIT' | 'UNPAID'
                          setPaymentMethod(next)
                          if (next === 'SPLIT' && splitMode === 'NONE') {
                            setSplitMode('EQUAL')
                            syncGuestArrays(splitCount)
                          }
                        }}
                      >
                        <option value="CASH">Cash</option>
                        <option value="UPI">UPI</option>
                        <option value="CARD">Card</option>
                        <option value="SPLIT">Split Settlement</option>
                      </select>
                    </label>
                    <label className="editor-field">Notes (optional)
                      <input value={invoiceNotes} onChange={e => setInvoiceNotes(e.target.value)} placeholder="Customer GSTIN / table note" />
                    </label>
                  </div>
                  <div className="editor-checks">
                    <label>
                      <input type="checkbox" checked={markPaidNow} onChange={e => setMarkPaidNow(e.target.checked)} />
                      Mark invoice as PAID immediately upon generation
                    </label>
                  </div>

                  <button type="button" className="primary-button full-button" disabled={creatingInvoice} onClick={() => void handleGenerateInvoice()}>
                    {creatingInvoice ? 'Generating invoice…' : `Generate Digital Invoice (${money(grandTotalPreviewPaise)})`}
                  </button>
                </div>
              )}
            </section>
          </div>

          {activeInvoice && (
            <section className="staff-panel printable-invoice-panel">
              <div className="panel-heading manager-menu-header">
                <div>
                  <span className="eyebrow">DIGITAL INVOICE · {(activeInvoice.restaurant_display_name || activeInvoice.restaurant_name).toUpperCase()}</span>
                  <h2>{activeInvoice.invoice_number} — Table {activeInvoice.table_number}</h2>
                </div>
                <div className="manager-menu-actions">
                  <button type="button" className="subtle-button" onClick={() => downloadInvoiceReceipt(activeInvoice)}>
                    <Download size={14} /> Download
                  </button>
                  <button type="button" className="subtle-button" onClick={() => window.print()}>
                    <Printer size={14} /> Print
                  </button>
                  {activeInvoice.payment_status !== 'PAID' ? (
                    <button type="button" className="primary-button" onClick={() => void updatePaymentStatus(activeInvoice.id, 'PAID', 'CASH')}>
                      <Check size={14} /> Mark PAID
                    </button>
                  ) : (
                    <button type="button" className="subtle-button" onClick={() => void updatePaymentStatus(activeInvoice.id, 'PENDING', 'UNPAID')}>
                      Mark Pending
                    </button>
                  )}
                  <button type="button" className="modal-close" aria-label="Close invoice" onClick={() => setActiveInvoice(null)}><X size={16} /></button>
                </div>
              </div>

              <div className="invoice-snapshot-grid">
                <div>
                  <p className="muted-label">
                    Issued by <strong>{activeInvoice.created_by_name}</strong> · {new Date(activeInvoice.created_at).toLocaleString()} · Status: <strong>{activeInvoice.payment_status}</strong> ({activeInvoice.payment_method})
                  </p>
                  <div className="bill-lines">
                    {activeInvoice.items.map(it => (
                      <div className="bill-line" key={it.id}>
                        <div><strong>{it.item_name}{it.variant_label ? ` (${it.variant_label})` : ''}</strong><small>{it.quantity} × {money(it.unit_price_paise)} (Order #{it.order_id})</small></div>
                        <b>{money(it.line_total_paise)}</b>
                      </div>
                    ))}
                  </div>
                </div>
                <div className="bill-totals">
                  <div><span>Subtotal</span><strong>{money(activeInvoice.subtotal_paise)}</strong></div>
                  {activeInvoice.discount_paise > 0 && <div><span>Discount {activeInvoice.discount_label ? `(${activeInvoice.discount_label})` : ''}</span><strong>-{money(activeInvoice.discount_paise)}</strong></div>}
                  {activeInvoice.additional_charge_paise > 0 && <div><span>Charges {activeInvoice.additional_charge_label ? `(${activeInvoice.additional_charge_label})` : ''}</span><strong>{money(activeInvoice.additional_charge_paise)}</strong></div>}
                  <div><span>CGST ({(activeInvoice.cgst_rate_bps / 100).toFixed(2)}%)</span><strong>{money(activeInvoice.cgst_paise)}</strong></div>
                  <div><span>SGST ({(activeInvoice.sgst_rate_bps / 100).toFixed(2)}%)</span><strong>{money(activeInvoice.sgst_paise)}</strong></div>
                  <div className="bill-grand-total"><span>Total Payable</span><strong>{money(activeInvoice.total_paise)}</strong></div>
                </div>
              </div>

              {activeInvoice.splits.length > 0 && (
                <div className="invoice-splits-settlement">
                  <h3><Split size={15} /> Split-bill settlement ({activeInvoice.split_mode})</h3>
                  <div className="split-settlement-grid">
                    {activeInvoice.splits.map(sp => (
                      <div className="split-settlement-card" key={sp.id}>
                        <div>
                          <strong>{sp.payer_label}</strong>
                          <span>{money(sp.amount_paise)} · {sp.payment_status}</span>
                        </div>
                        {sp.payment_status === 'PENDING' ? (
                          <button type="button" className="approve-alert-btn" onClick={() => void updatePaymentStatus(activeInvoice.id, 'PAID', 'UPI', sp.id)}>
                            Mark Paid
                          </button>
                        ) : (
                          <button type="button" className="subtle-button" onClick={() => void updatePaymentStatus(activeInvoice.id, 'PENDING', 'UNPAID', sp.id)}>
                            Undo
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </section>
          )}

          <section className="staff-panel" style={{ marginTop: 20 }}>
            <div className="panel-heading manager-menu-header">
              <div>
                <span className="eyebrow">BILLING HISTORY</span>
                <h2>Generated invoices</h2>
              </div>
              <div className="manager-menu-actions">
                <div className="menu-search manager-menu-search">
                  <Search size={15} />
                  <input value={invoiceSearch} onChange={e => setInvoiceSearch(e.target.value)} placeholder="Search invoice #, table # or order #…" />
                </div>
                <select
                  className="period-filter-select"
                  value={invoiceStatusFilter}
                  onChange={e => setInvoiceStatusFilter(e.target.value as 'ALL' | 'PENDING' | 'PARTIAL' | 'PAID')}
                >
                  <option value="ALL">All statuses</option>
                  <option value="PAID">Paid</option>
                  <option value="PARTIAL">Partial</option>
                  <option value="PENDING">Pending</option>
                </select>
              </div>
            </div>

            {invoices.length === 0 ? (
              <div className="staff-empty"><ReceiptText size={24} /><strong>No generated invoices yet</strong><span>Finalized table bills appear here for reprinting and audit tracking.</span></div>
            ) : (
              <div className="order-list">
                {invoices.map(inv => (
                  <div className="order-row manager-order-row" key={inv.id}>
                    <div className="manager-order-info">
                      <strong>{inv.invoice_number} · Table {inv.table_number} <small>{money(inv.total_paise)}</small></strong>
                      <span>{inv.restaurant_display_name} · Orders: {inv.order_ids.map(id => `#${id}`).join(', ')} · {new Date(inv.created_at).toLocaleString()}</span>
                    </div>
                    <div className="order-row-actions">
                      <span className={`status-pill ${inv.payment_status.toLowerCase()}`}>{inv.payment_status}</span>
                      <button type="button" className="subtle-button" onClick={() => setActiveInvoice(inv)}>View / Reprint</button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}

      {sectionTab === 'FOOD' && (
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
    </main>
  )
}
