-- Upgrade migration: add CASHIER staff role, menu item archival audit columns,
-- kitchen menu availability alerts table, and immutable menu audit log table.

ALTER TABLE staff_users
    DROP CONSTRAINT IF EXISTS ck_staff_role,
    ADD CONSTRAINT ck_staff_role CHECK (role IN ('MANAGER', 'CASHIER', 'WAITER', 'KITCHEN'));

ALTER TABLE menu_items
    ADD COLUMN IF NOT EXISTS archived_at TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS archived_by_staff_id INTEGER REFERENCES staff_users (id) ON DELETE SET NULL;

CREATE TABLE IF NOT EXISTS menu_availability_requests (
    id SERIAL PRIMARY KEY,
    restaurant_id INTEGER NOT NULL REFERENCES restaurants (id) ON DELETE CASCADE,
    menu_item_id INTEGER NOT NULL REFERENCES menu_items (id) ON DELETE CASCADE,
    requested_by_staff_id INTEGER NOT NULL REFERENCES staff_users (id) ON DELETE CASCADE,
    reviewed_by_staff_id INTEGER REFERENCES staff_users (id) ON DELETE SET NULL,
    kitchen_section VARCHAR(16) NOT NULL DEFAULT 'ALL',
    request_type VARCHAR(24) NOT NULL,
    reason VARCHAR(140) NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    review_note TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    reviewed_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT ck_menu_req_type CHECK (request_type IN ('MARK_UNAVAILABLE', 'REQUEST_REMOVAL')),
    CONSTRAINT ck_menu_req_status CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED')),
    CONSTRAINT ck_menu_req_section CHECK (kitchen_section IN ('VEG', 'NON_VEG', 'ALL'))
);

CREATE TABLE IF NOT EXISTS menu_audit_logs (
    id SERIAL PRIMARY KEY,
    restaurant_id INTEGER NOT NULL REFERENCES restaurants (id) ON DELETE CASCADE,
    menu_item_id INTEGER REFERENCES menu_items (id) ON DELETE SET NULL,
    item_name VARCHAR(140) NOT NULL,
    actor_staff_id INTEGER REFERENCES staff_users (id) ON DELETE SET NULL,
    actor_name VARCHAR(120) NOT NULL,
    actor_role VARCHAR(20) NOT NULL,
    action VARCHAR(48) NOT NULL,
    details TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_menu_requests_restaurant_status
    ON menu_availability_requests (restaurant_id, status, created_at);

CREATE INDEX IF NOT EXISTS ix_menu_audit_logs_restaurant_created
    ON menu_audit_logs (restaurant_id, created_at);
