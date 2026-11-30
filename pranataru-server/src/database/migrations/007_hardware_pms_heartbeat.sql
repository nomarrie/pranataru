-- Production hardware telemetry fields.
-- Backward-compatible: existing clients can keep sending only pm25/lat/lon.

ALTER TABLE readings ADD COLUMN pm1 REAL;
ALTER TABLE readings ADD COLUMN pm10 REAL;
ALTER TABLE readings ADD COLUMN pm1_cf1 REAL;
ALTER TABLE readings ADD COLUMN pm25_cf1 REAL;
ALTER TABLE readings ADD COLUMN pm10_cf1 REAL;
ALTER TABLE readings ADD COLUMN particles_03um INTEGER;
ALTER TABLE readings ADD COLUMN particles_05um INTEGER;
ALTER TABLE readings ADD COLUMN particles_10um INTEGER;
ALTER TABLE readings ADD COLUMN particles_25um INTEGER;
ALTER TABLE readings ADD COLUMN particles_50um INTEGER;
ALTER TABLE readings ADD COLUMN particles_100um INTEGER;
ALTER TABLE readings ADD COLUMN raw_payload_json TEXT;
ALTER TABLE readings ADD COLUMN gateway_version TEXT;
ALTER TABLE readings ADD COLUMN sensor_source TEXT DEFAULT 'unknown';
ALTER TABLE readings ADD COLUMN quality_flag TEXT DEFAULT 'pilot';

CREATE TABLE IF NOT EXISTS device_heartbeats (
  id TEXT PRIMARY KEY,
  device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
  gateway_version TEXT,
  sensor_status TEXT NOT NULL DEFAULT 'unknown',
  backend_status TEXT NOT NULL DEFAULT 'unknown',
  buffer_count INTEGER NOT NULL DEFAULT 0,
  uptime_seconds INTEGER,
  local_ip TEXT,
  label TEXT,
  metadata_json TEXT,
  reported_at TEXT NOT NULL,
  received_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_device_heartbeats_device_received
  ON device_heartbeats(device_id, received_at DESC);
