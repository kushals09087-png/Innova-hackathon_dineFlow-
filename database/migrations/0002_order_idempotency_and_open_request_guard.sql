-- DineFlow schema upgrade from the original 0.1 prototype.
-- Apply once to an existing PostgreSQL database before deploying API v0.2.
BEGIN;

ALTER TABLE customer_orders
    ADD COLUMN IF NOT EXISTS idempotency_key VARCHAR(64),
    ADD COLUMN IF NOT EXISTS request_fingerprint VARCHAR(64);

CREATE UNIQUE INDEX IF NOT EXISTS uq_order_customer_idempotency
    ON customer_orders (customer_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_open_service_request
    ON service_requests (session_id, customer_id, request_type)
    WHERE status IN ('PENDING', 'ACCEPTED');

COMMIT;
