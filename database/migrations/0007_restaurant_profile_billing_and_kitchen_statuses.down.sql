-- Rollback migration 0007

DROP INDEX IF EXISTS ix_invoice_splits_invoice_id;
DROP INDEX IF EXISTS ix_invoice_items_order_id;
DROP INDEX IF EXISTS ix_invoices_restaurant_created;
DROP TABLE IF EXISTS invoice_splits;
DROP TABLE IF EXISTS invoice_items;
DROP TABLE IF EXISTS invoices;

ALTER TABLE order_items
    DROP CONSTRAINT IF EXISTS ck_order_item_status,
    ADD CONSTRAINT ck_order_item_status CHECK (status IN ('PLACED', 'PREPARING', 'READY', 'CANCELLED'));

ALTER TABLE customer_orders
    DROP CONSTRAINT IF EXISTS ck_order_status,
    ADD CONSTRAINT ck_order_status CHECK (status IN ('PLACED', 'PREPARING', 'READY', 'SERVED', 'CANCELLED'));

ALTER TABLE menu_audit_logs
    DROP COLUMN IF EXISTS entity_type;

ALTER TABLE restaurants
    DROP COLUMN IF EXISTS display_name;
