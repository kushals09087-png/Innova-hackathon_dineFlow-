-- DineFlow migration 0008: structured dish variants, chef signature highlight,
-- spice profile labels, stable seed slugs, unavailable visibility toggle, and tax-inclusive GST option.
BEGIN;

ALTER TABLE restaurants
    ADD COLUMN IF NOT EXISTS hide_unavailable_items BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE restaurant_tax_configs
    ADD COLUMN IF NOT EXISTS tax_inclusive BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE menu_items
    ADD COLUMN IF NOT EXISTS slug VARCHAR(160) NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS spice_profile VARCHAR(64) NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS is_chef_signature BOOLEAN NOT NULL DEFAULT FALSE;

CREATE UNIQUE INDEX IF NOT EXISTS uq_menu_item_restaurant_slug
    ON menu_items (restaurant_id, slug)
    WHERE slug != '';

CREATE INDEX IF NOT EXISTS ix_menu_items_slug ON menu_items (slug);

CREATE TABLE IF NOT EXISTS menu_item_variants (
    id SERIAL PRIMARY KEY,
    menu_item_id INTEGER NOT NULL REFERENCES menu_items (id) ON DELETE CASCADE,
    label VARCHAR(80) NOT NULL,
    price_paise INTEGER CHECK (price_paise IS NULL OR price_paise >= 0),
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    is_available BOOLEAN NOT NULL DEFAULT TRUE,
    display_order INTEGER NOT NULL DEFAULT 0,
    CONSTRAINT uq_menu_item_variant_label UNIQUE (menu_item_id, label)
);

CREATE INDEX IF NOT EXISTS ix_menu_item_variants_menu_item_id
    ON menu_item_variants (menu_item_id);

ALTER TABLE order_items
    ADD COLUMN IF NOT EXISTS variant_id INTEGER,
    ADD COLUMN IF NOT EXISTS variant_label_snapshot VARCHAR(80) NOT NULL DEFAULT '';

ALTER TABLE invoices
    ADD COLUMN IF NOT EXISTS tax_inclusive_snapshot BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE invoice_items
    ADD COLUMN IF NOT EXISTS variant_label_snapshot VARCHAR(80) NOT NULL DEFAULT '';

COMMIT;
