-- Revert DineFlow migration 0010.
BEGIN;

ALTER TABLE customers
    DROP COLUMN IF EXISTS preferences_updated_at,
    DROP COLUMN IF EXISTS preferred_narration_voice,
    DROP COLUMN IF EXISTS preferred_narration_language,
    DROP COLUMN IF EXISTS preferred_voice_search_language,
    DROP COLUMN IF EXISTS preferred_ui_language;

COMMIT;
