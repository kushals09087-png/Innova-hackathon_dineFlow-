"""Idempotent local schema upgrade helper for development SQLite & PostgreSQL databases.

Preserves all existing restaurants, customers, orders, reviews, and invoices when upgrading
an existing SQLite file from an earlier DineFlow release without resetting data.
PostgreSQL deployments should apply numbered SQL scripts in `database/migrations/`.
"""
from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


_COLUMN_PATCHES: list[tuple[str, str, str]] = [
    ("restaurants", "display_name", "VARCHAR(160) NOT NULL DEFAULT ''"),
    ("restaurants", "timezone", "VARCHAR(64) NOT NULL DEFAULT 'Asia/Kolkata'"),
    ("restaurants", "hide_unavailable_items", "BOOLEAN NOT NULL DEFAULT 0"),
    ("restaurant_tax_configs", "tax_inclusive", "BOOLEAN NOT NULL DEFAULT 0"),
    ("menu_items", "slug", "VARCHAR(160) NOT NULL DEFAULT ''"),
    ("menu_items", "spice_profile", "VARCHAR(64) NOT NULL DEFAULT ''"),
    ("menu_items", "is_chef_signature", "BOOLEAN NOT NULL DEFAULT 0"),
    ("menu_items", "availability_status", "VARCHAR(20) NOT NULL DEFAULT 'DRAFT'"),
    ("menu_items", "is_archived", "BOOLEAN NOT NULL DEFAULT 0"),
    ("menu_items", "archived_at", "DATETIME"),
    ("menu_items", "archived_by_staff_id", "INTEGER"),
    ("menu_items", "dietary_verified", "BOOLEAN NOT NULL DEFAULT 0"),
    ("menu_items", "ingredients_verified", "BOOLEAN NOT NULL DEFAULT 0"),
    ("menu_items", "meal_periods", "TEXT NOT NULL DEFAULT '[]'"),
    ("menu_items", "is_all_day", "BOOLEAN NOT NULL DEFAULT 0"),
    ("menu_items", "updated_at", "DATETIME"),
    ("menu_items", "preparation_method", "TEXT NOT NULL DEFAULT ''"),
    ("menu_items", "speciality", "TEXT NOT NULL DEFAULT ''"),
    ("menu_items", "accompaniments", "TEXT NOT NULL DEFAULT '[]'"),
    ("menu_items", "serving_information", "TEXT NOT NULL DEFAULT ''"),
    ("menu_items", "nutrition_information", "TEXT NOT NULL DEFAULT ''"),
    ("menu_items", "description_version", "INTEGER NOT NULL DEFAULT 1"),
    ("menu_items", "info_audit_status", "VARCHAR(40) NOT NULL DEFAULT 'COMPLETE'"),
    ("menu_items", "audit_notes", "TEXT NOT NULL DEFAULT ''"),
    ("menu_audit_logs", "entity_type", "VARCHAR(24) NOT NULL DEFAULT 'MENU'"),
    ("order_items", "variant_id", "INTEGER"),
    ("order_items", "variant_label_snapshot", "VARCHAR(80) NOT NULL DEFAULT ''"),
    ("order_items", "accepted_at", "DATETIME"),
    ("order_items", "preparing_at", "DATETIME"),
    ("order_items", "ready_at", "DATETIME"),
    ("order_items", "completed_at", "DATETIME"),
    ("order_items", "cancelled_at", "DATETIME"),
    ("order_items", "delivered_by_waiter_id", "INTEGER"),
    ("customer_orders", "accepted_at", "DATETIME"),
    ("customer_orders", "preparing_at", "DATETIME"),
    ("customer_orders", "ready_at", "DATETIME"),
    ("customer_orders", "served_at", "DATETIME"),
    ("customer_orders", "completed_at", "DATETIME"),
    ("customer_orders", "cancelled_at", "DATETIME"),
    ("service_requests", "in_progress_at", "DATETIME"),
    ("service_requests", "cancelled_at", "DATETIME"),
    ("customers", "preferred_ui_language", "VARCHAR(16) NOT NULL DEFAULT 'en-IN'"),
    ("customers", "preferred_voice_search_language", "VARCHAR(16) NOT NULL DEFAULT 'auto'"),
    ("customers", "preferred_narration_language", "VARCHAR(16) NOT NULL DEFAULT 'en-IN'"),
    ("customers", "preferred_narration_voice", "VARCHAR(80) NOT NULL DEFAULT 'INDIAN_FEMALE'"),
    ("customers", "preferences_updated_at", "DATETIME"),
    ("invoices", "tax_inclusive_snapshot", "BOOLEAN NOT NULL DEFAULT 0"),
    ("invoice_items", "variant_label_snapshot", "VARCHAR(80) NOT NULL DEFAULT ''"),
]


