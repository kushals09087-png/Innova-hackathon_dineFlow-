import { useEffect, useRef, useState } from 'react'
import { getStaffWebSocketUrl } from '../api'
import type { MealPeriodKey } from '../types'

export const MEAL_PERIOD_OPTIONS: { key: MealPeriodKey; label: string }[] = [
  { key: 'BREAKFAST', label: 'Breakfast' },
  { key: 'LUNCH', label: 'Lunch (Meals)' },
  { key: 'EVENING_SNACKS', label: 'Evening Snacks' },
  { key: 'DINNER', label: 'Dinner' },
]

export const KITCHEN_ALERT_REASONS = [
  'Ingredients unavailable',
  'Item temporarily out of stock',
  'Preparation not possible',
  'Item discontinued',
  'Other',
] as const

export function useStaffRealtime(restaurantId: number | undefined, enabled: boolean, onEvent: () => void): boolean {
  const [connected, setConnected] = useState(false)
  const callbackRef = useRef(onEvent)
  callbackRef.current = onEvent

  useEffect(() => {
    if (!restaurantId || !enabled) {
      setConnected(false)
      return
    }
    let cancelled = false
    let ws: WebSocket | null = null
    let retryTimer: number | undefined
    let attempt = 0

    const connect = () => {
      if (cancelled) return
      getStaffWebSocketUrl(restaurantId)
        .then(url => {
          if (cancelled) return
          const socket = new WebSocket(url)
          ws = socket
          socket.onopen = () => {
            attempt = 0
            if (!cancelled) setConnected(true)
          }
          socket.onmessage = () => callbackRef.current()
          socket.onerror = () => socket.close()
          socket.onclose = () => {
            if (cancelled) return
            setConnected(false)
            const delay = Math.min(15000, 2000 * (2 ** attempt))
            attempt = Math.min(attempt + 1, 4)
            retryTimer = window.setTimeout(connect, delay)
          }
        })
        .catch(() => {
          if (cancelled) return
          setConnected(false)
          const delay = Math.min(15000, 2000 * (2 ** attempt))
          attempt = Math.min(attempt + 1, 4)
          retryTimer = window.setTimeout(connect, delay)
        })
    }

    connect()
    return () => {
      cancelled = true
      setConnected(false)
      if (retryTimer) window.clearTimeout(retryTimer)
      ws?.close()
    }
  }, [restaurantId, enabled])

  return connected
}
