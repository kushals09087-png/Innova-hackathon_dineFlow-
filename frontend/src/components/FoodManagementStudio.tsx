import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { AlertTriangle, Award, Check, Edit3, Eye, History, ImagePlus, Plus, RotateCcw, Search, Trash2, Utensils, X } from 'lucide-react'
import { api, money, uploadFormData } from '../api'
import type {
  ManagerMenuItem,
  ManagerMenuResponse,
  MealPeriodKey,
  MenuAuditLogEntry,
  MenuAvailabilityAlert,
  MenuAvailabilityStatus,
  MenuFoodType,
  MenuResponse,
} from '../types'
import { FoodVisual } from './BrandMark'
import { MEAL_PERIOD_OPTIONS } from './staffRealtime'

export function StatCard({ icon, label, value, tone }: { icon: ReactNode; label: string; value: number | string; tone: string }) {
  return <div className="stat-card"><div className={`stat-icon ${tone}`}>{icon}</div><span>{label}</span><strong>{value}</strong></div>
}

export function MenuAlertsAndAuditPanel({
  alerts,
  auditLogs,
  onReviewed,
  onError,
}: {
  alerts: MenuAvailabilityAlert[]
  auditLogs: MenuAuditLogEntry[]
  onReviewed: (msg: string) => Promise<void>
  onError: (msg: string) => void
}) {
  const [busyAlertId, setBusyAlertId] = useState<number | null>(null)
  const [decisionNotes, setDecisionNotes] = useState<Record<number, string>>({})
  const [showAudit, setShowAudit] = useState(false)

  const pendingAlerts = alerts.filter(a => a.status === 'PENDING')
  const resolvedAlerts = alerts.filter(a => a.status !== 'PENDING')

  const reviewAlert = async (alert: MenuAvailabilityAlert, decision: 'APPROVE' | 'REJECT') => {
    setBusyAlertId(alert.id)
    onError('')
    try {
      await api(`/staff/menu-requests/${alert.id}/review`, {
        method: 'POST',
        body: JSON.stringify({ decision, review_note: (decisionNotes[alert.id] || '').trim() }),
      }, true)
      await onReviewed(
        decision === 'APPROVE'
          ? `Approved ${alert.request_type === 'REQUEST_REMOVAL' ? 'removal' : 'unavailability'} for ${alert.item_name}.`
          : `Rejected alert for ${alert.item_name}.`,
      )
    } catch (e) {
      onError((e as Error).message)
    } finally {
      setBusyAlertId(null)
    }
  }

  return (
    <section className="staff-panel menu-alerts-panel">
      <div className="panel-heading manager-menu-header">
        <div>
          <span className="eyebrow">KITCHEN STOCK NOTIFICATIONS</span>
          <h2>FOOD AVAILABILITY ALERT {pendingAlerts.length > 0 && <span className="pending-count-pill">{pendingAlerts.length} Pending</span>}</h2>
        </div>
        <button type="button" className="subtle-button" onClick={() => setShowAudit(prev => !prev)}>
          <History size={14} /> {showAudit ? 'Hide audit log' : `Audit log (${auditLogs.length})`}
        </button>
      </div>

      {pendingAlerts.length === 0 ? (
        <div className="staff-empty compact-empty">
          <Check size={20} />
          <strong>All caught up</strong>
          <span>No pending kitchen unavailability or removal alerts.</span>
        </div>
      ) : (
        <div className="alert-cards-grid">
          {pendingAlerts.map(alert => (
            <article className="availability-alert-card" key={alert.id}>
              <div className="alert-card-head">
                <span className="alert-badge-title"><AlertTriangle size={14} /> FOOD AVAILABILITY ALERT</span>
                <span className={`diet-pill ${alert.kitchen_section === 'NON_VEG' ? 'non_veg' : 'veg'}`}>{alert.kitchen_section} SECTION</span>
              </div>
              <div className="alert-card-details">
                <div><span>Food:</span> <strong>{alert.item_name}</strong></div>
                <div><span>Requested by:</span> <strong>{alert.requested_by_name}</strong></div>
                <div><span>Action:</span> <strong>{alert.request_type === 'MARK_UNAVAILABLE' ? 'Temporarily Unavailable' : 'Request Menu Removal'}</strong></div>
                <div><span>Reason:</span> <strong>{alert.reason}</strong></div>
                {alert.note && <div><span>Note:</span> <em>{alert.note}</em></div>}
              </div>
              <input
                type="text"
                className="alert-decision-note-input"
                placeholder="Optional decision note (saved in audit log)..."
                maxLength={500}
                value={decisionNotes[alert.id] || ''}
                onChange={e => setDecisionNotes(prev => ({ ...prev, [alert.id]: e.target.value }))}
              />
              <div className="alert-card-actions">
                <button
                  type="button"
                  className="approve-alert-btn"
                  disabled={busyAlertId === alert.id}
                  onClick={() => void reviewAlert(alert, 'APPROVE')}
                >
                  <Check size={14} /> APPROVE
                </button>
                <button
                  type="button"
                  className="reject-alert-btn"
                  disabled={busyAlertId === alert.id}
                  onClick={() => void reviewAlert(alert, 'REJECT')}
                >
                  <X size={14} /> REJECT
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      {resolvedAlerts.length > 0 && (
        <div className="resolved-alerts-strip">
          {resolvedAlerts.slice(0, 4).map(a => (
            <div key={a.id} className="resolved-alert-chip">
              <span>{a.item_name} ({a.reason})</span>
              <strong className={a.status.toLowerCase()}>{a.status}{a.reviewed_by_name ? ` by ${a.reviewed_by_name}` : ''}</strong>
            </div>
          ))}
        </div>
      )}

      {showAudit && (
        <div className="audit-log-box">
          <h3>Recent operations audit trail</h3>
          {auditLogs.length === 0 ? (
            <p className="review-empty">No audit records yet.</p>
          ) : (
            <div className="audit-log-list">
              {auditLogs.slice(0, 25).map(log => (
                <div className="audit-log-row" key={log.id}>
                  <div>
                    <strong>{log.item_name} <small className="audit-entity-tag">{log.entity_type || 'MENU'}</small></strong>
                    <span>{log.action.replace(/_/g, ' ')} · {log.details}</span>
                  </div>
                  <div className="audit-log-meta">
                    <strong>{log.actor_name} ({log.actor_role})</strong>
                    <small>{new Date(log.created_at).toLocaleString()}</small>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  )
}

export function FoodManagementStudio({
  menu,
  includeArchived,
  onToggleArchived,
  onReload,
  onNotice,
  onError,
}: {
  menu: ManagerMenuResponse
  includeArchived: boolean
  onToggleArchived: (next: boolean) => void
  onReload: () => Promise<void>
  onNotice: (msg: string) => void
  onError: (msg: string) => void
}) {
  const [previewPeriod, setPreviewPeriod] = useState<MealPeriodKey | null>(null)
  const [previewFoodType, setPreviewFoodType] = useState<'ALL' | 'VEG' | 'NON_VEG'>('ALL')
  const [previewData, setPreviewData] = useState<MenuResponse | null>(null)
  const [menuSearch, setMenuSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState<'ALL' | MenuAvailabilityStatus | 'MISSING_PHOTO' | 'NEEDS_REVIEW'>('ALL')
  const [periodFilter, setPeriodFilter] = useState<'ALL' | MealPeriodKey | 'ALL_DAY'>('ALL')
  const [categoryFilter, setCategoryFilter] = useState<number | 'ALL'>('ALL')
  const [dietFilter, setDietFilter] = useState<'ALL' | MenuFoodType>('ALL')
  const [showAddCategory, setShowAddCategory] = useState(false)
  const [newCategoryName, setNewCategoryName] = useState('')
  const [newCategoryType, setNewCategoryType] = useState<'VEG' | 'NON_VEG' | 'BOTH'>('BOTH')
  const [editorItem, setEditorItem] = useState<ManagerMenuItem | 'new' | null>(null)

  const loadPreview = useCallback(async (period: MealPeriodKey, food: 'ALL' | 'VEG' | 'NON_VEG') => {
    onError('')
    try {
      const qs = food === 'ALL' ? `period=${period}` : `period=${period}&food_type=${food}`
      setPreviewData(await api<MenuResponse>(`/manager/menu/preview?${qs}`, {}, true))
      setPreviewPeriod(period)
    } catch (e) {
      onError((e as Error).message)
    }
  }, [onError])

  const categoryNameMap = useMemo(() => {
    const map: Record<number, string> = {}
    for (const c of menu.categories) map[c.id] = c.name
    return map
  }, [menu.categories])

  const statusCounts = useMemo(() => {
    const counts = { ALL: menu.items.length, AVAILABLE: 0, OUT_OF_STOCK: 0, DRAFT: 0, INACTIVE: 0, MISSING_PHOTO: 0, NEEDS_REVIEW: 0 }
    for (const item of menu.items) {
      counts[item.availability_status] += 1
      if (!item.image_url) counts.MISSING_PHOTO += 1
      if ((item.info_audit_status && item.info_audit_status !== 'COMPLETE') || !item.ingredients_verified) {
        counts.NEEDS_REVIEW += 1
      }
    }
    return counts
  }, [menu.items])

  const filteredMenuItems = useMemo(() => {
    const q = menuSearch.trim().toLowerCase()
    return menu.items.filter(item => {
      if (statusFilter === 'MISSING_PHOTO' && item.image_url) return false
      if (statusFilter === 'NEEDS_REVIEW' && !(item.info_audit_status && item.info_audit_status !== 'COMPLETE') && item.ingredients_verified) return false
      if (statusFilter !== 'ALL' && statusFilter !== 'MISSING_PHOTO' && statusFilter !== 'NEEDS_REVIEW' && item.availability_status !== statusFilter) return false
      if (categoryFilter !== 'ALL' && item.category_id !== categoryFilter) return false
      if (dietFilter !== 'ALL' && item.food_type !== dietFilter) return false
      if (periodFilter === 'ALL_DAY' && !item.is_all_day) return false
      if (periodFilter !== 'ALL' && periodFilter !== 'ALL_DAY' && !item.meal_periods.includes(periodFilter) && !item.is_all_day) {
        return false
      }
      if (!q) return true
      return (
        item.name.toLowerCase().includes(q)
        || item.food_type.toLowerCase().includes(q)
        || (categoryNameMap[item.category_id] || '').toLowerCase().includes(q)
      )
    })
  }, [menu.items, menuSearch, statusFilter, categoryFilter, dietFilter, periodFilter, categoryNameMap])

  const setItemStockStatus = async (item: ManagerMenuItem, nextStatus: MenuAvailabilityStatus) => {
    onError('')
    onNotice('')
    try {
      await api(`/manager/menu/items/${item.id}/availability`, {
        method: 'PATCH',
        body: JSON.stringify({ availability_status: nextStatus }),
      }, true)
      onNotice(
        nextStatus === 'OUT_OF_STOCK'
          ? `${item.name} marked temporarily unavailable.`
          : nextStatus === 'INACTIVE'
            ? `${item.name} temporarily hidden from menu.`
            : `${item.name} restored as Available.`,
      )
      await onReload()
      if (previewPeriod) void loadPreview(previewPeriod, previewFoodType)
    } catch (e) {
      onError((e as Error).message)
    }
  }

  const restoreArchivedItem = async (item: ManagerMenuItem) => {
    onError('')
    onNotice('')
    try {
      await api(`/manager/menu/items/${item.id}/restore`, { method: 'POST' }, true)
      onNotice(`${item.name} restored to the active catalogue.`)
      await onReload()
      if (previewPeriod) void loadPreview(previewPeriod, previewFoodType)
    } catch (e) {
      onError((e as Error).message)
    }
  }

  const removeMenuItem = async (item: ManagerMenuItem) => {
    if (!window.confirm(`Remove "${item.name}" from active customer menus? Past orders and invoices remain preserved.`)) return
    onError('')
    onNotice('')
    try {
      await api(`/manager/menu/items/${item.id}`, { method: 'DELETE' }, true)
      onNotice(`${item.name} removed from the active menu (historical records preserved).`)
      await onReload()
      if (previewPeriod) void loadPreview(previewPeriod, previewFoodType)
    } catch (e) {
      onError((e as Error).message)
    }
  }

  const createCategory = async () => {
    onError('')
    onNotice('')
    try {
      await api('/manager/menu/categories', {
        method: 'POST',
        body: JSON.stringify({ name: newCategoryName.trim(), food_type: newCategoryType, display_order: menu.categories.length + 1 }),
      }, true)
      setNewCategoryName('')
      setShowAddCategory(false)
      onNotice('Category added.')
      await onReload()
    } catch (e) {
      onError((e as Error).message)
    }
  }

  return (
    <>
      <section className="staff-panel manager-menu-studio">
        <div className="panel-heading manager-menu-header">
          <div>
            <span className="eyebrow">FOOD MANAGEMENT</span>
            <h2>Menu items, pricing & availability</h2>
          </div>
          <div className="manager-menu-actions">
            <div className="menu-search manager-menu-search">
              <Search size={15} />
              <input value={menuSearch} onChange={e => setMenuSearch(e.target.value)} placeholder="Search dishes or categories…" />
            </div>
            <label className="archived-toggle-chip">
              <input
                type="checkbox"
                checked={includeArchived}
                onChange={e => onToggleArchived(e.target.checked)}
              />
              Show deleted
            </label>
            <button type="button" className="subtle-button" onClick={() => setShowAddCategory(prev => !prev)}>
              <Plus size={14} /> Category
            </button>
            <button type="button" className="primary-button manager-add-dish-btn" onClick={() => setEditorItem('new')}>
              <Plus size={15} /> Add Food Item
            </button>
          </div>
        </div>

        <div className="manager-filter-bar">
          <div className="status-filter-pills">
            {([
              ['ALL', `All (${statusCounts.ALL})`],
              ['DRAFT', `Drafts / Verify (${statusCounts.DRAFT})`],
              ['AVAILABLE', `Available (${statusCounts.AVAILABLE})`],
              ['OUT_OF_STOCK', `Unavailable (${statusCounts.OUT_OF_STOCK})`],
              ['INACTIVE', `Hidden (${statusCounts.INACTIVE})`],
              ['MISSING_PHOTO', `Photo Needed (${statusCounts.MISSING_PHOTO})`],
              ['NEEDS_REVIEW', `Info Review (${statusCounts.NEEDS_REVIEW})`],
            ] as const).map(([key, label]) => (
              <button
                type="button"
                key={key}
                className={statusFilter === key ? 'active' : ''}
                onClick={() => setStatusFilter(key)}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="filter-selects-group">
            <select
              className="period-filter-select"
              aria-label="Filter by category"
              value={categoryFilter}
              onChange={e => setCategoryFilter(e.target.value === 'ALL' ? 'ALL' : Number(e.target.value))}
            >
              <option value="ALL">All categories</option>
              {menu.categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            <select
              className="period-filter-select"
              aria-label="Filter by dietary type"
              value={dietFilter}
              onChange={e => setDietFilter(e.target.value as 'ALL' | MenuFoodType)}
            >
              <option value="ALL">All VEG & NON-VEG</option>
              <option value="VEG">VEG only</option>
              <option value="NON_VEG">NON-VEG only</option>
              <option value="UNVERIFIED">Unverified</option>
            </select>
            <select
              className="period-filter-select"
              aria-label="Filter by dining period"
              value={periodFilter}
              onChange={e => setPeriodFilter(e.target.value as 'ALL' | MealPeriodKey | 'ALL_DAY')}
            >
              <option value="ALL">All 4 dining periods</option>
              {MEAL_PERIOD_OPTIONS.map(opt => <option key={opt.key} value={opt.key}>{opt.label}</option>)}
              <option value="ALL_DAY">All-day specials</option>
            </select>
          </div>
        </div>

        <div className="manager-preview-bar">
          <span><Eye size={14} /> Preview customer menu by period:</span>
          {MEAL_PERIOD_OPTIONS.map(opt => (
            <button
              type="button"
              key={opt.key}
              className={`mini-duty ${previewPeriod === opt.key ? 'active' : ''}`}
              onClick={() => void loadPreview(opt.key, previewFoodType)}
            >
              {opt.label}
            </button>
          ))}
          {previewPeriod && (
            <>
              <select
                value={previewFoodType}
                onChange={e => {
                  const next = e.target.value as 'ALL' | 'VEG' | 'NON_VEG'
                  setPreviewFoodType(next)
                  void loadPreview(previewPeriod, next)
                }}
              >
                <option value="ALL">VEG & NON-VEG</option>
                <option value="VEG">VEG only</option>
                <option value="NON_VEG">NON-VEG only</option>
              </select>
              <button type="button" className="text-button" onClick={() => { setPreviewPeriod(null); setPreviewData(null) }}>
                Close preview
              </button>
            </>
          )}
        </div>

        {previewData && previewData.active_period && (
          <div className="manager-preview-box">
            <div className="manager-preview-head">
              <div>
                <span className="eyebrow">CUSTOMER VIEW PREVIEW · {previewData.active_period.label.toUpperCase()} ({previewData.active_period.start_time}–{previewData.active_period.end_time})</span>
                <h3>{previewData.active_period.heading}</h3>
                <p>{previewData.active_period.tagline}</p>
              </div>
              <span className="muted-label">{previewData.items.length} published dish(es)</span>
            </div>
            {previewData.items.length === 0 ? (
              <p className="review-empty">No confirmed/published dishes assigned to {previewData.active_period.label} yet.</p>
            ) : (
              <div className="manager-preview-grid">
                {previewData.items.map(item => (
                  <div className="preview-mini-card" key={item.id}>
                    <div className="preview-mini-img"><FoodVisual item={item} variant="mini" /></div>
                    <div>
                      <strong>{item.name}</strong>
                      <span>{item.food_type} · {money(item.price_paise)}</span>
                      <small>{item.availability_status === 'OUT_OF_STOCK' ? 'Currently Unavailable' : 'Available'}</small>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {showAddCategory && (
          <form className="manager-inline-form" onSubmit={e => { e.preventDefault(); void createCategory() }}>
            <input value={newCategoryName} onChange={e => setNewCategoryName(e.target.value)} placeholder="Category name (e.g. BEVERAGES)" required />
            <select value={newCategoryType} onChange={e => setNewCategoryType(e.target.value as 'VEG' | 'NON_VEG' | 'BOTH')}>
              <option value="BOTH">Both VEG & NON-VEG</option>
              <option value="VEG">VEG only</option>
              <option value="NON_VEG">NON-VEG only</option>
            </select>
            <button type="submit" className="primary-button">Add category</button>
          </form>
        )}

        <div className="manager-studio-grid">
          {filteredMenuItems.map(item => (
            <article className={`manager-dish-card status-${item.availability_status.toLowerCase()} ${item.is_archived ? 'is-archived-card' : ''}`} key={item.id}>
              <div className="manager-dish-thumb">
                <FoodVisual item={item} staffMode />
                <span className={`food-dot ${item.food_type.toLowerCase()}`} />
              </div>
              <div className="manager-dish-body">
                <div className="manager-dish-top">
                  <div>
                    <h3>{item.name}</h3>
                    <span className="muted-label">{categoryNameMap[item.category_id] || 'Uncategorized'}</span>
                  </div>
                  <strong className={item.price_paise === null ? 'price-unset' : ''}>
                    {item.price_paise === null ? 'Price to be confirmed' : money(item.price_paise)}
                  </strong>
                </div>
                <div className="manager-dish-badges">
                  <span className={`stock-pill ${item.availability_status.toLowerCase()}`}>
                    {item.is_archived ? 'DELETED (ARCHIVED)' : item.availability_status.replace(/_/g, ' ')}
                  </span>
                  <span className={`diet-pill ${item.food_type.toLowerCase()}`}>
                    {item.food_type}
                  </span>
                  {item.is_chef_signature && <span className="verify-needed-pill"><Award size={11} /> Chef's Signature</span>}
                  {!item.dietary_verified && <span className="verify-needed-pill">Needs dietary verification</span>}
                  {((item.info_audit_status && item.info_audit_status !== 'COMPLETE') || !item.ingredients_verified) && (
                    <span className="audit-status-pill" title={item.audit_notes || 'Ingredients/recipe notes require manager verification'}>
                      {(item.info_audit_status || 'INGREDIENTS_UNVERIFIED').replace(/_/g, ' ')}
                    </span>
                  )}
                </div>
                {item.variants && item.variants.length > 0 && (
                  <div className="manager-dish-variants">
                    {item.variants.map(v => (
                      <span key={v.id}>{v.label}{v.price_paise !== null ? ` ₹${Math.round(v.price_paise / 100)}` : ''}</span>
                    ))}
                  </div>
                )}
                <div className="manager-dish-periods">
                  {item.is_all_day ? (
                    <span>All-day special</span>
                  ) : item.meal_periods.length > 0 ? (
                    item.meal_periods.map(pk => (
                      <span key={pk}>{MEAL_PERIOD_OPTIONS.find(o => o.key === pk)?.label || pk}</span>
                    ))
                  ) : (
                    <span>No period assigned</span>
                  )}
                </div>
                <div className="manager-dish-actions">
                  {item.is_archived ? (
                    <button
                      type="button"
                      className="stock-restore-btn"
                      onClick={() => void restoreArchivedItem(item)}
                    >
                      <RotateCcw size={13} /> Restore Dish
                    </button>
                  ) : (
                    <>
                      {item.availability_status === 'AVAILABLE' && (
                        <button
                          type="button"
                          className="stock-oos-btn"
                          onClick={() => void setItemStockStatus(item, 'OUT_OF_STOCK')}
                        >
                          Mark Unavailable
                        </button>
                      )}
                      {(item.availability_status === 'OUT_OF_STOCK' || item.availability_status === 'INACTIVE') && (
                        <button
                          type="button"
                          className="stock-restore-btn"
                          onClick={() => void setItemStockStatus(item, 'AVAILABLE')}
                        >
                          <RotateCcw size={13} /> Restore Available
                        </button>
                      )}
                      <button type="button" className="subtle-button" onClick={() => setEditorItem(item)}>
                        <Edit3 size={13} /> {item.availability_status === 'DRAFT' ? 'Verify & Edit' : 'Edit'}
                      </button>
                      <button
                        type="button"
                        className="icon-danger-btn"
                        aria-label={`Delete ${item.name}`}
                        title="Remove from active menu"
                        onClick={() => void removeMenuItem(item)}
                      >
                        <Trash2 size={14} />
                      </button>
                    </>
                  )}
                </div>
              </div>
            </article>
          ))}
        </div>
        {filteredMenuItems.length === 0 && (
          <div className="staff-empty"><Utensils size={25} /><strong>No matching dishes</strong><span>Adjust filters or add a new food item.</span></div>
        )}
      </section>

      <AnimatePresence>
        {editorItem && (
          <MenuItemEditorModal
            item={editorItem === 'new' ? null : editorItem}
            categories={menu.categories}
            onClose={() => setEditorItem(null)}
            onSaved={async (msg) => {
              setEditorItem(null)
              onNotice(msg)
              await onReload()
              if (previewPeriod) void loadPreview(previewPeriod, previewFoodType)
            }}
          />
        )}
      </AnimatePresence>
    </>
  )
}

export function MenuItemEditorModal({
  item, categories, onClose, onSaved,
}: {
  item: ManagerMenuItem | null
  categories: ManagerMenuResponse['categories']
  onClose: () => void
  onSaved: (message: string) => void
}) {
  const [name, setName] = useState(item?.name || '')
  const [categoryId, setCategoryId] = useState(String(item?.category_id || categories[0]?.id || ''))
  const [foodType, setFoodType] = useState<MenuFoodType>(item?.food_type || 'UNVERIFIED')
  const [dietaryVerified, setDietaryVerified] = useState(Boolean(item?.dietary_verified))
  const [priceRupees, setPriceRupees] = useState(item?.price_paise !== null && item?.price_paise !== undefined ? (item.price_paise / 100).toFixed(2) : '')
  const [spiceLevel, setSpiceLevel] = useState(item?.spice_level !== null && item?.spice_level !== undefined ? String(item.spice_level) : '')
  const [spiceProfile, setSpiceProfile] = useState(item?.spice_profile || '')
  const [isChefSignature, setIsChefSignature] = useState(Boolean(item?.is_chef_signature))
  const [variantsDraft, setVariantsDraft] = useState<{ label: string; priceRupees: string; is_default: boolean; is_available: boolean }[]>(
    (item?.variants || []).map(v => ({
      label: v.label,
      priceRupees: v.price_paise !== null ? (v.price_paise / 100).toFixed(2) : '',
      is_default: v.is_default,
      is_available: v.is_available,
    })),
  )
  const [availabilityStatus, setAvailabilityStatus] = useState<MenuAvailabilityStatus>(item?.availability_status || 'DRAFT')
  const [mealPeriods, setMealPeriods] = useState<MealPeriodKey[]>(item?.meal_periods || [])
  const [isAllDay, setIsAllDay] = useState(Boolean(item?.is_all_day))
  const [description, setDescription] = useState(item?.description || '')
  const [chefDescription, setChefDescription] = useState(item?.chef_description || '')
  const [ingredientsText, setIngredientsText] = useState((item?.ingredients || []).join(', '))
  const [ingredientsVerified, setIngredientsVerified] = useState(Boolean(item?.ingredients_verified))
  const [allergensText, setAllergensText] = useState((item?.allergens || []).join(', '))
  const [preparationMethod, setPreparationMethod] = useState(item?.preparation_method || '')
  const [speciality, setSpeciality] = useState(item?.speciality || '')
  const [accompanimentsText, setAccompanimentsText] = useState((item?.accompaniments || []).join(', '))
  const [servingInformation, setServingInformation] = useState(item?.serving_information || '')
  const [nutritionInformation, setNutritionInformation] = useState(item?.nutrition_information || '')
  const [infoAuditStatus, setInfoAuditStatus] = useState(item?.info_audit_status || 'COMPLETE')
  const [auditNotes, setAuditNotes] = useState(item?.audit_notes || '')
  const [imageUrl, setImageUrl] = useState(item?.image_url || '')
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!selectedFile) {
      setPreviewUrl(null)
      return
    }
    const url = URL.createObjectURL(selectedFile)
    setPreviewUrl(url)
    return () => URL.revokeObjectURL(url)
  }, [selectedFile])

  const togglePeriod = (key: MealPeriodKey) => {
    setMealPeriods(prev => (prev.includes(key) ? prev.filter(p => p !== key) : [...prev, key]))
  }

  const splitCsv = (raw: string) => raw.split(',').map(s => s.trim()).filter(Boolean)

  const handleSave = async () => {
    setError('')
    const parsedPrice = priceRupees.trim() === '' ? null : Math.round(Number(priceRupees) * 100)
    if (parsedPrice !== null && (!Number.isFinite(parsedPrice) || parsedPrice < 0)) {
      setError('Enter a valid non-negative price in ₹.')
      return
    }
    const parsedSpice = spiceLevel.trim() === '' ? null : Number(spiceLevel)
    if (parsedSpice !== null && (!Number.isInteger(parsedSpice) || parsedSpice < 0 || parsedSpice > 5)) {
      setError('Spice level must be between 0 and 5.')
      return
    }
    for (const v of variantsDraft) {
      if (v.label.trim() && v.priceRupees.trim() !== '') {
        const vPaise = Math.round(Number(v.priceRupees) * 100)
        if (!Number.isFinite(vPaise) || vPaise < 0) {
          setError(`Enter a valid non-negative price for variant "${v.label.trim()}".`)
          return
        }
      }
    }

    setSaving(true)
    try {
      const variantsPayload = variantsDraft
        .filter(v => v.label.trim() !== '')
        .map((v, idx) => ({
          label: v.label.trim(),
          price_paise: v.priceRupees.trim() === '' ? parsedPrice : Math.round(Number(v.priceRupees) * 100),
          is_default: v.is_default,
          is_available: v.is_available,
          display_order: idx,
        }))

      const payload = {
        category_id: Number(categoryId),
        name: name.trim(),
        description: description.trim(),
        chef_description: chefDescription.trim(),
        food_type: foodType,
        price_paise: parsedPrice,
        spice_level: parsedSpice,
        spice_profile: spiceProfile.trim(),
        is_chef_signature: isChefSignature,
        ingredients: splitCsv(ingredientsText),
        allergens: splitCsv(allergensText),
        preparation_method: preparationMethod.trim(),
        speciality: speciality.trim(),
        accompaniments: splitCsv(accompanimentsText),
        serving_information: servingInformation.trim(),
        nutrition_information: nutritionInformation.trim(),
        info_audit_status: infoAuditStatus.trim() || 'COMPLETE',
        audit_notes: auditNotes.trim(),
        image_url: imageUrl.trim() || null,
        availability_status: availabilityStatus,
        dietary_verified: dietaryVerified,
        ingredients_verified: ingredientsVerified,
        meal_periods: mealPeriods,
        is_all_day: isAllDay,
        variants: variantsPayload,
      }

      let savedItem: ManagerMenuItem
      if (item) {
        savedItem = await api<ManagerMenuItem>(`/manager/menu/items/${item.id}`, {
          method: 'PATCH',
          body: JSON.stringify({
            ...payload,
            clear_price: parsedPrice === null,
            clear_spice_level: parsedSpice === null,
            clear_image_url: imageUrl.trim() === '' && !selectedFile,
          }),
        }, true)
      } else {
        savedItem = await api<ManagerMenuItem>('/manager/menu/items', {
          method: 'POST',
          body: JSON.stringify(payload),
        }, true)
      }

      if (selectedFile) {
        const fd = new FormData()
        fd.append('file', selectedFile)
        await uploadFormData<{ image_url: string }>(`/manager/menu/items/${savedItem.id}/image`, fd)
      }

      onSaved(item ? `Updated "${name.trim()}".` : `Created "${name.trim()}".`)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <motion.div className="modal-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
      <motion.div className="editor-modal" initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 16 }} onClick={e => e.stopPropagation()}>
        <div className="editor-modal-head">
          <div>
            <span className="eyebrow">FOOD & MENU MANAGEMENT</span>
            <h2>{item ? `Edit ${item.name}` : 'Add new menu dish'}</h2>
          </div>
          <button type="button" className="modal-close" aria-label="Close editor" onClick={onClose}><X size={18} /></button>
        </div>

        <form className="editor-form" onSubmit={e => { e.preventDefault(); void handleSave() }}>
          <div className="editor-photo-row">
            <div className="editor-photo-preview">
              {previewUrl ? (
                <img src={previewUrl} alt="Upload preview" className="food-photo-img is-loaded" />
              ) : (
                <FoodVisual item={{ name: name || 'New Dish', image_url: imageUrl || null, food_type: foodType }} eager variant="detail" />
              )}
            </div>
            <div className="editor-photo-controls">
              <label className="upload-photo-btn">
                <ImagePlus size={16} /> Upload photograph (JPG / PNG / WebP)
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  onChange={e => {
                    const f = e.target.files?.[0] || null
                    if (f && f.size > 5 * 1024 * 1024) {
                      setError('Image file must be 5 MB or smaller.')
                      setSelectedFile(null)
                      return
                    }
                    setError('')
                    setSelectedFile(f)
                  }}
                />
              </label>
              <label className="editor-field">Or image path / URL
                <input value={imageUrl} onChange={e => setImageUrl(e.target.value)} placeholder="/food-images/dish.webp or https://..." />
              </label>
            </div>
          </div>

          <div className="editor-grid">
            <label className="editor-field">Dish name
              <input value={name} onChange={e => setName(e.target.value)} required minLength={2} maxLength={140} />
            </label>
            <label className="editor-field">Category
              <select value={categoryId} onChange={e => setCategoryId(e.target.value)} required>
                {categories.map(cat => <option key={cat.id} value={cat.id}>{cat.name} ({cat.food_type})</option>)}
              </select>
            </label>
            <label className="editor-field">Price (₹)
              <input type="number" min="0" step="0.01" value={priceRupees} onChange={e => setPriceRupees(e.target.value)} placeholder="Leave blank for draft" />
            </label>
            <label className="editor-field">Spice level (0–5)
              <select value={spiceLevel} onChange={e => setSpiceLevel(e.target.value)}>
                <option value="">Not specified</option>
                {[0, 1, 2, 3, 4, 5].map(n => <option key={n} value={n}>{n}/5</option>)}
              </select>
            </label>
            <label className="editor-field">Dietary classification
              <select value={foodType} onChange={e => setFoodType(e.target.value as MenuFoodType)}>
                <option value="UNVERIFIED">Unverified</option>
                <option value="VEG">VEG</option>
                <option value="NON_VEG">NON_VEG</option>
              </select>
            </label>
            <label className="editor-field">Publication & stock status
              <select value={availabilityStatus} onChange={e => setAvailabilityStatus(e.target.value as MenuAvailabilityStatus)}>
                <option value="DRAFT">DRAFT (Unpublished)</option>
                <option value="AVAILABLE">AVAILABLE (Live for ordering)</option>
                <option value="OUT_OF_STOCK">OUT OF STOCK</option>
                <option value="INACTIVE">INACTIVE (Hidden)</option>
              </select>
            </label>
            <label className="editor-field">Spice / flavour profile label
              <input value={spiceProfile} onChange={e => setSpiceProfile(e.target.value)} placeholder="e.g. Medium, Spicy, Refreshing, Sweet" maxLength={64} />
            </label>
          </div>

          <div className="editor-checks">
            <label>
              <input type="checkbox" checked={isChefSignature} onChange={e => setIsChefSignature(e.target.checked)} />
              Feature as Chef's Signature dish
            </label>
            <label>
              <input type="checkbox" checked={dietaryVerified} onChange={e => setDietaryVerified(e.target.checked)} />
              I confirm the VEG / NON-VEG dietary classification has been verified for this recipe
            </label>
            <label>
              <input type="checkbox" checked={ingredientsVerified} onChange={e => setIngredientsVerified(e.target.checked)} />
              Ingredients & allergen details verified by kitchen/manager
            </label>
          </div>

          <div className="editor-periods">
            <span className="field-label">Dining period availability</span>
            <div className="period-checks">
              {MEAL_PERIOD_OPTIONS.map(opt => (
                <label key={opt.key} className={mealPeriods.includes(opt.key) ? 'checked' : ''}>
                  <input type="checkbox" checked={mealPeriods.includes(opt.key)} onChange={() => togglePeriod(opt.key)} />
                  {opt.label}
                </label>
              ))}
              <label className={isAllDay ? 'checked' : ''}>
                <input type="checkbox" checked={isAllDay} onChange={e => setIsAllDay(e.target.checked)} />
                All-day special
              </label>
            </div>
          </div>

          <div className="editor-periods">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span className="field-label">Portions / Variants (optional — e.g. Half / Full)</span>
              <button
                type="button"
                className="subtle-button"
                onClick={() => setVariantsDraft(prev => [...prev, { label: '', priceRupees: priceRupees || '', is_default: prev.length === 0, is_available: true }])}
              >
                <Plus size={13} /> Add variant
              </button>
            </div>
            {variantsDraft.map((v, idx) => (
              <div className="editor-variant-row" key={idx}>
                <input
                  value={v.label}
                  onChange={e => setVariantsDraft(prev => prev.map((row, i) => (i === idx ? { ...row, label: e.target.value } : row)))}
                  placeholder="Label (e.g. Half, Full, Boost)"
                />
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={v.priceRupees}
                  onChange={e => setVariantsDraft(prev => prev.map((row, i) => (i === idx ? { ...row, priceRupees: e.target.value } : row)))}
                  placeholder="Price (₹)"
                />
                <label title="Default selected option">
                  <input
                    type="radio"
                    name="default-variant-choice"
                    checked={v.is_default}
                    onChange={() => setVariantsDraft(prev => prev.map((row, i) => ({ ...row, is_default: i === idx })))}
                  />
                  Default
                </label>
                <label>
                  <input
                    type="checkbox"
                    checked={v.is_available}
                    onChange={e => setVariantsDraft(prev => prev.map((row, i) => (i === idx ? { ...row, is_available: e.target.checked } : row)))}
                  />
                  Avail
                </label>
                <button
                  type="button"
                  className="icon-danger-btn"
                  aria-label="Remove variant"
                  onClick={() => setVariantsDraft(prev => {
                    const next = prev.filter((_, i) => i !== idx)
                    if (next.length > 0 && !next.some(r => r.is_default)) {
                      next[0] = { ...next[0], is_default: true }
                    }
                    return next
                  })}
                >
                  <Trash2 size={13} />
                </button>
              </div>
            ))}
          </div>

          <label className="editor-field">Short description
            <textarea value={description} onChange={e => setDescription(e.target.value)} maxLength={2000} placeholder="Concise menu description" />
          </label>
          <label className="editor-field">Chef's description
            <textarea value={chefDescription} onChange={e => setChefDescription(e.target.value)} maxLength={2000} placeholder="Optional chef note shown on the dish detail view" />
          </label>
          <div className="editor-grid">
            <label className="editor-field">Verified ingredients (comma-separated)
              <input value={ingredientsText} onChange={e => setIngredientsText(e.target.value)} placeholder="e.g. Paneer, Tomato, Cream" />
            </label>
            <label className="editor-field">Verified allergens (comma-separated)
              <input value={allergensText} onChange={e => setAllergensText(e.target.value)} placeholder="e.g. Milk, Cashews" />
            </label>
          </div>
          <div className="editor-grid">
            <label className="editor-field">Preparation method
              <textarea value={preparationMethod} onChange={e => setPreparationMethod(e.target.value)} maxLength={1000} placeholder="How this item is prepared or brewed" />
            </label>
            <label className="editor-field">Speciality & tasting profile
              <textarea value={speciality} onChange={e => setSpeciality(e.target.value)} maxLength={1000} placeholder="Texture, key flavour notes, or style" />
            </label>
          </div>
          <div className="editor-grid">
            <label className="editor-field">Accompaniments (comma-separated)
              <input value={accompanimentsText} onChange={e => setAccompanimentsText(e.target.value)} placeholder="e.g. Coconut chutney, Sambar" />
            </label>
            <label className="editor-field">Serving information
              <input value={servingInformation} onChange={e => setServingInformation(e.target.value)} maxLength={1000} placeholder="e.g. 2 pieces served hot" />
            </label>
          </div>
          <div className="editor-grid">
            <label className="editor-field">Nutrition overview (neutral facts only)
              <input value={nutritionInformation} onChange={e => setNutritionInformation(e.target.value)} maxLength={1000} placeholder="e.g. Dairy and lactose if prepared with milk" />
            </label>
            <label className="editor-field">Information audit status
              <select value={infoAuditStatus} onChange={e => setInfoAuditStatus(e.target.value)}>
                <option value="COMPLETE">COMPLETE</option>
                <option value="INGREDIENTS_UNVERIFIED">INGREDIENTS UNVERIFIED</option>
                <option value="MANAGER_REVIEW_REQUIRED">MANAGER REVIEW REQUIRED</option>
                <option value="MISSING_IMAGE">MISSING IMAGE</option>
              </select>
            </label>
          </div>
          <label className="editor-field">Manager / kitchen verification note
            <input value={auditNotes} onChange={e => setAuditNotes(e.target.value)} maxLength={1000} placeholder="Optional internal verification note (never fabricated claims)" />
          </label>

          {error && <p className="inline-error">{error}</p>}

          <div className="editor-actions">
            <button type="button" className="subtle-button" onClick={onClose}>Cancel</button>
            <button type="submit" className="primary-button" disabled={saving}>
              {saving ? 'Saving…' : 'Save dish'} <Check size={16} />
            </button>
          </div>
        </form>
      </motion.div>
    </motion.div>
  )
}
