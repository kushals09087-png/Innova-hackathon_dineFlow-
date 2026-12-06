import { useEffect, useRef, useState } from 'react'
import { getCustomerWebSocketUrl } from '../api'

export type CustomerRealtimeEvent = {
  type?: string
  order_id?: number
  item_id?: number
  order_status?: string
  item_status?: string
  request_id?: number
  request_type?: string
  status?: string
  assigned_waiter?: string | null
  table_number?: string
}

export function useCustomerRealtime(
  sessionId: number | null | undefined,
  enabled: boolean,
  onEvent: (event: CustomerRealtimeEvent) => void,
) {
  const [wsConnected, setWsConnected] = useState(false)
  const callbackRef = useRef(onEvent)

  useEffect(() => {
    callbackRef.current = onEvent
  }, [onEvent])

  useEffect(() => {
    if (!sessionId || !enabled) {
      setWsConnected(false)
      return
    }
    let closed = false
    let socket: WebSocket | null = null
    let retryTimer: number | null = null
    let keepaliveTimer: number | null = null
    let attempt = 0

    const connect = async () => {
      try {
        const wsUrl = await getCustomerWebSocketUrl(sessionId)
        if (closed) return
        socket = new WebSocket(wsUrl)
        socket.onopen = () => {
          attempt = 0
          setWsConnected(true)
          keepaliveTimer = window.setInterval(() => {
            if (socket?.readyState === WebSocket.OPEN) {
              socket.send('ping')
            }
          }, 25000)
        }
        socket.onmessage = ev => {
          try {
            const payload = JSON.parse(String(ev.data || '{}')) as CustomerRealtimeEvent
            callbackRef.current(payload)
          } catch {
            /* Ignore non-JSON frames cleanly. */
          }
        }
        socket.onerror = () => {
          setWsConnected(false)
        }
        socket.onclose = () => {
          setWsConnected(false)
          if (keepaliveTimer) {
            window.clearInterval(keepaliveTimer)
            keepaliveTimer = null
          }
          if (!closed) {
            const delay = Math.min(12000, 1500 * Math.pow(1.6, attempt))
            attempt += 1
            retryTimer = window.setTimeout(() => void connect(), delay)
          }
        }
      } catch {
        setWsConnected(false)
        if (!closed) {
          const delay = Math.min(15000, 2000 * Math.pow(1.6, attempt))
          attempt += 1
          retryTimer = window.setTimeout(() => void connect(), delay)
        }
      }
    }

    void connect()
    return () => {
      closed = true
      setWsConnected(false)
      if (retryTimer) window.clearTimeout(retryTimer)
      if (keepaliveTimer) window.clearInterval(keepaliveTimer)
      if (socket && socket.readyState === WebSocket.OPEN) {
        socket.close()
      }
    }
  }, [sessionId, enabled])

  return wsConnected
}
