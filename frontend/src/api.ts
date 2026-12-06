import {
  buildApiEndpointUrl,
  buildWebSocketOrigin,
  DEFAULT_RESTAURANT_SLUG,
  resolveApiConfig,
} from './config/apiConfig.ts'
import type { AuthUser, DiningSession, MenuItem } from './types'

export { DEFAULT_RESTAURANT_SLUG }

export type ApiErrorKind = 'config' | 'network' | 'timeout' | 'http'

export class ApiError extends Error {
  readonly kind: ApiErrorKind
  readonly status?: number
  readonly retryable: boolean

  constructor(message: string, kind: ApiErrorKind, status?: number, retryable = true) {
    super(message)
    this.name = 'ApiError'
    this.kind = kind
    this.status = status
    this.retryable = retryable
  }
}

export function formatRestaurantLoadError(err: unknown, slug: string): string {
  if (err instanceof ApiError) {
    if (err.kind === 'config') {
      return 'Server connection is not configured yet for this live deployment. Please contact site support or configure VITE_API_BASE_URL.'
    }
    if (err.kind === 'network') {
      return 'Unable to reach the restaurant server right now. Check your internet connection or verify that the live backend API is running and accessible.'
    }
    if (err.kind === 'timeout') {
      return 'The restaurant server took too long to respond. Please check your connection and try again.'
    }
    if (err.status === 404) {
      return `Restaurant '${slug}' could not be found or is inactive. Please verify your QR link.`
    }
    if (err.status && err.status >= 500) {
      return `The restaurant backend or database returned an unexpected error (HTTP ${err.status}). Please try again shortly.`
    }
    return err.message
  }
  const msg = err instanceof Error ? err.message : ''
  return msg || 'Please check your connection and try again.'
}

const AUTH_TOKEN_KEY = 'dineflow_token'
const AUTH_USER_KEY = 'dineflow_user'
const CUSTOMER_STATE_PREFIX = 'dineflow_customer_state:'
const GUEST_TOKEN_KEY = 'dineflow_guest_token:v1'
const GUEST_PREFS_CACHE_KEY = 'dineflow_guest_prefs_cache:v1'

export function getOrCreateGuestToken(): string {
  if (typeof window === 'undefined') return 'ssr-guest-token'
  try {
    const existing = window.sessionStorage.getItem(GUEST_TOKEN_KEY)
    if (existing && /^[A-Za-z0-9_-]{12,64}$/.test(existing)) {
      return existing
    }
    const generated = (
      window.crypto?.randomUUID?.().replace(/-/g, '')
      || `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 14)}`
    )
    window.sessionStorage.setItem(GUEST_TOKEN_KEY, generated)
    return generated
  } catch {
    return `fallback_${Date.now().toString(36)}`
  }
}

export function rotateGuestToken(): void {
  if (typeof window === 'undefined') return
  try {
    window.sessionStorage.removeItem(GUEST_TOKEN_KEY)
    window.sessionStorage.removeItem(GUEST_PREFS_CACHE_KEY)
  } catch {
    /* ignore storage cleanup errors */
  }
}

export function saveGuestPrefsCache(prefs: unknown): void {
  if (typeof window === 'undefined') return
  try {
    window.sessionStorage.setItem(GUEST_PREFS_CACHE_KEY, JSON.stringify(prefs))
  } catch {
    /* ignore quota errors */
  }
}

export function loadGuestPrefsCache<T>(): T | null {
  if (typeof window === 'undefined') return null
  try {
    const raw = window.sessionStorage.getItem(GUEST_PREFS_CACHE_KEY)
    return raw ? (JSON.parse(raw) as T) : null
  } catch {
    return null
  }
}

export type CartLineSnapshot = {
  key: string
  menuItemId: number
  variantId: number | null
  variantLabel: string
  unitPricePaise: number | null
  quantity: number
}

export type CustomerSessionSnapshot = {
  customerName: string
  tableNumber: string
  session: DiningSession
  foodType: 'VEG' | 'NON_VEG'
  focusView?: 'VEG' | 'NON_VEG' | 'BEVERAGES' | 'DESSERTS'
  phase: 'categories' | 'menu'
  cart: Record<string, number>
  cartVariants?: Record<string, { itemId: number; variantId: number | null; variantLabel: string; unitPricePaise: number | null }>
  itemCatalog: Record<number, MenuItem>
  waiterRequestId: number | null
  waiterRequestSent: boolean
  waiterStatus: string
}

