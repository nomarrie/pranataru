import 'dotenv/config';

const config = Object.freeze({
  port: parseInt(process.env.PORT, 10) || 3000,
  nodeEnv: process.env.NODE_ENV || 'development',
  dbPath: process.env.DB_PATH || './data/pranataru.db',
  corsOrigin: process.env.CORS_ORIGIN || 'http://localhost:5173',
  apiKeyHeader: process.env.API_KEY_HEADER || 'x-api-key',
  ndviCronSchedule: process.env.NDVI_CRON_SCHEDULE || '0 0 * * 0',
  compassMaxRadiusKm: parseFloat(process.env.COMPASS_MAX_RADIUS_KM) || 20,
  nominatimUserAgent: process.env.NOMINATIM_USER_AGENT || 'PranaTaruAI/1.0',
  isDev: (process.env.NODE_ENV || 'development') === 'development',
  // AI Server
  aiServerUrl: process.env.AI_SERVER_URL || 'http://localhost:8000',
  aiTimeoutMs: parseInt(process.env.AI_TIMEOUT_MS, 10) || 30000,
  aiFallbackEnabled: process.env.AI_FALLBACK_ENABLED !== 'false',
});

export default config;
