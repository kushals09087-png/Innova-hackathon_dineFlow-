-- Rollback DineFlow migration 0011.
BEGIN;

DROP INDEX IF EXISTS ix_invoices_session_created;
DROP INDEX IF EXISTS ix_invoices_rest_status_created;
DROP INDEX IF EXISTS ix_food_reviews_rest_item_vis_created;
DROP INDEX IF EXISTS ix_service_req_rest_created;
DROP INDEX IF EXISTS ix_service_req_session_cust_created;
DROP INDEX IF EXISTS ix_orders_cust_rest_created;
DROP INDEX IF EXISTS ix_orders_session_created;
DROP INDEX IF EXISTS uq_menu_cat_rest_lower_name;
DROP INDEX IF EXISTS ix_menu_cat_rest_active_order;
DROP INDEX IF EXISTS ix_otp_identifier_channel_created;

ALTER TABLE service_requests DROP COLUMN IF EXISTS cancelled_at;
ALTER TABLE order_items DROP COLUMN IF EXISTS cancelled_at;

DROP TABLE IF EXISTS guest_preferences;

COMMIT;