_INDEX_PATCHES: list[tuple[str, str, set[str], str]] = [
    ("staff_users", "ix_staff_waiter_duty", {"restaurant_id", "role", "is_on_duty", "is_active"}, "CREATE INDEX IF NOT EXISTS ix_staff_waiter_duty ON staff_users (restaurant_id, role, is_on_duty, is_active)"),
    ("otp_challenges", "ix_otp_identifier_channel_created", {"identifier", "channel", "created_at"}, "CREATE INDEX IF NOT EXISTS ix_otp_identifier_channel_created ON otp_challenges (identifier, channel, created_at)"),
    ("menu_categories", "ix_menu_cat_rest_active_order", {"restaurant_id", "is_active", "display_order"}, "CREATE INDEX IF NOT EXISTS ix_menu_cat_rest_active_order ON menu_categories (restaurant_id, is_active, display_order)"),
    ("customer_orders", "ix_orders_restaurant_status_created", {"restaurant_id", "status", "created_at"}, "CREATE INDEX IF NOT EXISTS ix_orders_restaurant_status_created ON customer_orders (restaurant_id, status, created_at)"),
    ("customer_orders", "ix_orders_session_created", {"session_id", "created_at"}, "CREATE INDEX IF NOT EXISTS ix_orders_session_created ON customer_orders (session_id, created_at)"),
    ("customer_orders", "ix_orders_cust_rest_created", {"customer_id", "restaurant_id", "created_at"}, "CREATE INDEX IF NOT EXISTS ix_orders_cust_rest_created ON customer_orders (customer_id, restaurant_id, created_at)"),
    ("order_items", "ix_order_items_order_status", {"order_id", "status"}, "CREATE INDEX IF NOT EXISTS ix_order_items_order_status ON order_items (order_id, status)"),
    ("service_requests", "ix_service_requests_restaurant_status_created", {"restaurant_id", "status", "created_at"}, "CREATE INDEX IF NOT EXISTS ix_service_requests_restaurant_status_created ON service_requests (restaurant_id, status, created_at)"),
    ("service_requests", "ix_service_req_session_cust_created", {"session_id", "customer_id", "created_at"}, "CREATE INDEX IF NOT EXISTS ix_service_req_session_cust_created ON service_requests (session_id, customer_id, created_at)"),
    ("service_requests", "ix_service_req_rest_created", {"restaurant_id", "created_at"}, "CREATE INDEX IF NOT EXISTS ix_service_req_rest_created ON service_requests (restaurant_id, created_at)"),
    ("food_reviews", "ix_food_reviews_rest_item_vis_created", {"restaurant_id", "menu_item_id", "is_visible", "created_at"}, "CREATE INDEX IF NOT EXISTS ix_food_reviews_rest_item_vis_created ON food_reviews (restaurant_id, menu_item_id, is_visible, created_at)"),
    ("invoices", "ix_invoices_rest_status_created", {"restaurant_id", "payment_status", "created_at"}, "CREATE INDEX IF NOT EXISTS ix_invoices_rest_status_created ON invoices (restaurant_id, payment_status, created_at)"),
    ("invoices", "ix_invoices_session_created", {"session_id", "created_at"}, "CREATE INDEX IF NOT EXISTS ix_invoices_session_created ON invoices (session_id, created_at)"),
]


