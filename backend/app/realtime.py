from __future__ import annotations

import asyncio
import hashlib
import secrets
import time
from collections import defaultdict
from dataclasses import dataclass

from fastapi import WebSocket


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
    """One-use, 30-second WebSocket tickets; avoids putting reusable JWTs in URLs."""

    def __init__(self, ttl_seconds: int = 30) -> None:
        self.ttl_seconds = ttl_seconds
        self._tickets: dict[str, WSTicket] = {}
        self._lock = asyncio.Lock()

    async def issue(self, staff_id: int, restaurant_id: int, role: str) -> str:
        raw = secrets.token_urlsafe(32)
        digest = hashlib.sha256(raw.encode()).hexdigest()
        async with self._lock:
            self._purge()
            self._tickets[digest] = WSTicket(
                staff_id, restaurant_id, role, time.monotonic() + self.ttl_seconds
            )
        return raw

    async def consume(self, raw: str, restaurant_id: int) -> WSTicket | None:
        digest = hashlib.sha256(raw.encode()).hexdigest()
        async with self._lock:
            ticket = self._tickets.pop(digest, None)
            self._purge()
        if (
            not ticket
            or ticket.expires_at < time.monotonic()
            or ticket.restaurant_id != restaurant_id
        ):
            return None
        return ticket

    def _purge(self) -> None:
        now = time.monotonic()
        expired = [key for key, ticket in self._tickets.items() if ticket.expires_at < now]
        for key in expired:
            self._tickets.pop(key, None)


class CustomerWSTicketStore:
    """One-use, 30-second WebSocket tickets scoped to a customer's dining session."""

    def __init__(self, ttl_seconds: int = 30) -> None:
        self.ttl_seconds = ttl_seconds
        self._tickets: dict[str, CustomerWSTicket] = {}
        self._lock = asyncio.Lock()

    async def issue(self, customer_id: int, session_id: int, restaurant_id: int) -> str:
        raw = secrets.token_urlsafe(32)
        digest = hashlib.sha256(raw.encode()).hexdigest()
        async with self._lock:
            self._purge()
            self._tickets[digest] = CustomerWSTicket(
                customer_id=customer_id,
                session_id=session_id,
                restaurant_id=restaurant_id,
                expires_at=time.monotonic() + self.ttl_seconds,
            )
        return raw

    async def consume(self, raw: str, session_id: int) -> CustomerWSTicket | None:
        digest = hashlib.sha256(raw.encode()).hexdigest()
        async with self._lock:
            ticket = self._tickets.pop(digest, None)
            self._purge()
        if (
            not ticket
            or ticket.expires_at < time.monotonic()
            or ticket.session_id != session_id
        ):
            return None
        return ticket

    def _purge(self) -> None:
        now = time.monotonic()
        expired = [key for key, ticket in self._tickets.items() if ticket.expires_at < now]
        for key in expired:
            self._tickets.pop(key, None)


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