export function cartKey(menuItemId: number, variantId: number | null = null): string {
  return `${menuItemId}:${variantId ?? 0}`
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

const inflightGetRequests = new Map<string, Promise<unknown>>()

export async function api<T>(path: string, options: RequestInit = {}, authenticated = false): Promise<T> {
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    throw new ApiError('You appear to be offline. Please check your internet connection and retry.', 'network', undefined, true)
  }

  const runtimeConfig = resolveApiConfig()
  if (runtimeConfig.configError) {
    throw new ApiError(runtimeConfig.configError, 'config', undefined, false)
  }

  const endpointUrl = buildApiEndpointUrl(path, runtimeConfig)

  const headers = new Headers(options.headers || {})
  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  if (authenticated) {
    const token = getToken()
    if (!token) throw new ApiError('Your session has expired. Please sign in again.', 'http', 401, false)
    headers.set('Authorization', `Bearer ${token}`)
  }

  const method = (options.method || 'GET').toUpperCase()
  const canCoalesce = method === 'GET' && !options.signal
  const guestHdr = headers.get('X-Guest-Token') || ''
  const authKey = authenticated ? getToken().slice(-12) : 'anon'
  const coalesceKey = `${method}:${authKey}:${guestHdr}:${endpointUrl}`

  if (canCoalesce) {
    const existing = inflightGetRequests.get(coalesceKey)
    if (existing) {
      return existing as Promise<T>
    }
  }

  const runFetch = async (): Promise<T> => {
    const timeoutController = new AbortController()
    const callerSignal = options.signal
    const onCallerAbort = () => timeoutController.abort()
    if (callerSignal) {
      if (callerSignal.aborted) {
        timeoutController.abort()
      } else {
        callerSignal.addEventListener('abort', onCallerAbort, { once: true })
      }
    }
    const timeoutId = typeof window !== 'undefined'
      ? window.setTimeout(() => timeoutController.abort(), 15_000)
      : null

    try {
      const response = await fetch(endpointUrl, {
        ...options,
        signal: timeoutController.signal,
        headers,
        credentials: 'omit',
        cache: 'no-store',
      })
      const payload = await response.json().catch(() => ({})) as { detail?: unknown; message?: unknown }
      if (!response.ok) {
        if (response.status === 401 && authenticated) clearAuth()
        throw new ApiError(
          formatApiError(payload, response.status),
          'http',
          response.status,
          response.status >= 500 || response.status === 429,
        )
      }
      return payload as T
    } catch (err) {
      if (err instanceof ApiError) {
        throw err
      }
      if ((err as { name?: string })?.name === 'AbortError') {
        if (callerSignal?.aborted) {
          throw err
        }
        throw new ApiError('Request timed out. Please check your connection and try again.', 'timeout', undefined, true)
      }
      const rawMsg = err instanceof Error ? err.message : ''
      if (
        err instanceof TypeError
        || /load failed|failed to fetch|networkerror|network request failed/i.test(rawMsg)
      ) {
        throw new ApiError(
          'Unable to reach the restaurant server. Please check your internet connection and verify backend availability.',
          'network',
          undefined,
          true,
        )
      }
      throw new ApiError(rawMsg || 'Network connection failed.', 'network', undefined, true)
    } finally {
      if (timeoutId !== null && typeof window !== 'undefined') window.clearTimeout(timeoutId)
      if (callerSignal) callerSignal.removeEventListener('abort', onCallerAbort)
    }
  }

  if (!canCoalesce) {
    return runFetch()
  }

  const pending = runFetch().finally(() => {
    inflightGetRequests.delete(coalesceKey)
  })
  inflightGetRequests.set(coalesceKey, pending)
  return pending
}

export async function uploadFormData<T>(path: string, formData: FormData): Promise<T> {
  return api<T>(path, { method: 'POST', body: formData }, true)
}

