SET lock_timeout = '2s';
SET statement_timeout = '30s';
ALTER TABLE users DROP COLUMN IF EXISTS age; -- BUG
