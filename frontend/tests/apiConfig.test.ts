import assert from 'node:assert/strict'
import test from 'node:test'
import { buildApiEndpointUrl, buildWebSocketOrigin, resolveApiConfig } from '../src/config/apiConfig.ts'
import { ApiError, formatRestaurantLoadError } from '../src/api.ts'

test('development defaults to localhost API when VITE_API_BASE_URL is omitted', () => {
  const cfg = resolveApiConfig({ DEV: true, PROD: false }, { protocol: 'http:', origin: 'http://localhost:5173' })
  assert.equal(cfg.configError, null)
  assert.equal(cfg.apiBase, 'http://localhost:8000/api')
  assert.equal(cfg.defaultRestaurantSlug, 'demo-cafe')
  assert.equal(buildApiEndpointUrl('/public/restaurants/demo-cafe', cfg), 'http://localhost:8000/api/public/restaurants/demo-cafe')
  assert.equal(buildWebSocketOrigin(cfg, 'http://localhost:5173'), 'ws://localhost:8000')
})

test('production rejects missing or localhost VITE_API_BASE_URL instead of breaking mobile/desktop visitors', () => {
  const missing = resolveApiConfig({ DEV: false, PROD: true }, { protocol: 'https:', origin: 'https://innova-hackathon-dine-flow.vercel.app' })
  assert.equal(missing.apiBase, '')
  assert.match(missing.configError || '', /VITE_API_BASE_URL/)

  const localhostProd = resolveApiConfig(
    { DEV: false, PROD: true, VITE_API_BASE_URL: 'http://localhost:8000/api' },
    { protocol: 'https:', origin: 'https://innova-hackathon-dine-flow.vercel.app' },
  )
  assert.equal(localhostProd.apiBase, '')
  assert.match(localhostProd.configError || '', /localhost/)
})

test('production upgrades plain http backend URL on https origin and derives wss WebSocket URL', () => {
  const cfg = resolveApiConfig(
    { DEV: false, PROD: true, VITE_API_BASE_URL: 'http://dineflow-api.onrender.com/api/' },
    { protocol: 'https:', origin: 'https://innova-hackathon-dine-flow.vercel.app' },
  )
  assert.equal(cfg.configError, null)
  assert.equal(cfg.apiBase, 'https://dineflow-api.onrender.com/api')
  assert.equal(buildApiEndpointUrl('public/restaurants/demo-cafe', cfg), 'https://dineflow-api.onrender.com/api/public/restaurants/demo-cafe')
  assert.equal(buildWebSocketOrigin(cfg, 'https://innova-hackathon-dine-flow.vercel.app'), 'wss://dineflow-api.onrender.com')
})

test('formatRestaurantLoadError classifies config, network, timeout, 404, and 5xx cleanly', () => {
  assert.match(
    formatRestaurantLoadError(new ApiError('missing url', 'config'), 'demo-cafe'),
    /VITE_API_BASE_URL/,
  )
  assert.match(
    formatRestaurantLoadError(new ApiError('Load failed', 'network'), 'demo-cafe'),
    /Unable to reach the restaurant server/,
  )
  assert.match(
    formatRestaurantLoadError(new ApiError('timed out', 'timeout'), 'demo-cafe'),
    /took too long to respond/,
  )
  assert.match(
    formatRestaurantLoadError(new ApiError('Not found', 'http', 404), 'bad-slug'),
    /Restaurant 'bad-slug' could not be found/,
  )
  assert.match(
    formatRestaurantLoadError(new ApiError('DB error', 'http', 503), 'demo-cafe'),
    /HTTP 503/,
  )
})
