-- Rollback DineFlow migration 0012.
BEGIN;

ALTER TABLE order_items
    DROP COLUMN IF EXISTS delivered_by_waiter_id;

ALTER TABLE menu_items
    DROP COLUMN IF EXISTS audit_notes,
    DROP COLUMN IF EXISTS info_audit_status,
    DROP COLUMN IF EXISTS description_version,
    DROP COLUMN IF EXISTS nutrition_information,
    DROP COLUMN IF EXISTS serving_information,
    DROP COLUMN IF EXISTS accompaniments,
    DROP COLUMN IF EXISTS speciality,
    DROP COLUMN IF EXISTS preparation_method;

COMMIT;
