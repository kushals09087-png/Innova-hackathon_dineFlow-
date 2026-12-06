-- DineFlow migration 0011: Guest preference isolation, missing stage timestamps,
-- query-path composite indexes, and voice profile default normalization.
BEGIN;

CREATE TABLE IF NOT EXISTS guest_preferences (
    id SERIAL PRIMARY KEY,
    guest_token VARCHAR(64) NOT NULL UNIQUE,
    restaurant_slug VARCHAR(100) NOT NULL DEFAULT '',
    preferred_ui_language VARCHAR(16) NOT NULL DEFAULT 'en-IN',
    preferred_voice_search_language VARCHAR(16) NOT NULL DEFAULT 'auto',
    preferred_narration_language VARCHAR(16) NOT NULL DEFAULT 'en-IN',
    preferred_narration_voice VARCHAR(80) NOT NULL DEFAULT 'INDIAN_FEMALE',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_guest_preferences_guest_token
    ON guest_preferences (guest_token);

ALTER TABLE customers
    ALTER COLUMN preferred_narration_voice SET DEFAULT 'INDIAN_FEMALE';

UPDATE customers
SET preferred_narration_voice = 'INDIAN_FEMALE'
WHERE preferred_narration_voice = '';

ALTER TABLE order_items
    ADD COLUMN IF NOT EXISTS cancelled_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE service_requests
    ADD COLUMN IF NOT EXISTS cancelled_at TIMESTAMP WITH TIME ZONE;

CREATE INDEX IF NOT EXISTS ix_otp_identifier_channel_created
    ON otp_challenges (identifier, channel, created_at);

CREATE INDEX IF NOT EXISTS ix_menu_cat_rest_active_order
    ON menu_categories (restaurant_id, is_active, display_order);

CREATE UNIQUE INDEX IF NOT EXISTS uq_menu_cat_rest_lower_name
    ON menu_categories (restaurant_id, LOWER(name));

CREATE INDEX IF NOT EXISTS ix_orders_session_created
    ON customer_orders (session_id, created_at);

CREATE INDEX IF NOT EXISTS ix_orders_cust_rest_created
    ON customer_orders (customer_id, restaurant_id, created_at);

CREATE INDEX IF NOT EXISTS ix_service_req_session_cust_created
    ON service_requests (session_id, customer_id, created_at);

CREATE INDEX IF NOT EXISTS ix_service_req_rest_created
    ON service_requests (restaurant_id, created_at);

CREATE INDEX IF NOT EXISTS ix_food_reviews_rest_item_vis_created
    ON food_reviews (restaurant_id, menu_item_id, is_visible, created_at);

CREATE INDEX IF NOT EXISTS ix_invoices_rest_status_created
    ON invoices (restaurant_id, payment_status, created_at);

CREATE INDEX IF NOT EXISTS ix_invoices_session_created
    ON invoices (session_id, created_at);

COMMIT;
