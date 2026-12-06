-- DineFlow migration 0010: Customer multilingual UI and voice preferences persistence.
BEGIN;

ALTER TABLE customers
    ADD COLUMN IF NOT EXISTS preferred_ui_language VARCHAR(16) NOT NULL DEFAULT 'en-IN',
    ADD COLUMN IF NOT EXISTS preferred_voice_search_language VARCHAR(16) NOT NULL DEFAULT 'auto',
    ADD COLUMN IF NOT EXISTS preferred_narration_language VARCHAR(16) NOT NULL DEFAULT 'en-IN',
    ADD COLUMN IF NOT EXISTS preferred_narration_voice VARCHAR(80) NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS preferences_updated_at TIMESTAMP WITH TIME ZONE;

COMMIT;
