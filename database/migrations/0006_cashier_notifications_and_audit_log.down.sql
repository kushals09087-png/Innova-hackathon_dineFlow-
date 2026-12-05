-- Rollback migration 0006

DROP INDEX IF EXISTS ix_menu_audit_logs_restaurant_created;
DROP INDEX IF EXISTS ix_menu_requests_restaurant_status;
DROP TABLE IF EXISTS menu_audit_logs;
DROP TABLE IF EXISTS menu_availability_requests;

ALTER TABLE menu_items
    DROP COLUMN IF EXISTS archived_by_staff_id,
    DROP COLUMN IF EXISTS archived_at;

ALTER TABLE staff_users
    DROP CONSTRAINT IF EXISTS ck_staff_role,
    ADD CONSTRAINT ck_staff_role CHECK (role IN ('MANAGER', 'WAITER', 'KITCHEN'));
