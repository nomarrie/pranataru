CREATE TABLE IF NOT EXISTS external_observations (
  id TEXT PRIMARY KEY,
  provider TEXT NOT NULL,
  data_type TEXT NOT NULL,
  location_id TEXT,
  lat REAL,
  lon REAL,
  request_hash TEXT NOT NULL UNIQUE,
  request_json TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  source_url TEXT,
  fetched_at TEXT NOT NULL DEFAULT (datetime('now')),
  expires_at TEXT NOT NULL,
  FOREIGN KEY (location_id) REFERENCES locations(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_external_observations_provider_type
  ON external_observations(provider, data_type);

CREATE INDEX IF NOT EXISTS idx_external_observations_location
  ON external_observations(location_id, data_type, fetched_at DESC);

ALTER TABLE scores ADD COLUMN external_context_json TEXT;
