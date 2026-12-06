-- Revert DineFlow migration 0009.
BEGIN;

DROP INDEX IF EXISTS uq_open_service_request;
CREATE UNIQUE INDEX uq_open_service_request
    ON service_requests (session_id, customer_id, request_type)
    WHERE status IN ('PENDING', 'ACCEPTED');

ALTER TABLE service_requests DROP CONSTRAINT IF EXISTS ck_service_request_type;
ALTER TABLE service_requests
    ADD CONSTRAINT ck_service_request_type
    CHECK (request_type IN ('CALL_WAITER', 'WATER', 'CUTLERY', 'BILL', 'OTHER'));

ALTER TABLE service_requests DROP CONSTRAINT IF EXISTS ck_service_request_status;
ALTER TABLE service_requests
    ADD CONSTRAINT ck_service_request_status
    CHECK (status IN ('PENDING', 'ACCEPTED', 'COMPLETED', 'CANCELLED'));

ALTER TABLE service_requests DROP COLUMN IF EXISTS in_progress_at;

ALTER TABLE order_items
    DROP COLUMN IF EXISTS completed_at,
    DROP COLUMN IF EXISTS ready_at,
    DROP COLUMN IF EXISTS preparing_at,
    DROP COLUMN IF EXISTS accepted_at;

ALTER TABLE customer_orders
    DROP COLUMN IF EXISTS cancelled_at,
    DROP COLUMN IF EXISTS completed_at,
    DROP COLUMN IF EXISTS served_at,
    DROP COLUMN IF EXISTS ready_at,
    DROP COLUMN IF EXISTS preparing_at,
    DROP COLUMN IF EXISTS accepted_at;

COMMIT;
