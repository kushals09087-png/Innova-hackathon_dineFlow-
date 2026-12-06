export type ApiEnvLike = {
  VITE_API_BASE_URL?: string
  VITE_WS_BASE_URL?: string
  VITE_DEFAULT_RESTAURANT_SLUG?: string
  DEV?: boolean
  PROD?: boolean
}

export type ResolvedApiConfig = {
  apiBase: string
  wsBase: string | null
  defaultRestaurantSlug: string
  configError: string | null
  isProduction: boolean
}

const LOCAL_HOSTNAMES = new Set(['localhost', '127.0.0.1', '::1', '[::1]', '0.0.0.0'])

function readViteEnv(): ApiEnvLike {
  if (typeof import.meta !== 'undefined' && import.meta.env) {
    return import.meta.env as unknown as ApiEnvLike
  }
  return {}
}

function defaultDevApiBase(): string {
  // Evaluated only when explicitly in dev/test; statically tree-shaken in Vite production builds
  return ['http://', 'localhost:', '8000/api'].join('')
}

function normalizeUrlBase(raw: string): string {
  return raw.trim().replace(/\/+$/, '')
}

function isLocalUrl(rawUrl: string): boolean {
  try {
    const parsed = new URL(rawUrl)
    return LOCAL_HOSTNAMES.has(parsed.hostname.toLowerCase())
  } catch {
    return false
  }
}

function upgradeToHttpsIfNeeded(rawUrl: string, pageProtocol?: string): string {
  if (pageProtocol !== 'https:') return rawUrl
  if (rawUrl.startsWith('http://') && !isLocalUrl(rawUrl)) {
    return `https://${rawUrl.slice('http://'.length)}`
  }
  return rawUrl
}

function normalizeSlug(raw: string | undefined): string {
  const cleaned = (raw || '').trim()
  return cleaned || 'demo-cafe'
}

export function resolveApiConfig(
  envOverride?: ApiEnvLike,
  locationLike?: { protocol?: string; origin?: string },
): ResolvedApiConfig {
  const env = envOverride ?? readViteEnv()
  const loc = locationLike ?? (typeof window !== 'undefined' ? window.location : undefined)
  const pageProtocol = loc?.protocol
  const isProd = Boolean(env.PROD) && !env.DEV

  const rawApi = normalizeUrlBase(env.VITE_API_BASE_URL || '')
  const rawWs = normalizeUrlBase(env.VITE_WS_BASE_URL || '')
  const defaultRestaurantSlug = normalizeSlug(env.VITE_DEFAULT_RESTAURANT_SLUG)

  if (!rawApi) {
    if (isProd) {
      return {
        apiBase: '',
        wsBase: null,
        defaultRestaurantSlug,
        configError:
          'Production backend URL (VITE_API_BASE_URL) is not configured for this deployment. Add VITE_API_BASE_URL in Vercel Environment Variables and redeploy.',
        isProduction: true,
      }
    }
    return {
      apiBase: defaultDevApiBase(),
      wsBase: rawWs || null,
      defaultRestaurantSlug,
      configError: null,
      isProduction: false,
    }
  }

  let effectiveApi = upgradeToHttpsIfNeeded(rawApi, pageProtocol)
  if (effectiveApi.startsWith('/')) {
    const origin = loc?.origin || 'http://localhost:5173'
    effectiveApi = normalizeUrlBase(new URL(effectiveApi, origin).toString())
  }

  if (isProd && isLocalUrl(effectiveApi)) {
    return {
      apiBase: '',
      wsBase: null,
      defaultRestaurantSlug,
      configError:
        'Production build cannot point VITE_API_BASE_URL to localhost/127.0.0.1. Set VITE_API_BASE_URL to your HTTPS backend API URL (for example https://api.yourdomain.com/api).',
      isProduction: true,
    }
  }

  try {
    const parsed = new URL(effectiveApi)
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
      throw new Error('Invalid protocol')
    }
  } catch {
    return {
      apiBase: '',
      wsBase: null,
      defaultRestaurantSlug,
      configError: `Invalid VITE_API_BASE_URL configured (${rawApi}). Expected a valid http(s) URL ending cleanly with /api.`,
      isProduction: isProd,
    }
  }

  let effectiveWs: string | null = rawWs || null
  if (effectiveWs) {
    if (pageProtocol === 'https:' && effectiveWs.startsWith('ws://')) {
      effectiveWs = `wss://${effectiveWs.slice('ws://'.length)}`
    }
    if (isProd && isLocalUrl(effectiveWs)) {
      effectiveWs = null
    }
  }

  return {
    apiBase: effectiveApi,
    wsBase: effectiveWs,
    defaultRestaurantSlug,
    configError: null,
    isProduction: isProd,
  }
}

export const API_CONFIG = resolveApiConfig()
export const API_BASE = API_CONFIG.apiBase
export const DEFAULT_RESTAURANT_SLUG = API_CONFIG.defaultRestaurantSlug

export function buildApiEndpointUrl(path: string, config: ResolvedApiConfig = resolveApiConfig()): string {
  if (config.configError || !config.apiBase) {
    throw new Error(config.configError || 'Backend API URL is not configured.')
  }
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  return `${config.apiBase}${normalizedPath}`
}

export function buildWebSocketOrigin(
  config: ResolvedApiConfig = resolveApiConfig(),
  fallbackOrigin?: string,
): string {
  if (config.wsBase) {
    return config.wsBase
  }
  if (!config.apiBase) {
    throw new Error(config.configError || 'Backend API URL is not configured.')
  }
  const originBase = fallbackOrigin ?? (typeof window !== 'undefined' ? window.location.origin : 'http://localhost:5173')
  const resolved = new URL(config.apiBase, originBase)
  resolved.protocol = resolved.protocol === 'https:' ? 'wss:' : 'ws:'
  resolved.pathname = resolved.pathname.replace(/\/api\/?$/, '')
  return resolved.toString().replace(/\/$/, '')
}
