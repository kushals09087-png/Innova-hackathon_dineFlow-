BEGIN;
DROP INDEX IF EXISTS uq_open_service_request;
DROP INDEX IF EXISTS uq_order_customer_idempotency;
ALTER TABLE customer_orders DROP COLUMN IF EXISTS request_fingerprint;
ALTER TABLE customer_orders DROP COLUMN IF EXISTS idempotency_key;
COMMIT;
