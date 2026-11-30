CREATE TABLE IF NOT EXISTS photos (
  id TEXT PRIMARY KEY,
  location_id TEXT NOT NULL REFERENCES locations(id) ON DELETE CASCADE,
  filename TEXT NOT NULL,
  area_type_result TEXT,
  confidence REAL,
  uploaded_at TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_photos_location ON photos(location_id);
