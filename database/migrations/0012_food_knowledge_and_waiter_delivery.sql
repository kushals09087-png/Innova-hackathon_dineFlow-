-- DineFlow migration 0012: Structured food knowledge fields on menu_items & waiter delivery attribution on order_items.
BEGIN;

ALTER TABLE menu_items
    ADD COLUMN IF NOT EXISTS preparation_method TEXT NOT NULL DEFAULT '';

ALTER TABLE menu_items
    ADD COLUMN IF NOT EXISTS speciality TEXT NOT NULL DEFAULT '';

ALTER TABLE menu_items
    ADD COLUMN IF NOT EXISTS accompaniments TEXT NOT NULL DEFAULT '[]';

ALTER TABLE menu_items
    ADD COLUMN IF NOT EXISTS serving_information TEXT NOT NULL DEFAULT '';

ALTER TABLE menu_items
    ADD COLUMN IF NOT EXISTS nutrition_information TEXT NOT NULL DEFAULT '';

ALTER TABLE menu_items
    ADD COLUMN IF NOT EXISTS description_version INTEGER NOT NULL DEFAULT 1;

ALTER TABLE menu_items
    ADD COLUMN IF NOT EXISTS info_audit_status VARCHAR(40) NOT NULL DEFAULT 'COMPLETE';

ALTER TABLE menu_items
    ADD COLUMN IF NOT EXISTS audit_notes TEXT NOT NULL DEFAULT '';

ALTER TABLE order_items
    ADD COLUMN IF NOT EXISTS delivered_by_waiter_id INTEGER REFERENCES staff_users(id) ON DELETE SET NULL;

COMMIT;
