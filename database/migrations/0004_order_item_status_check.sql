-- DineFlow migration 0004: enforce valid order item status values and index assigned waiter lookups.
BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'ck_order_item_status'
    ) THEN
        ALTER TABLE order_items
            ADD CONSTRAINT ck_order_item_status
            CHECK (status IN ('PLACED', 'PREPARING', 'READY', 'CANCELLED'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ix_service_requests_assigned_waiter_id
    ON service_requests (assigned_waiter_id);

COMMIT;