export function resolveMediaUrl(imageUrl?: string | null): string | null {
  if (!imageUrl) return null
  if (imageUrl.startsWith('http://') || imageUrl.startsWith('https://')) {
    return imageUrl
  }
  if (imageUrl.startsWith('/api/')) {
    const config = resolveApiConfig()
    if (!config.apiBase) return imageUrl
    const resolved = new URL(config.apiBase, typeof window !== 'undefined' ? window.location.origin : 'http://localhost:5173')
    return `${resolved.origin}${imageUrl}`
  }
  return imageUrl
}

/** Fetch a short-lived, single-use ticket; never place the reusable JWT in a WebSocket URL. */
export async function getStaffWebSocketUrl(restaurantId: number): Promise<string> {
  const result = await api<{ ticket: string }>('/auth/staff/ws-ticket', { method: 'POST' }, true)
  const base = buildWebSocketOrigin()
  return `${base}/ws/staff/${restaurantId}?ticket=${encodeURIComponent(result.ticket)}`
}

/** Fetch a short-lived single-use WebSocket ticket for customer LiveTrack & QuickAssist. */
export async function getCustomerWebSocketUrl(sessionId: number): Promise<string> {
  const result = await api<{ ticket: string }>(`/customer/ws-ticket?session_id=${sessionId}`, { method: 'POST' }, true)
  const base = buildWebSocketOrigin()
  return `${base}/ws/customer/${sessionId}?ticket=${encodeURIComponent(result.ticket)}`
}

export const money = (paise: number | null | undefined) => {
  if (paise === null || paise === undefined) return 'Price to be confirmed'
  return `₹${(paise / 100).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

/** Divide an integer paise total equally, assigning remainder paise to the final share. */
export function distributeEqualPaise(totalPaise: number, count: number): number[] {
  const safeCount = Math.max(1, Math.floor(count))
  const safeTotal = Math.max(0, Math.round(totalPaise))
  const base = Math.floor(safeTotal / safeCount)
  const remainder = safeTotal % safeCount
  const shares = Array.from({ length: safeCount }, () => base)
  shares[shares.length - 1] += remainder
  return shares
}

/** Distribute a target total proportionally by weights, assigning remainder paise to the final share. */
export function distributeByWeightsPaise(totalPaise: number, weights: number[]): number[] {
  const safeTotal = Math.max(0, Math.round(totalPaise))
  if (weights.length === 0) return []
  const sumWeights = weights.reduce((acc, w) => acc + Math.max(0, w), 0)
  if (sumWeights <= 0) return distributeEqualPaise(safeTotal, weights.length)
  const rawShares = weights.map(w => Math.floor((safeTotal * Math.max(0, w)) / sumWeights))
  const diff = safeTotal - rawShares.reduce((acc, s) => acc + s, 0)
  rawShares[rawShares.length - 1] += diff
  return rawShares
}

/** Calculate GST & total paise matching backend `money.compute_tax_breakdown`. */
export function computeTaxBreakdownPaise(
  subtotalPaise: number,
  discountPaise: number,
  chargePaise: number,
  cgstBps: number,
  sgstBps: number,
  taxInclusive: boolean,
): { taxablePaise: number; cgstPaise: number; sgstPaise: number; totalPaise: number } {
  const net = Math.max(0, Math.round(subtotalPaise) - Math.round(discountPaise) + Math.round(chargePaise))
  const totalBps = Math.max(0, cgstBps) + Math.max(0, sgstBps)
  if (taxInclusive) {
    if (totalBps > 0 && net > 0) {
      const totalTax = Math.floor((net * totalBps + Math.floor((10000 + totalBps) / 2)) / (10000 + totalBps))
      const cgstPaise = Math.floor((totalTax * cgstBps + Math.floor(totalBps / 2)) / totalBps)
      const sgstPaise = totalTax - cgstPaise
      return { taxablePaise: net - totalTax, cgstPaise, sgstPaise, totalPaise: net }
    }
    return { taxablePaise: net, cgstPaise: 0, sgstPaise: 0, totalPaise: net }
  }
  const cgstPaise = Math.floor((net * cgstBps + 5000) / 10000)
  const sgstPaise = Math.floor((net * sgstBps + 5000) / 10000)
  return { taxablePaise: net, cgstPaise, sgstPaise, totalPaise: net + cgstPaise + sgstPaise }
}
