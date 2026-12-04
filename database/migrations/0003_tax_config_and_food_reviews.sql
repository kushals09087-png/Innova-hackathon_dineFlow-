-- DineFlow migration 0003: demo tax configuration and verified dish reviews.
-- Back up the database before applying this migration.

CREATE TABLE IF NOT EXISTS restaurant_tax_configs (
    id SERIAL PRIMARY KEY,
    restaurant_id INTEGER NOT NULL UNIQUE REFERENCES restaurants(id) ON DELETE CASCADE,
    cgst_rate_bps INTEGER NOT NULL DEFAULT 0 CHECK (cgst_rate_bps >= 0 AND cgst_rate_bps <= 2800),
    sgst_rate_bps INTEGER NOT NULL DEFAULT 0 CHECK (sgst_rate_bps >= 0 AND sgst_rate_bps <= 2800),
    tax_label VARCHAR(80) NOT NULL DEFAULT 'Tax configuration',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_restaurant_tax_configs_restaurant_id ON restaurant_tax_configs(restaurant_id);

CREATE TABLE IF NOT EXISTS food_reviews (
    id SERIAL PRIMARY KEY,
    restaurant_id INTEGER NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
    menu_item_id INTEGER NOT NULL REFERENCES menu_items(id) ON DELETE CASCADE,
    customer_id INTEGER NULL REFERENCES customers(id) ON DELETE SET NULL,
    order_item_id INTEGER NULL UNIQUE REFERENCES order_items(id) ON DELETE SET NULL,
    reviewer_name VARCHAR(120) NOT NULL,
    rating INTEGER NOT NULL CHECK (rating >= 1 AND rating <= 5),
    spice_feedback INTEGER NULL CHECK (spice_feedback IS NULL OR (spice_feedback >= 1 AND spice_feedback <= 5)),
    comment VARCHAR(1200) NOT NULL DEFAULT '',
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    is_visible BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_food_reviews_restaurant_id ON food_reviews(restaurant_id);
CREATE INDEX IF NOT EXISTS ix_food_reviews_menu_item_id ON food_reviews(menu_item_id);
CREATE INDEX IF NOT EXISTS ix_food_reviews_customer_id ON food_reviews(customer_id);
