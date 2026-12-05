-- DineFlow migration 0005: time-based smart meal periods, draft menu workflow, stock control, and dietary verification.
BEGIN;

ALTER TABLE restaurants
    ADD COLUMN IF NOT EXISTS timezone VARCHAR(64) NOT NULL DEFAULT 'Asia/Kolkata';

CREATE TABLE IF NOT EXISTS meal_period_configs (
    id SERIAL PRIMARY KEY,
    restaurant_id INTEGER NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
    period_key VARCHAR(24) NOT NULL CHECK (period_key IN ('BREAKFAST', 'LUNCH', 'EVENING_SNACKS', 'DINNER')),
    label VARCHAR(60) NOT NULL,
    heading VARCHAR(160) NOT NULL,
    tagline VARCHAR(240) NOT NULL,
    start_minute INTEGER NOT NULL CHECK (start_minute >= 0 AND start_minute < 1440),
    end_minute INTEGER NOT NULL CHECK (end_minute >= 1 AND end_minute <= 1440),
    display_order INTEGER NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_restaurant_meal_period UNIQUE (restaurant_id, period_key),
    CONSTRAINT ck_meal_period_distinct_bounds CHECK (start_minute != end_minute)
);
CREATE INDEX IF NOT EXISTS ix_meal_period_configs_restaurant_id ON meal_period_configs(restaurant_id);

ALTER TABLE menu_items
    ALTER COLUMN price_paise DROP NOT NULL,
    ALTER COLUMN spice_level DROP NOT NULL,
    ALTER COLUMN food_type TYPE VARCHAR(16);

ALTER TABLE menu_items
    ADD COLUMN IF NOT EXISTS availability_status VARCHAR(20) NOT NULL DEFAULT 'AVAILABLE',
    ADD COLUMN IF NOT EXISTS is_archived BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS dietary_verified BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS ingredients_verified BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS meal_periods TEXT NOT NULL DEFAULT '[]',
    ADD COLUMN IF NOT EXISTS is_all_day BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

ALTER TABLE menu_items DROP CONSTRAINT IF EXISTS ck_menu_price_nonnegative;
ALTER TABLE menu_items ADD CONSTRAINT ck_menu_price_nonnegative CHECK (price_paise IS NULL OR price_paise >= 0);

ALTER TABLE menu_items DROP CONSTRAINT IF EXISTS ck_menu_spice_level;
ALTER TABLE menu_items ADD CONSTRAINT ck_menu_spice_level CHECK (spice_level IS NULL OR (spice_level >= 0 AND spice_level <= 5));

ALTER TABLE menu_items DROP CONSTRAINT IF EXISTS ck_menu_food_type;
ALTER TABLE menu_items ADD CONSTRAINT ck_menu_food_type CHECK (food_type IN ('VEG', 'NON_VEG', 'UNVERIFIED'));

ALTER TABLE menu_items DROP CONSTRAINT IF EXISTS ck_menu_availability_status;
ALTER TABLE menu_items ADD CONSTRAINT ck_menu_availability_status CHECK (availability_status IN ('AVAILABLE', 'OUT_OF_STOCK', 'INACTIVE', 'DRAFT'));

CREATE INDEX IF NOT EXISTS ix_menu_items_availability_status ON menu_items(availability_status);
CREATE INDEX IF NOT EXISTS ix_menu_items_is_archived ON menu_items(is_archived);
CREATE INDEX IF NOT EXISTS ix_menu_items_restaurant_status_archived ON menu_items(restaurant_id, availability_status, is_archived);

COMMIT;
