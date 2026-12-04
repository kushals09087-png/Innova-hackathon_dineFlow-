BEGIN;
DROP INDEX IF EXISTS ix_service_requests_assigned_waiter_id;
ALTER TABLE order_items DROP CONSTRAINT IF EXISTS ck_order_item_status;
COMMIT;
