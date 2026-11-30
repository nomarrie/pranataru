-- Demo provenance + minimal Responsible AI controls

ALTER TABLE scores ADD COLUMN score_source TEXT DEFAULT 'formula-fallback';
ALTER TABLE scores ADD COLUMN vision_source TEXT;

ALTER TABLE photos ADD COLUMN vision_source TEXT DEFAULT 'heuristic';
ALTER TABLE photos ADD COLUMN vision_reasoning TEXT;
ALTER TABLE photos ADD COLUMN soil TEXT;
ALTER TABLE photos ADD COLUMN sunlight TEXT;
ALTER TABLE photos ADD COLUMN moisture TEXT;
ALTER TABLE photos ADD COLUMN ground TEXT;

ALTER TABLE readings ADD COLUMN is_valid INTEGER NOT NULL DEFAULT 1;
ALTER TABLE readings ADD COLUMN invalid_reason TEXT;
ALTER TABLE readings ADD COLUMN invalidated_at TEXT;