def _upgrade_sqlite_service_requests_table(engine: Engine) -> list[str]:
    """Rebuild SQLite `service_requests` cleanly if its CHECK constraints predate QuickAssist v2."""
    if engine.dialect.name != "sqlite":
        return []

    raw = engine.raw_connection()
    upgraded: list[str] = []
    try:
        cur = raw.cursor()
        row = cur.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='service_requests'"
        ).fetchone()
        if not row or not row[0]:
            return []
        table_sql = row[0]
        if "IN_PROGRESS" in table_sql and "EXTRA_PLATES" in table_sql and "in_progress_at" in table_sql:
            return []

        existing_cols = [
            col_row[1] for col_row in cur.execute("PRAGMA table_info(service_requests)").fetchall()
        ]
        has_in_progress_at = "in_progress_at" in existing_cols
        in_prog_select = "in_progress_at" if has_in_progress_at else "NULL"

        cur.execute("PRAGMA foreign_keys=OFF")
        cur.execute("BEGIN")
        cur.execute(
            """
            CREATE TABLE service_requests_v2 (
                id INTEGER NOT NULL PRIMARY KEY,
                restaurant_id INTEGER NOT NULL REFERENCES restaurants (id) ON DELETE CASCADE,
                table_id INTEGER NOT NULL REFERENCES dining_tables (id) ON DELETE RESTRICT,
                session_id INTEGER NOT NULL REFERENCES dining_sessions (id) ON DELETE RESTRICT,
                customer_id INTEGER NOT NULL REFERENCES customers (id) ON DELETE RESTRICT,
                request_type VARCHAR(30) NOT NULL,
                note VARCHAR(500) NOT NULL,
                status VARCHAR(16) NOT NULL,
                assigned_waiter_id INTEGER REFERENCES staff_users (id) ON DELETE SET NULL,
                created_at DATETIME NOT NULL,
                accepted_at DATETIME,
                in_progress_at DATETIME,
                completed_at DATETIME,
                cancelled_at DATETIME,
                CONSTRAINT ck_service_request_status CHECK (status IN ('PENDING', 'ACCEPTED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')),
                CONSTRAINT ck_service_request_type CHECK (request_type IN ('CALL_WAITER', 'WATER', 'EXTRA_PLATES', 'CUTLERY', 'BILL', 'ASK_ABOUT_ORDER', 'ASK_ABOUT_FOOD', 'OTHER'))
            )
            """
        )
        cancelled_select = "cancelled_at" if "cancelled_at" in existing_cols else "NULL"
        cur.execute(
            f"""
            INSERT INTO service_requests_v2 (
                id, restaurant_id, table_id, session_id, customer_id, request_type,
                note, status, assigned_waiter_id, created_at, accepted_at, in_progress_at, completed_at, cancelled_at
            )
            SELECT
                id, restaurant_id, table_id, session_id, customer_id, request_type,
                note, status, assigned_waiter_id, created_at, accepted_at, {in_prog_select}, completed_at, {cancelled_select}
            FROM service_requests
            """
        )
        cur.execute("DROP TABLE service_requests")
        cur.execute("ALTER TABLE service_requests_v2 RENAME TO service_requests")
        cur.execute("CREATE INDEX IF NOT EXISTS ix_service_requests_restaurant_id ON service_requests (restaurant_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS ix_service_requests_table_id ON service_requests (table_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS ix_service_requests_session_id ON service_requests (session_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS ix_service_requests_customer_id ON service_requests (customer_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS ix_service_requests_status ON service_requests (status)")
        cur.execute("CREATE INDEX IF NOT EXISTS ix_service_requests_assigned_waiter_id ON service_requests (assigned_waiter_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS ix_requests_restaurant_status ON service_requests (restaurant_id, status)")
        cur.execute(
            "CREATE INDEX IF NOT EXISTS ix_service_requests_restaurant_status_created "
            "ON service_requests (restaurant_id, status, created_at)"
        )
        cur.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_open_service_request "
            "ON service_requests (session_id, customer_id, request_type) "
            "WHERE status IN ('PENDING', 'ACCEPTED', 'IN_PROGRESS')"
        )
        raw.commit()
        upgraded.append("service_requests.constraints_and_in_progress")
    except Exception:
        raw.rollback()
        raise
    finally:
        try:
            raw.cursor().execute("PRAGMA foreign_keys=ON")
        except Exception:
            pass
        raw.close()
    return upgraded


