"""Idempotent local schema column upgrade helper for development SQLite upgrades.

Preserves all existing restaurants, customers, orders, reviews, and invoices when upgrading
an existing SQLite file from an earlier DineFlow release without resetting data.
PostgreSQL deployments should apply numbered SQL scripts in `database/migrations/`.
"""
from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


_COLUMN_PATCHES: list[tuple[str, str, str]] = [
    ("restaurants", "hide_unavailable_items", "BOOLEAN NOT NULL DEFAULT 0"),
    ("restaurant_tax_configs", "tax_inclusive", "BOOLEAN NOT NULL DEFAULT 0"),
    ("menu_items", "slug", "VARCHAR(160) NOT NULL DEFAULT ''"),
    ("menu_items", "spice_profile", "VARCHAR(64) NOT NULL DEFAULT ''"),
    ("menu_items", "is_chef_signature", "BOOLEAN NOT NULL DEFAULT 0"),
    ("order_items", "variant_id", "INTEGER"),
    ("order_items", "variant_label_snapshot", "VARCHAR(80) NOT NULL DEFAULT ''"),
    ("invoices", "tax_inclusive_snapshot", "BOOLEAN NOT NULL DEFAULT 0"),
    ("invoice_items", "variant_label_snapshot", "VARCHAR(80) NOT NULL DEFAULT ''"),
]


def ensure_additive_columns(engine: Engine) -> list[str]:
    """Ensure additive columns introduced in migration 0008 exist on existing databases."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    applied: list[str] = []

    with engine.begin() as conn:
        for table, column, ddl in _COLUMN_PATCHES:
            if table not in existing_tables:
                continue
            cols = {c["name"] for c in inspector.get_columns(table)}
            if column not in cols:
                col_ddl = ddl.replace("DEFAULT 0", "DEFAULT FALSE") if engine.dialect.name == "postgresql" else ddl
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {col_ddl}"))
                applied.append(f"{table}.{column}")

        if "menu_items" in existing_tables:
            indexes = {idx["name"] for idx in inspector.get_indexes("menu_items")}
            if "uq_menu_item_restaurant_slug" not in indexes:
                conn.execute(
                    text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS uq_menu_item_restaurant_slug "
                        "ON menu_items (restaurant_id, slug) WHERE slug != ''"
                    )
                )
    return applied
