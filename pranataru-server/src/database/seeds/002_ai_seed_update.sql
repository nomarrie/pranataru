-- Update existing scores with AI metadata
UPDATE scores SET ai_model_version = 'seed-data', ai_used = 0 WHERE ai_model_version IS NULL;
