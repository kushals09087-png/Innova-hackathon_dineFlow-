"""Lightweight versioned response cache & ETag support for public restaurant/menu endpoints."""
from __future__ import annotations

import hashlib
import threading
import time
from collections import OrderedDict
from typing import Any

_LOCK = threading.Lock()
_VERSIONS: dict[int, int] = {}
_MENU_CACHE: OrderedDict[tuple[Any, ...], tuple[float, str, dict]] = OrderedDict()
_MAX_CACHE_ENTRIES = 256
_DEFAULT_TTL_SECONDS = 20.0


def bump_restaurant_menu_version(restaurant_id: int) -> None:
    """Increment version stamp on any menu/schedule/profile/review mutation."""
    with _LOCK:
        _VERSIONS[restaurant_id] = _VERSIONS.get(restaurant_id, 0) + 1
        stale = [k for k in _MENU_CACHE if k[0] == restaurant_id]
        for k in stale:
            _MENU_CACHE.pop(k, None)


def clear_all_caches() -> None:
    """Clear in-memory response cache and version counters (used between isolated tests)."""
    with _LOCK:
        _VERSIONS.clear()
        _MENU_CACHE.clear()


def get_restaurant_menu_version(restaurant_id: int) -> int:
    with _LOCK:
        return _VERSIONS.get(restaurant_id, 0)


def compute_etag(parts: str) -> str:
    digest = hashlib.sha256(parts.encode("utf-8")).hexdigest()[:24]
    return f'W/"{digest}"'


def etag_matches(header_value: str | None, etag: str) -> bool:
    if not header_value:
        return False
    return header_value.strip() == "*" or etag in {part.strip() for part in header_value.split(",")}


def get_cached_menu_payload(cache_key: tuple[Any, ...]) -> tuple[str, dict] | None:
    now = time.monotonic()
    with _LOCK:
        hit = _MENU_CACHE.get(cache_key)
        if not hit:
            return None
        expires_at, etag, payload = hit
        if now >= expires_at:
            _MENU_CACHE.pop(cache_key, None)
            return None
        _MENU_CACHE.move_to_end(cache_key)
        return etag, payload


def store_cached_menu_payload(
    cache_key: tuple[Any, ...], etag: str, payload: dict, ttl_seconds: float = _DEFAULT_TTL_SECONDS
) -> None:
    expires_at = time.monotonic() + max(1.0, min(ttl_seconds, 60.0))
    with _LOCK:
        _MENU_CACHE[cache_key] = (expires_at, etag, payload)
        _MENU_CACHE.move_to_end(cache_key)
        while len(_MENU_CACHE) > _MAX_CACHE_ENTRIES:
            _MENU_CACHE.popitem(last=False)
