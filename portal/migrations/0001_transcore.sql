-- Better Auth creates its own user, session, account, and verification tables
-- with `npm run db:migrate`. Run this file afterward for TransCore entitlements.
CREATE TABLE IF NOT EXISTS transcore_customer_access (
  user_id TEXT PRIMARY KEY REFERENCES "user" (id) ON DELETE CASCADE,
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'approved', 'denied', 'revoked')),
  trial_days INTEGER,
  trial_starts_at TIMESTAMPTZ,
  trial_expires_at TIMESTAMPTZ,
  updated_by TEXT,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CHECK (trial_days IS NULL OR trial_days BETWEEN 1 AND 365)
);

CREATE TABLE IF NOT EXISTS transcore_device_logins (
  id UUID PRIMARY KEY,
  device_code_hash TEXT NOT NULL UNIQUE,
  user_code TEXT NOT NULL UNIQUE,
  machine_id TEXT NOT NULL,
  device_name TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'authorized', 'denied', 'expired')),
  user_id TEXT REFERENCES "user" (id) ON DELETE SET NULL,
  license_envelope JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  expires_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS transcore_device_logins_status_expiry_idx
  ON transcore_device_logins (status, expires_at);
CREATE INDEX IF NOT EXISTS transcore_customer_access_status_idx
  ON transcore_customer_access (status, trial_expires_at);
