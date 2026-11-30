/**
 * Build feature vector for AI server prediction.
 *
 * Mirrors the training pipeline's feature set (14 features).
 */

import db from '../database/connection.js';

const getLocation = db.prepare('SELECT * FROM locations WHERE id = ?');
const getRecentReadings = db.prepare(`
  SELECT pm25, recorded_at FROM readings
  WHERE location_id = ?
    AND COALESCE(is_valid, 1) = 1
  ORDER BY recorded_at DESC LIMIT 25
`);
const getLatestNdvi = db.prepare(`
  SELECT ndvi_value FROM ndvi_logs
  WHERE location_id = ?
  ORDER BY fetched_at DESC LIMIT 1
`);
const getLastTwoNdvi = db.prepare(`
  SELECT ndvi_value FROM ndvi_logs
  WHERE location_id = ?
  ORDER BY fetched_at DESC LIMIT 2
`);

const AREA_TYPES = ['urban', 'pantai', 'desa', 'hotel', 'hutan'];

function normalizeAreaTypeForModel(areaType) {
  const normalized = (areaType || 'unknown').toLowerCase();
  if (['kota', 'urban', 'industrial', 'lahan_kosong', 'tegalan', 'gurun'].includes(normalized)) {
    return 'urban';
  }
  if (AREA_TYPES.includes(normalized)) return normalized;
  return 'unknown';
}

export function buildAiFeatures(locationId) {
  const location = getLocation.get(locationId);
  if (!location) return null;

  const readings = getRecentReadings.all(locationId);
  if (readings.length === 0) return null;

  const pm25Values = readings.map(r => r.pm25);
  const pm25Avg = pm25Values.reduce((a, b) => a + b, 0) / pm25Values.length;
  const pm25Max = Math.max(...pm25Values);
  const pm25Min = Math.min(...pm25Values);
  const pm25Std = Math.sqrt(pm25Values.reduce((sq, v) => sq + (v - pm25Avg) ** 2, 0) / pm25Values.length);

  const ndviRow = getLatestNdvi.get(locationId);
  const ndviValue = ndviRow ? ndviRow.ndvi_value : 0.3;

  const ndviHistory = getLastTwoNdvi.all(locationId);
  const ndviTrend = ndviHistory.length >= 2 ? ndviHistory[0].ndvi_value - ndviHistory[1].ndvi_value : 0;

  const lastReading = readings[0];
  const recordedAt = new Date(lastReading.recorded_at);

  const areaType = normalizeAreaTypeForModel(location.area_type);

  const features = {
    pm25_avg: Math.round(pm25Avg * 10) / 10,
    pm25_max: Math.round(pm25Max * 10) / 10,
    pm25_min: Math.round(pm25Min * 10) / 10,
    pm25_std: Math.round(pm25Std * 10) / 10,
    ndvi_value: Math.round(ndviValue * 100) / 100,
    ndvi_trend: Math.round(ndviTrend * 100) / 100,
    hour_of_day: recordedAt.getUTCHours(),
    day_of_week: recordedAt.getUTCDay(),
    reading_count_24h: readings.length,
  };

  for (const type of AREA_TYPES) {
    features[`area_type_${type}`] = areaType === type ? 1 : 0;
  }

  return features;
}

export { AREA_TYPES };
export { normalizeAreaTypeForModel };
