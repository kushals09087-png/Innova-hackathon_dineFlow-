import { useCallback, useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import {
  Activity, AlertTriangle, BarChart3, BellRing, Calendar, Clock3,
  Flame, RefreshCw, ShieldAlert, Star, TrendingUp, Utensils,
} from 'lucide-react'
import { api, money } from '../api'
import type { PulseReport } from '../types'

function formatDuration(seconds: number | null): string {
  if (seconds === null || Number.isNaN(seconds)) return 'Awaiting data'
  if (seconds < 60) return `${seconds}s`
  const mins = Math.floor(seconds / 60)
  const secs = seconds % 60
  return secs > 0 ? `${mins}m ${secs}s` : `${mins}m`
}

export function DineFlowPulsePanel({ refresh }: { refresh: number }) {
  const [range, setRange] = useState<'today' | '7d' | '30d' | 'custom'>('7d')
  const [period, setPeriod] = useState<string>('ALL')
  const [startDate, setStartDate] = useState<string>(() => {
    const d = new Date()
    d.setDate(d.getDate() - 6)
    return d.toISOString().slice(0, 10)
  })
  const [endDate, setEndDate] = useState<string>(() => new Date().toISOString().slice(0, 10))
  const [pulse, setPulse] = useState<PulseReport | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const loadPulse = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const params = new URLSearchParams({ range, period })
      if (range === 'custom') {
        params.set('start_date', startDate)
        params.set('end_date', endDate)
      }
      const data = await api<PulseReport>(`/manager/pulse?${params.toString()}`, {}, true)
      setPulse(data)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setLoading(false)
    }
  }, [range, period, startDate, endDate])

  useEffect(() => {
    void loadPulse()
  }, [loadPulse, refresh])

  const daily = pulse?.sales_overview.daily_trend || []
  const maxDailyOrders = Math.max(1, ...daily.map(d => d.orders_count))
  const maxDailyRev = Math.max(1, ...daily.map(d => Math.max(d.gross_order_value_paise, d.paid_revenue_paise)))

  const vegQty = pulse?.sales_overview.veg_vs_non_veg.veg_items ?? 0
  const nonVegQty = pulse?.sales_overview.veg_vs_non_veg.non_veg_items ?? 0
  const totalMixQty = vegQty + nonVegQty
  const vegPct = totalMixQty > 0 ? Math.round((vegQty / totalMixQty) * 100) : 0
  const nonVegPct = totalMixQty > 0 ? 100 - vegPct : 0
  const circumference = 2 * Math.PI * 44
  const vegStroke = totalMixQty > 0 ? (vegQty / totalMixQty) * circumference : 0

  const periodRows = pulse?.time_based_insights.periods || []
  const maxPeriodOrders = Math.max(1, ...periodRows.map(p => p.orders_count))

  return (
    <div className="pulse-root">
      <div className="pulse-hero-bar">
        <div>
          <span className="eyebrow accent-eyebrow"><Activity size={13} /> DINEFLOW PULSE · MANAGER INTELLIGENCE</span>
          <h2>Understand Your Restaurant. Improve Every Service.</h2>
          <p>Real operational metrics computed directly from orders, kitchen timestamps, Waiter QuickAssist, billing, and verified diner reviews.</p>
        </div>
        <button type="button" className="subtle-button" onClick={() => void loadPulse()} disabled={loading}>
          <RefreshCw size={15} className={loading ? 'spin' : ''} /> Refresh Pulse
        </button>
      </div>

      <div className="pulse-filter-bar">
        <div className="pulse-range-pills" role="group" aria-label="Analytics time range">
          {([
            ['today', 'Today'],
            ['7d', 'Last 7 Days'],
            ['30d', 'Last 30 Days'],
            ['custom', 'Custom'],
          ] as const).map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={range === key ? 'active' : ''}
              onClick={() => setRange(key)}
            >
              {label}
            </button>
          ))}
        </div>

        {range === 'custom' && (
          <div className="pulse-date-inputs">
            <label>
              <Calendar size={14} /> From
              <input type="date" value={startDate} onChange={e => setStartDate(e.target.value)} />
            </label>
            <label>
              To
              <input type="date" value={endDate} onChange={e => setEndDate(e.target.value)} />
            </label>
          </div>
        )}

        <label className="pulse-period-select">
          Dining period
          <select value={period} onChange={e => setPeriod(e.target.value)}>
            <option value="ALL">All Dining Periods</option>
            <option value="BREAKFAST">Breakfast</option>
            <option value="LUNCH">Lunch</option>
            <option value="EVENING_SNACKS">Evening Snacks</option>
            <option value="DINNER">Dinner</option>
          </select>
        </label>
      </div>

      {error && <div className="staff-message">{error}</div>}

      {loading && !pulse ? (
        <div className="staff-panel"><div className="staff-empty"><span>Calculating real-time analytics…</span></div></div>
      ) : pulse && (
        <>
          <div className="pulse-kpi-grid">
            <div className="pulse-kpi-card">
              <span>PAID INVOICE REVENUE</span>
              <strong>{money(pulse.sales_overview.paid_invoice_revenue_paise)}</strong>
              <small>Pending bills: {money(pulse.sales_overview.pending_invoice_revenue_paise)}</small>
            </div>
            <div className="pulse-kpi-card">
              <span>TOTAL ORDERS</span>
              <strong>{pulse.sales_overview.total_orders}</strong>
              <small>{pulse.sales_overview.completed_orders_count} served/completed · {pulse.sales_overview.cancelled_orders_count} cancelled</small>
            </div>
            <div className="pulse-kpi-card">
              <span>AVERAGE ORDER VALUE</span>
              <strong>
                {pulse.sales_overview.average_order_value_paise !== null
                  ? money(pulse.sales_overview.average_order_value_paise)
                  : 'No orders yet'}
              </strong>
              <small>Gross order value: {money(pulse.sales_overview.gross_order_value_paise)}</small>
            </div>
            <div className="pulse-kpi-card">
              <span>AVG KITCHEN PREP TIME</span>
              <strong>{formatDuration(pulse.operations.avg_kitchen_prep_seconds)}</strong>
              <small>Sample: {pulse.operations.prep_sample_size} completed preparations</small>
            </div>
            <div className="pulse-kpi-card">
              <span>AVG WAITER RESPONSE</span>
              <strong>{formatDuration(pulse.operations.avg_waiter_response_seconds)}</strong>
              <small>{pulse.operations.service_requests_completed} resolved · {pulse.operations.service_requests_pending} open</small>
            </div>
            <div className="pulse-kpi-card">
              <span>CUSTOMER RATING</span>
              <strong>
                {pulse.customer_experience.average_rating !== null
                  ? `${pulse.customer_experience.average_rating.toFixed(1)} ★`
                  : 'No reviews yet'}
              </strong>
              <small>{pulse.customer_experience.verified_reviews_count} verified reviews</small>
            </div>
          </div>

          {!pulse.has_sufficient_data && (
            <div className="pulse-empty-banner" role="status">
              <BarChart3 size={22} />
              <div>
                <strong>{pulse.empty_message || 'Not enough completed orders to display this trend yet.'}</strong>
                <span>Window: {pulse.start_date} to {pulse.end_date} ({pulse.timezone}). Place & process real orders to populate Pulse trends.</span>
              </div>
            </div>
          )}

          <div className="staff-two-col pulse-charts-grid">
            <section className="staff-panel">
              <div className="panel-heading">
                <div>
                  <span className="eyebrow">SALES OVERVIEW</span>
                  <h3>Daily Order & Revenue Trend</h3>
                </div>
                <span className="muted-label">{daily.length} day window</span>
              </div>
              {pulse.sales_overview.total_orders === 0 ? (
                <div className="staff-empty compact-empty">
                  <TrendingUp size={22} />
                  <strong>Not enough completed orders to display this trend yet.</strong>
                </div>
              ) : (
                <div className="pulse-svg-wrap">
                  <svg viewBox="0 0 560 220" className="pulse-svg-chart" role="img" aria-label="Daily orders and revenue chart">
                    <line x1="36" y1="24" x2="36" y2="182" stroke="#e4dccf" strokeWidth="1" />
                    <line x1="36" y1="182" x2="544" y2="182" stroke="#d8cebc" strokeWidth="1.2" />
                    {daily.slice(-14).map((d, idx, arr) => {
                      const slotW = (500 / Math.max(1, arr.length))
                      const barW = Math.max(10, Math.min(28, slotW * 0.56))
                      const cx = 42 + idx * slotW + slotW / 2
                      const revRatio = d.gross_order_value_paise / maxDailyRev
                      const barH = Math.max(4, Math.round(revRatio * 136))
                      const y = 182 - barH
                      const orderY = 182 - Math.round((d.orders_count / maxDailyOrders) * 130)
                      return (
                        <g key={d.date}>
                          <motion.rect
                            initial={{ height: 0, y: 182 }}
                            animate={{ height: barH, y }}
                            transition={{ duration: 0.4, delay: idx * 0.03 }}
                            x={cx - barW / 2}
                            width={barW}
                            rx={5}
                            fill="#17243b"
                            opacity={0.86}
                          >
                            <title>{`${d.label}: ${d.orders_count} orders · ${money(d.gross_order_value_paise)}`}</title>
                          </motion.rect>
                          <circle cx={cx} cy={orderY} r="3.6" fill="#d4b779" />
                          {(arr.length <= 8 || idx % 2 === 0) && (
                            <text x={cx} y="202" textAnchor="middle" fontSize="10" fill="#6d6a62">{d.label}</text>
                          )}
                        </g>
                      )
                    })}
                  </svg>
                  <div className="pulse-legend-row">
                    <span><i className="dot-navy" /> Gross Order Value</span>
                    <span><i className="dot-gold" /> Daily Orders ({pulse.sales_overview.total_orders})</span>
                  </div>
                </div>
              )}
            </section>

            <section className="staff-panel">
              <div className="panel-heading">
                <div>
                  <span className="eyebrow">PREFERENCE MIX</span>
                  <h3>Veg vs Non-Veg Balance</h3>
                </div>
                <span className="muted-label">{totalMixQty} items ordered</span>
              </div>
              {totalMixQty === 0 ? (
                <div className="staff-empty compact-empty">
                  <Utensils size={22} />
                  <strong>No ordered items in selected window yet</strong>
                </div>
              ) : (
                <div className="pulse-donut-layout">
                  <svg viewBox="0 0 120 120" className="pulse-donut-svg" role="img" aria-label="Veg vs Non-Veg ratio donut chart">
                    <circle cx="60" cy="60" r="44" fill="none" stroke="#85565e" strokeWidth="16" />
                    <motion.circle
                      cx="60"
                      cy="60"
                      r="44"
                      fill="none"
                      stroke="#45634e"
                      strokeWidth="16"
                      strokeDasharray={`${vegStroke} ${circumference}`}
                      transform="rotate(-90 60 60)"
                      initial={{ strokeDasharray: `0 ${circumference}` }}
                      animate={{ strokeDasharray: `${vegStroke} ${circumference}` }}
                      transition={{ duration: 0.6 }}
                    />
                    <text x="60" y="57" textAnchor="middle" fontSize="15" fontWeight="800" fill="#17243b">{vegPct}%</text>
                    <text x="60" y="72" textAnchor="middle" fontSize="9" fontWeight="700" fill="#6b675c">VEG</text>
                  </svg>
                  <div className="pulse-donut-stats">
                    <div className="donut-stat-row veg">
                      <strong>Vegetarian ({vegPct}%)</strong>
                      <span>{vegQty} dishes · {money(pulse.sales_overview.veg_vs_non_veg.veg_revenue_paise)}</span>
                    </div>
                    <div className="donut-stat-row nonveg">
                      <strong>Non-Vegetarian ({nonVegPct}%)</strong>
                      <span>{nonVegQty} dishes · {money(pulse.sales_overview.veg_vs_non_veg.non_veg_revenue_paise)}</span>
                    </div>
                  </div>
                </div>
              )}
            </section>
          </div>

          <section className="staff-panel" style={{ marginTop: 20 }}>
            <div className="panel-heading">
              <div>
                <span className="eyebrow">TIME-BASED INSIGHTS</span>
                <h3>Dining Period Demand</h3>
              </div>
              {pulse.time_based_insights.busiest_period ? (
                <span className="busiest-period-pill">
                  <Clock3 size={13} /> Busiest: {pulse.time_based_insights.busiest_period.label} ({pulse.time_based_insights.busiest_period.orders_count} orders)
                </span>
              ) : (
                <span className="muted-label">No period activity yet</span>
              )}
            </div>
            <div className="pulse-period-bars">
              {periodRows.map(p => (
                <div className="pulse-period-row" key={p.period_key}>
                  <div className="pulse-period-meta">
                    <strong>{p.label}</strong>
                    <small>{p.start_time} – {p.end_time}</small>
                  </div>
                  <div className="pulse-bar-track">
                    <motion.div
                      className="pulse-bar-fill"
                      initial={{ width: 0 }}
                      animate={{ width: `${p.orders_count > 0 ? Math.max(6, (p.orders_count / maxPeriodOrders) * 100) : 0}%` }}
                      transition={{ duration: 0.45 }}
                    />
                  </div>
                  <div className="pulse-period-nums">
                    <strong>{p.orders_count} orders ({p.share_percent}%)</strong>
                    <small>{money(p.gross_revenue_paise)} · {p.service_requests_count} QuickAssist calls</small>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <div className="staff-two-col" style={{ marginTop: 20 }}>
            <section className="staff-panel">
              <div className="panel-heading">
                <div><span className="eyebrow">FOOD PERFORMANCE</span><h3>Most Ordered & Top Rated</h3></div>
              </div>
              {pulse.food_performance.top_ordered_dishes.length === 0 ? (
                <div className="staff-empty compact-empty"><strong>No ordered dishes in selected window</strong></div>
              ) : (
                <div className="top-dishes-list">
                  {pulse.food_performance.top_ordered_dishes.map((dish, idx) => (
                    <div className="top-dish-row" key={dish.menu_item_id}>
                      <span>#{idx + 1}</span>
                      <strong>
                        {dish.name}
                        <small> · {dish.category_name}{dish.average_rating !== null ? ` · ${dish.average_rating} ★` : ''}</small>
                      </strong>
                      <em>{dish.quantity_sold} sold</em>
                      <strong>{money(dish.revenue_paise)}</strong>
                    </div>
                  ))}
                </div>
              )}

              {pulse.food_performance.frequently_unavailable_dishes.length > 0 && (
                <div className="pulse-subsection">
                  <h4><ShieldAlert size={14} /> Kitchen Stockout Frequency</h4>
                  <div className="pulse-chip-list">
                    {pulse.food_performance.frequently_unavailable_dishes.map(item => (
                      <div className="pulse-alert-chip" key={item.menu_item_id}>
                        <span>{item.name}</span>
                        <strong>{item.unavailable_events} alert{item.unavailable_events > 1 ? 's' : ''}</strong>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {pulse.food_performance.low_rated_feedback_dishes.length > 0 && (
                <div className="pulse-subsection">
                  <h4><AlertTriangle size={14} /> Dishes Needing Quality Review (≤ 3.0 ★)</h4>
                  <div className="pulse-chip-list">
                    {pulse.food_performance.low_rated_feedback_dishes.map(item => (
                      <div className="pulse-alert-chip warn" key={item.menu_item_id}>
                        <span>{item.name}</span>
                        <strong>{item.average_rating.toFixed(1)} ★ ({item.review_count})</strong>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </section>

            <section className="staff-panel">
              <div className="panel-heading">
                <div><span className="eyebrow">OPERATIONS & REVIEWS</span><h3>QuickAssist & Verified Feedback</h3></div>
              </div>
              <div className="pulse-ops-list">
                <div className="pulse-ops-stat">
                  <span><BellRing size={14} /> Total QuickAssist Calls</span>
                  <strong>{pulse.operations.service_requests_total}</strong>
                </div>
                <div className="pulse-ops-stat">
                  <span><Star size={14} /> Review Participation</span>
                  <strong>
                    {pulse.customer_experience.review_participation_percent !== null
                      ? `${pulse.customer_experience.review_participation_percent}%`
                      : 'N/A'}
                  </strong>
                </div>
              </div>

              {pulse.operations.service_requests_by_type.length > 0 && (
                <div className="pulse-subsection">
                  <h4>QuickAssist Request Breakdown</h4>
                  <div className="pulse-chip-list">
                    {pulse.operations.service_requests_by_type.map(rt => (
                      <div className="pulse-req-chip" key={rt.request_type}>
                        <span>{rt.label}</span>
                        <strong>{rt.count}</strong>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="pulse-subsection">
                <h4><Flame size={14} /> Recent Verified Reviews</h4>
                {pulse.customer_experience.recent_verified_reviews.length === 0 ? (
                  <p className="review-empty">No verified dish reviews submitted in this time range.</p>
                ) : (
                  <div className="pulse-reviews-list">
                    {pulse.customer_experience.recent_verified_reviews.slice(0, 4).map(rev => (
                      <div className="pulse-review-item" key={rev.id}>
                        <div>
                          <strong>{rev.dish_name}</strong>
                          <small>{rev.reviewer_name} · {rev.rating} ★</small>
                        </div>
                        <p>{rev.comment || 'Verified rating'}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  )
}
