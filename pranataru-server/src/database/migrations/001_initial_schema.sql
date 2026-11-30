-- PranaTaru — Initial Schema
-- All UUIDs stored as TEXT (SQLite has no native UUID type)

CREATE TABLE IF NOT EXISTS _migrations (
  name TEXT PRIMARY KEY,
  applied_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS devices (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  api_key TEXT NOT NULL UNIQUE,
  created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS locations (
  id TEXT PRIMARY KEY,
  lat REAL NOT NULL,
  lon REAL NOT NULL,
  area_type TEXT DEFAULT 'unknown',
  created_at TEXT DEFAULT (datetime('now')),
  UNIQUE(lat, lon)
);

CREATE INDEX IF NOT EXISTS idx_locations_coords ON locations(lat, lon);

CREATE TABLE IF NOT EXISTS readings (
  id TEXT PRIMARY KEY,
  device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
  location_id TEXT NOT NULL REFERENCES locations(id) ON DELETE CASCADE,
  pm25 REAL NOT NULL CHECK(pm25 >= 0),
  lat REAL NOT NULL,
  lon REAL NOT NULL,
  recorded_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_readings_location ON readings(location_id, recorded_at);
CREATE INDEX IF NOT EXISTS idx_readings_device ON readings(device_id, recorded_at);

CREATE TABLE IF NOT EXISTS ndvi_logs (
  id TEXT PRIMARY KEY,
  location_id TEXT NOT NULL REFERENCES locations(id) ON DELETE CASCADE,
  ndvi_value REAL NOT NULL CHECK(ndvi_value >= -1 AND ndvi_value <= 1),
  fetched_at TEXT NOT NULL DEFAULT (datetime('now')),
  source TEXT NOT NULL DEFAULT 'mock'
);

CREATE INDEX IF NOT EXISTS idx_ndvi_location ON ndvi_logs(location_id, fetched_at);

CREATE TABLE IF NOT EXISTS scores (
  id TEXT PRIMARY KEY,
  location_id TEXT NOT NULL REFERENCES locations(id) ON DELETE CASCADE,
  pm25_avg REAL NOT NULL,
  ndvi_value REAL,
  green_priority_score REAL NOT NULL CHECK(green_priority_score >= 0 AND green_priority_score <= 100),
  status TEXT NOT NULL CHECK(status IN ('Rendah', 'Sedang', 'Tinggi')),
  reasoning TEXT,
  computed_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_scores_location ON scores(location_id, computed_at);

CREATE TABLE IF NOT EXISTS recommendations (
  id TEXT PRIMARY KEY,
  location_id TEXT NOT NULL REFERENCES locations(id) ON DELETE CASCADE,
  plant_list TEXT NOT NULL DEFAULT '[]',
  created_at TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_recommendations_location ON recommendations(location_id);
