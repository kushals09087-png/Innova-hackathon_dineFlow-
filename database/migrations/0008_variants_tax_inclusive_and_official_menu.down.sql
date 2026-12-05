-- Revert DineFlow migration 0008.
BEGIN;

ALTER TABLE invoice_items DROP COLUMN IF EXISTS variant_label_snapshot;
ALTER TABLE invoices DROP COLUMN IF EXISTS tax_inclusive_snapshot;

ALTER TABLE order_items
    DROP COLUMN IF EXISTS variant_label_snapshot,
    DROP COLUMN IF EXISTS variant_id;

DROP TABLE IF EXISTS menu_item_variants;

DROP INDEX IF EXISTS uq_menu_item_restaurant_slug;
DROP INDEX IF EXISTS ix_menu_items_slug;

ALTER TABLE menu_items
    DROP COLUMN IF EXISTS is_chef_signature,
    DROP COLUMN IF EXISTS spice_profile,
    DROP COLUMN IF EXISTS slug;

ALTER TABLE restaurant_tax_configs DROP COLUMN IF EXISTS tax_inclusive;
ALTER TABLE restaurants DROP COLUMN IF EXISTS hide_unavailable_items;

COMMIT;
