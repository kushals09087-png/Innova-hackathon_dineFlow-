"""Shared table identifier normalization and multi-tenant resolution helpers.

Allows guests to enter natural numbers like `1`, `2`, `3` or formatted identifiers like
`01`, `02`, `10`, `T1`, resolving only to active tables configured for the target restaurant.
"""
from __future__ import annotations

import re

from sqlalchemy.orm import Session

from .models import DiningTable

_PREFIX_NUM_RE = re.compile(r"^([A-Z-]+?)0*(\d+)$")


def normalise_table_input(raw: str | None) -> str:
    """Trim whitespace and normalize case while preserving configured formatting characters."""
    if not raw:
        return ""
    cleaned = raw.strip().upper()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


def _canonical_numeric_tuple(value: str) -> tuple[str, int] | None:
    """Return canonical numeric identity so `1`, `01`, `001` or `T1`/`T01` compare cleanly."""
    cleaned = normalise_table_input(value)
    if not cleaned:
        return None
    if cleaned.isascii() and cleaned.isdigit():
        return ("", int(cleaned))
    match = _PREFIX_NUM_RE.fullmatch(cleaned)
    if match:
        prefix, num_part = match.groups()
        return (prefix, int(num_part))
    return None


def resolve_restaurant_table(
    db: Session, restaurant_id: int, raw_table_number: str | None
) -> DiningTable | None:
    """Resolve user input against active `DiningTable` records for a single restaurant."""
    cleaned = normalise_table_input(raw_table_number)
    if not cleaned or len(cleaned) > 24:
        return None

    # 1. Exact case-insensitive match within the specified restaurant
    exact = (
        db.query(DiningTable)
        .filter_by(restaurant_id=restaurant_id, table_number=cleaned, is_active=True)
        .first()
    )
    if exact is not None:
        return exact

    # 2. Canonical numeric match (`1` <-> `01` <-> `001`, `T1` <-> `T01`)
    target_canon = _canonical_numeric_tuple(cleaned)
    if target_canon is None:
        return None

    active_tables = (
        db.query(DiningTable)
        .filter_by(restaurant_id=restaurant_id, is_active=True)
        .order_by(DiningTable.id.asc())
        .all()
    )
    for table in active_tables:
        candidate = _canonical_numeric_tuple(table.table_number)
        if candidate is not None and candidate == target_canon:
            return table

    return None
