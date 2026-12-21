-- Retire offers and preserve all stored orders and inventory associations.
UPDATE plans SET active = 0 WHERE duration_days = 90 AND active = 1;
