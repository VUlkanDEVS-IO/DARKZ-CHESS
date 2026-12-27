-- DARK LOGIN device authorization flow (additive; preserves users and sessions).
CREATE TABLE IF NOT EXISTS device_authorizations (
  device_code_hash TEXT PRIMARY KEY,
  user_code TEXT NOT NULL UNIQUE CHECK (length(user_code) = 8),
  device_label TEXT NOT NULL DEFAULT 'R36S / ArkOS',
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'approved', 'denied', 'consumed', 'expired')),
  user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  approved_at TEXT,
  consumed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_device_authorizations_status_expiry
  ON device_authorizations(status, expires_at);

CREATE INDEX IF NOT EXISTS idx_device_authorizations_user
  ON device_authorizations(user_id, created_at);