def ensure_additive_columns(engine: Engine) -> list[str]:
    """Ensure additive columns introduced in migrations 0008 and 0009 exist on existing databases."""
    applied: list[str] = []
    applied.extend(_upgrade_sqlite_service_requests_table(engine))

    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    with engine.begin() as conn:
        cols_by_table = {
            tbl: {c["name"] for c in inspector.get_columns(tbl)} for tbl in existing_tables
        }
        for table, column, ddl in _COLUMN_PATCHES:
            if table not in existing_tables:
                continue
            if column not in cols_by_table[table]:
                if engine.dialect.name == "postgresql":
                    col_ddl = ddl.replace("DEFAULT 0", "DEFAULT FALSE").replace("DATETIME", "TIMESTAMP WITH TIME ZONE")
                else:
                    col_ddl = ddl
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {col_ddl}"))
                cols_by_table[table].add(column)
                applied.append(f"{table}.{column}")

        def _table_index_names(tbl_name: str) -> set[str]:
            if engine.dialect.name == "sqlite":
                rows = conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name=:t"),
                    {"t": tbl_name},
                ).fetchall()
                return {r[0] for r in rows}
            return {idx["name"] for idx in inspector.get_indexes(tbl_name)}

        if "menu_items" in existing_tables and {"restaurant_id", "slug"}.issubset(cols_by_table["menu_items"]):
            indexes = _table_index_names("menu_items")
            if "uq_menu_item_restaurant_slug" not in indexes:
                conn.execute(
                    text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS uq_menu_item_restaurant_slug "
                        "ON menu_items (restaurant_id, slug) WHERE slug != ''"
                    )
                )

        if "customers" in existing_tables and "preferred_narration_voice" in cols_by_table["customers"]:
            # Safely upgrade empty legacy voice preference defaults without overwriting user choices.
            conn.execute(
                text(
                    "UPDATE customers SET preferred_narration_voice = 'INDIAN_FEMALE' "
                    "WHERE preferred_narration_voice = ''"
                )
            )

        for tbl, idx_name, required_cols, ddl_sql in _INDEX_PATCHES:
            if tbl in existing_tables and required_cols.issubset(cols_by_table[tbl]):
                existing_idx = _table_index_names(tbl)
                if idx_name not in existing_idx:
                    conn.execute(text(ddl_sql))
                    applied.append(f"idx:{idx_name}")

        if "menu_categories" in existing_tables and {"restaurant_id", "name"}.issubset(cols_by_table["menu_categories"]):
            # Enforce unique lowercase category name per restaurant if no duplicates remain.
            dup = conn.execute(
                text(
                    "SELECT restaurant_id, LOWER(name), COUNT(*) FROM menu_categories "
                    "GROUP BY restaurant_id, LOWER(name) HAVING COUNT(*) > 1"
                )
            ).first()
            if dup is None and "uq_menu_cat_rest_lower_name" not in _table_index_names("menu_categories"):
                conn.execute(
                    text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS uq_menu_cat_rest_lower_name "
                        "ON menu_categories (restaurant_id, LOWER(name))"
                    )
                )
    return applied
