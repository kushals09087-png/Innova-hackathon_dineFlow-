-- DineFlow migration 0009: LiveTrack stage timestamps, QuickAssist request types & IN_PROGRESS workflow,
-- and performance timestamps supporting DineFlow Pulse operational metrics.
BEGIN;

ALTER TABLE customer_orders
    ADD COLUMN IF NOT EXISTS accepted_at TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS preparing_at TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS ready_at TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS served_at TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS completed_at TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS cancelled_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE order_items
    ADD COLUMN IF NOT EXISTS accepted_at TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS preparing_at TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS ready_at TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS completed_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE service_requests
    ADD COLUMN IF NOT EXISTS in_progress_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE service_requests DROP CONSTRAINT IF EXISTS ck_service_request_status;
ALTER TABLE service_requests
    ADD CONSTRAINT ck_service_request_status
    CHECK (status IN ('PENDING', 'ACCEPTED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED'));

ALTER TABLE service_requests DROP CONSTRAINT IF EXISTS ck_service_request_type;
ALTER TABLE service_requests
    ADD CONSTRAINT ck_service_request_type
    CHECK (request_type IN ('CALL_WAITER', 'WATER', 'EXTRA_PLATES', 'CUTLERY', 'BILL', 'ASK_ABOUT_ORDER', 'ASK_ABOUT_FOOD', 'OTHER'));

DROP INDEX IF EXISTS uq_open_service_request;
CREATE UNIQUE INDEX uq_open_service_request
    ON service_requests (session_id, customer_id, request_type)
    WHERE status IN ('PENDING', 'ACCEPTED', 'IN_PROGRESS');

COMMIT;
