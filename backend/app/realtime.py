from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict
from dataclasses import dataclass

from fastapi import WebSocket

from .config import settings


def _sign_ws_payload(payload: dict) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    body = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(settings.secret_key.encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()
    return f"dfws.{body}.{sig}"


def _verify_ws_payload(token: str) -> dict | None:
    if not token or not token.startswith("dfws."):
        return None
    parts = token.split(".")
    if len(parts) != 3:
        return None
    _, body, sig = parts
    expected = hmac.new(settings.secret_key.encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    padding = "=" * (-len(body) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(f"{body}{padding}").decode("utf-8"))
    except Exception:
        return None
    if not isinstance(payload, dict) or float(payload.get("exp", 0)) < time.time():
        return None
    return payload


@dataclass(frozen=True)
class WSTicket:
    staff_id: int
    restaurant_id: int
    role: str
    expires_at: float


@dataclass(frozen=True)
class CustomerWSTicket:
    customer_id: int
    session_id: int
    restaurant_id: int
    expires_at: float


class WSTicketStore:
    """Short-lived, signed, anti-replay WebSocket tickets safe across serverless instances."""

    def __init__(self, ttl_seconds: int = 30) -> None:
        self.ttl_seconds = ttl_seconds
        self._spent: dict[str, float] = {}
        self._lock = asyncio.Lock()

    async def issue(self, staff_id: int, restaurant_id: int, role: str) -> str:
        exp = time.time() + self.ttl_seconds
        payload = {
            "t": "staff",
            "sid": int(staff_id),
            "rid": int(restaurant_id),
            "r": str(role),
            "exp": exp,
            "jti": secrets.token_urlsafe(16),
        }
        return _sign_ws_payload(payload)

    async def consume(self, raw: str, restaurant_id: int) -> WSTicket | None:
        payload = _verify_ws_payload(raw)
        if not payload or payload.get("t") != "staff" or int(payload.get("rid", -1)) != restaurant_id:
            return None
        jti = str(payload.get("jti") or "")
        exp = float(payload.get("exp", 0))
        if not jti:
            return None
        async with self._lock:
            self._purge()
            if jti in self._spent:
                return None
            self._spent[jti] = exp
        return WSTicket(
            staff_id=int(payload["sid"]),
            restaurant_id=int(payload["rid"]),
            role=str(payload["r"]),
            expires_at=exp,
        )

    def _purge(self) -> None:
        now = time.time()
        expired = [key for key, exp in self._spent.items() if exp < now]
        for key in expired:
            self._spent.pop(key, None)


class CustomerWSTicketStore:
    """Short-lived, signed, anti-replay WebSocket tickets scoped to a customer dining session."""

    def __init__(self, ttl_seconds: int = 30) -> None:
        self.ttl_seconds = ttl_seconds
        self._spent: dict[str, float] = {}
        self._lock = asyncio.Lock()

    async def issue(self, customer_id: int, session_id: int, restaurant_id: int) -> str:
        exp = time.time() + self.ttl_seconds
        payload = {
            "t": "cust",
            "cid": int(customer_id),
            "sid": int(session_id),
            "rid": int(restaurant_id),
            "exp": exp,
            "jti": secrets.token_urlsafe(16),
        }
        return _sign_ws_payload(payload)

    async def consume(self, raw: str, session_id: int) -> CustomerWSTicket | None:
        payload = _verify_ws_payload(raw)
        if not payload or payload.get("t") != "cust" or int(payload.get("sid", -1)) != session_id:
            return None
        jti = str(payload.get("jti") or "")
        exp = float(payload.get("exp", 0))
        if not jti:
            return None
        async with self._lock:
            self._purge()
            if jti in self._spent:
                return None
            self._spent[jti] = exp
        return CustomerWSTicket(
            customer_id=int(payload["cid"]),
            session_id=int(payload["sid"]),
            restaurant_id=int(payload["rid"]),
            expires_at=exp,
        )

    def _purge(self) -> None:
        now = time.time()
        expired = [key for key, exp in self._spent.items() if exp < now]
        for key in expired:
            self._spent.pop(key, None)


class StaffConnectionManager:
    """Single-process WebSocket broadcaster for the MVP.

    For multiple API replicas, use Redis Pub/Sub or a durable message broker.
    Persisted database records remain the source of truth; clients also poll.
    """

    def __init__(self) -> None:
        self.connections: dict[int, dict[WebSocket, tuple[str, int | None]]] = defaultdict(dict)
        self._lock = asyncio.Lock()

    async def connect(
        self, restaurant_id: int, role: str, websocket: WebSocket, staff_id: int | None = None
    ) -> None:
        await websocket.accept()
        async with self._lock:
            self.connections[restaurant_id][websocket] = (role, staff_id)

    async def disconnect(self, restaurant_id: int, websocket: WebSocket) -> None:
        async with self._lock:
            connections = self.connections.get(restaurant_id)
            if connections is not None:
                connections.pop(websocket, None)
                if not connections:
                    self.connections.pop(restaurant_id, None)

    async def close_staff(self, restaurant_id: int, staff_id: int, code: int = 1008) -> None:
        async with self._lock:
            targets = [
                ws
                for ws, (_, sid) in self.connections.get(restaurant_id, {}).items()
                if sid == staff_id
            ]
        for ws in targets:
            try:
                await ws.close(code=code)
            except Exception:
                pass
            await self.disconnect(restaurant_id, ws)

    async def broadcast(
        self, restaurant_id: int, payload: dict, roles: set[str] | None = None
    ) -> None:
        async with self._lock:
            recipients = [
                websocket
                for websocket, (role, _) in self.connections.get(restaurant_id, {}).items()
                if roles is None or role in roles
            ]
        if not recipients:
            return

        async def _send(websocket: WebSocket) -> WebSocket | None:
            try:
                await asyncio.wait_for(websocket.send_json(payload), timeout=2.0)
                return None
            except Exception:
                return websocket

        results = await asyncio.gather(*(_send(ws) for ws in recipients))
        for websocket in results:
            if websocket is not None:
                await self.disconnect(restaurant_id, websocket)


class CustomerConnectionManager:
    """Session-scoped WebSocket broadcaster for LiveTrack & QuickAssist customer updates."""

    def __init__(self) -> None:
        self.connections: dict[int, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, session_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self.connections[session_id].add(websocket)

    async def disconnect(self, session_id: int, websocket: WebSocket) -> None:
        async with self._lock:
            sockets = self.connections.get(session_id)
            if sockets is not None:
                sockets.discard(websocket)
                if not sockets:
                    self.connections.pop(session_id, None)

    async def close_session(self, session_id: int, code: int = 1000) -> None:
        async with self._lock:
            targets = list(self.connections.pop(session_id, ()))
        for ws in targets:
            try:
                await ws.close(code=code)
            except Exception:
                pass

    async def broadcast(self, session_id: int, payload: dict) -> None:
        async with self._lock:
            recipients = list(self.connections.get(session_id, ()))
        if not recipients:
            return

        async def _send(websocket: WebSocket) -> WebSocket | None:
            try:
                await asyncio.wait_for(websocket.send_json(payload), timeout=2.0)
                return None
            except Exception:
                return websocket

        results = await asyncio.gather(*(_send(ws) for ws in recipients))
        for websocket in results:
            if websocket is not None:
                await self.disconnect(session_id, websocket)


staff_hub = StaffConnectionManager()
ws_tickets = WSTicketStore()
customer_hub = CustomerConnectionManager()
customer_ws_tickets = CustomerWSTicketStore()
