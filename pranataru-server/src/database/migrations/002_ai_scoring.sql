-- AI Scoring columns

ALTER TABLE scores ADD COLUMN ai_model_version TEXT;
ALTER TABLE scores ADD COLUMN ai_used INTEGER DEFAULT 0;
