-- Migration 0007: Editable restaurant profile display name, generalized audit entity type,
-- Kitchen status workflow (NEW, ACCEPTED, PREPARING, READY, COMPLETED),
-- and Cashier digital invoicing & multi-mode split billing tables.

ALTER TABLE restaurants
    ADD COLUMN IF NOT EXISTS display_name VARCHAR(160) NOT NULL DEFAULT '';

UPDATE restaurants SET display_name = name WHERE display_name = '';

ALTER TABLE menu_audit_logs
    ADD COLUMN IF NOT EXISTS entity_type VARCHAR(24) NOT NULL DEFAULT 'MENU';

ALTER TABLE customer_orders
    DROP CONSTRAINT IF EXISTS ck_order_status,
    ADD CONSTRAINT ck_order_status CHECK (
        status IN ('NEW', 'PLACED', 'ACCEPTED', 'PREPARING', 'READY', 'SERVED', 'COMPLETED', 'CANCELLED')
    );

ALTER TABLE order_items
    DROP CONSTRAINT IF EXISTS ck_order_item_status,
    ADD CONSTRAINT ck_order_item_status CHECK (
        status IN ('NEW', 'PLACED', 'ACCEPTED', 'PREPARING', 'READY', 'COMPLETED', 'CANCELLED')
    );

CREATE TABLE IF NOT EXISTS invoices (
    id SERIAL PRIMARY KEY,
    restaurant_id INTEGER NOT NULL REFERENCES restaurants (id) ON DELETE CASCADE,
    session_id INTEGER REFERENCES dining_sessions (id) ON DELETE SET NULL,
    invoice_number VARCHAR(40) NOT NULL,
    table_number VARCHAR(24) NOT NULL,
    restaurant_name_snapshot VARCHAR(160) NOT NULL,
    restaurant_display_name_snapshot VARCHAR(160) NOT NULL,
    order_ids_json TEXT NOT NULL DEFAULT '[]',
    subtotal_paise INTEGER NOT NULL CHECK (subtotal_paise >= 0),
    discount_paise INTEGER NOT NULL DEFAULT 0 CHECK (discount_paise >= 0),
    discount_label VARCHAR(120) NOT NULL DEFAULT '',
    additional_charge_paise INTEGER NOT NULL DEFAULT 0 CHECK (additional_charge_paise >= 0),
    additional_charge_label VARCHAR(120) NOT NULL DEFAULT '',
    cgst_rate_bps INTEGER NOT NULL,
    sgst_rate_bps INTEGER NOT NULL,
    cgst_paise INTEGER NOT NULL,
    sgst_paise INTEGER NOT NULL,
    tax_label VARCHAR(80) NOT NULL,
    total_paise INTEGER NOT NULL CHECK (total_paise >= 0),
    payment_status VARCHAR(16) NOT NULL DEFAULT 'PENDING' CHECK (payment_status IN ('PENDING', 'PARTIAL', 'PAID', 'VOID')),
    payment_method VARCHAR(24) NOT NULL DEFAULT 'UNPAID' CHECK (payment_method IN ('UNPAID', 'CASH', 'CARD', 'UPI', 'SPLIT')),
    split_mode VARCHAR(16) NOT NULL DEFAULT 'NONE' CHECK (split_mode IN ('NONE', 'EQUAL', 'ITEM', 'CUSTOM')),
    created_by_staff_id INTEGER REFERENCES staff_users (id) ON DELETE SET NULL,
    created_by_name VARCHAR(120) NOT NULL,
    paid_by_staff_id INTEGER REFERENCES staff_users (id) ON DELETE SET NULL,
    paid_at TIMESTAMP WITH TIME ZONE,
    notes TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_restaurant_invoice_number UNIQUE (restaurant_id, invoice_number)
);

CREATE TABLE IF NOT EXISTS invoice_items (
    id SERIAL PRIMARY KEY,
    invoice_id INTEGER NOT NULL REFERENCES invoices (id) ON DELETE CASCADE,
    order_id INTEGER NOT NULL,
    order_item_id INTEGER NOT NULL,
    menu_item_id INTEGER,
    item_name_snapshot VARCHAR(140) NOT NULL,
    food_type VARCHAR(10) NOT NULL,
    quantity INTEGER NOT NULL,
    unit_price_paise INTEGER NOT NULL,
    line_total_paise INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS invoice_splits (
    id SERIAL PRIMARY KEY,
    invoice_id INTEGER NOT NULL REFERENCES invoices (id) ON DELETE CASCADE,
    payer_label VARCHAR(80) NOT NULL,
    amount_paise INTEGER NOT NULL CHECK (amount_paise >= 0),
    allocated_items_json TEXT NOT NULL DEFAULT '[]',
    payment_status VARCHAR(16) NOT NULL DEFAULT 'PENDING' CHECK (payment_status IN ('PENDING', 'PAID')),
    payment_method VARCHAR(24) NOT NULL DEFAULT 'UNPAID',
    paid_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX IF NOT EXISTS ix_invoices_restaurant_created ON invoices (restaurant_id, created_at);
CREATE INDEX IF NOT EXISTS ix_invoice_items_order_id ON invoice_items (order_id);
CREATE INDEX IF NOT EXISTS ix_invoice_splits_invoice_id ON invoice_splits (invoice_id);
