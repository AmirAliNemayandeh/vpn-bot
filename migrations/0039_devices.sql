-- Which devices are signed in to the owner panel.
ALTER TABLE panel_tokens ADD COLUMN agent TEXT NOT NULL DEFAULT '';
