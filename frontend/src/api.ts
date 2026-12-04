import type { AuthUser, DiningSession, MenuItem } from './types'

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api'

const AUTH_TOKEN_KEY = 'dineflow_token'
const AUTH_USER_KEY = 'dineflow_user'
const CUSTOMER_STATE_PREFIX = 'dineflow_customer_state:'

export type CustomerSessionSnapshot = {
  customerName: string
  tableNumber: string
  session: DiningSession
  foodType: 'VEG' | 'NON_VEG'
  phase: 'categories' | 'menu'
  cart: Record<number, number>
  itemCatalog: Record<number, MenuItem>
  waiterRequestId: number | null
  waiterRequestSent: boolean
  waiterStatus: string
}

export function getToken(): string {
  return sessionStorage.getItem(AUTH_TOKEN_KEY) || ''
}

export function saveAuth(token: string, user: AuthUser): void {
  // Session storage limits persistence to the current browser tab/session.
  // A production release should move to an HttpOnly, Secure, SameSite cookie flow.
  sessionStorage.setItem(AUTH_TOKEN_KEY, token)
  sessionStorage.setItem(AUTH_USER_KEY, JSON.stringify(user))
}

export function clearAuth(): void {
  sessionStorage.removeItem(AUTH_TOKEN_KEY)
  sessionStorage.removeItem(AUTH_USER_KEY)
}

export function getSavedUser(): AuthUser | null {
  try {
    return JSON.parse(sessionStorage.getItem(AUTH_USER_KEY) || 'null') as AuthUser | null
  } catch {
    clearAuth()
    return null
  }
}

export function saveCustomerState(slug: string, snapshot: CustomerSessionSnapshot): void {
  try {
    sessionStorage.setItem(`${CUSTOMER_STATE_PREFIX}${slug}`, JSON.stringify(snapshot))
  } catch {
    // Ignore storage quota errors cleanly.
  }
}

export function loadCustomerState(slug: string): CustomerSessionSnapshot | null {
  try {
    const raw = sessionStorage.getItem(`${CUSTOMER_STATE_PREFIX}${slug}`)
    return raw ? (JSON.parse(raw) as CustomerSessionSnapshot) : null
  } catch {
    sessionStorage.removeItem(`${CUSTOMER_STATE_PREFIX}${slug}`)
    return null
  }
}

export function clearCustomerState(slug: string): void {
  sessionStorage.removeItem(`${CUSTOMER_STATE_PREFIX}${slug}`)
}

function formatApiError(payload: { detail?: unknown; message?: unknown }, status: number): string {
  if (typeof payload.detail === 'string' && payload.detail.trim()) {
    return payload.detail
  }
  if (Array.isArray(payload.detail) && payload.detail.length > 0) {
    const messages = payload.detail
      .map((entry) => {
        if (typeof entry === 'string') return entry
        if (entry && typeof entry === 'object' && 'msg' in entry) {
          const item = entry as { msg?: unknown; loc?: unknown }
          const msg = typeof item.msg === 'string' ? item.msg : ''
          const loc = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : undefined
          if (loc && typeof loc === 'string' && loc !== 'body' && msg) {
            return `${loc.replace(/_/g, ' ')}: ${msg}`
          }
          return msg
        }
        return ''
      })
      .filter(Boolean)
    if (messages.length > 0) return messages.join(' · ')
  }
  if (typeof payload.message === 'string' && payload.message.trim()) {
    return payload.message
  }
  return `Request failed (${status})`
}

export async function api<T>(path: string, options: RequestInit = {}, authenticated = false): Promise<T> {
  const headers = new Headers(options.headers || {})
  if (options.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  if (authenticated) {
    const token = getToken()
    if (!token) throw new Error('Your session has expired. Please sign in again.')
    headers.set('Authorization', `Bearer ${token}`)
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: 'omit',
    cache: 'no-store',
  })
  const payload = await response.json().catch(() => ({})) as { detail?: unknown; message?: unknown }
  if (!response.ok) {
    if (response.status === 401 && authenticated) clearAuth()
    throw new Error(formatApiError(payload, response.status))
  }
  return payload as T
}

/** Fetch a short-lived, single-use ticket; never place the reusable JWT in a WebSocket URL. */
export async function getStaffWebSocketUrl(restaurantId: number): Promise<string> {
  const result = await api<{ ticket: string }>('/auth/staff/ws-ticket', { method: 'POST' }, true)
  const configuredBase = import.meta.env.VITE_WS_BASE_URL as string | undefined
  let base = configuredBase
  if (!base) {
    const resolved = new URL(API_BASE, window.location.origin)
    resolved.protocol = resolved.protocol === 'https:' ? 'wss:' : 'ws:'
    resolved.pathname = resolved.pathname.replace(/\/api\/?$/, '')
    base = resolved.toString().replace(/\/$/, '')
  }
  return `${base}/ws/staff/${restaurantId}?ticket=${encodeURIComponent(result.ticket)}`
}

export const money = (paise: number) => `₹${(paise / 100).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
