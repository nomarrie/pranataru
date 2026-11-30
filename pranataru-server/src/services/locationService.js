import { v4 as uuid } from 'uuid';
import db from '../database/connection.js';

const stmts = {
  // Match existing location within ~85m (0.0008 deg) so GPS jitter does not spawn duplicate rows
  findByCoords: db.prepare(`
    SELECT * FROM locations
    WHERE ABS(lat - ?) <= 0.0008 AND ABS(lon - ?) <= 0.0008
    ORDER BY ((lat - ?) * (lat - ?) + (lon - ?) * (lon - ?)) ASC
    LIMIT 1
  `),
  insert: db.prepare('INSERT INTO locations (id, lat, lon, kota) VALUES (?, ?, ?, ?)'),
  findById: db.prepare('SELECT * FROM locations WHERE id = ?'),
  findAllWithLatestScore: db.prepare(`
    SELECT l.*,
      s.green_priority_score, s.status, s.reasoning, s.pm25_avg, s.ndvi_value,
      s.ai_model_version, s.ai_used, s.score_source, s.vision_source, s.external_context_json, s.computed_at,
      r.id AS latest_reading_id, r.pm25 AS latest_reading_pm25,
      r.recorded_at AS latest_reading_recorded_at, r.is_valid AS latest_reading_is_valid,
      r.invalid_reason AS latest_reading_invalid_reason,
      r.invalidated_at AS latest_reading_invalidated_at
    FROM locations l
    LEFT JOIN (
      SELECT location_id, green_priority_score, status, reasoning, pm25_avg, ndvi_value,
        ai_model_version, ai_used, score_source, vision_source, external_context_json, computed_at,
        ROW_NUMBER() OVER (PARTITION BY location_id ORDER BY computed_at DESC) AS rn
      FROM scores
    ) s ON l.id = s.location_id AND s.rn = 1
    LEFT JOIN (
      SELECT id, location_id, pm25, recorded_at, is_valid, invalid_reason, invalidated_at,
        ROW_NUMBER() OVER (PARTITION BY location_id ORDER BY recorded_at DESC) AS rn
      FROM readings
    ) r ON l.id = r.location_id AND r.rn = 1
    ORDER BY l.created_at DESC
  `),
  getNdviHistory: db.prepare(`
    SELECT * FROM ndvi_logs
    WHERE location_id = ?
    ORDER BY fetched_at DESC
    LIMIT ?
  `),
  getLatestScore: db.prepare(`
    SELECT * FROM scores
    WHERE location_id = ?
    ORDER BY computed_at DESC
    LIMIT 1
  `),
  getLatestReading: db.prepare(`
    SELECT * FROM readings
    WHERE location_id = ?
    ORDER BY recorded_at DESC
    LIMIT 1
  `),
  getLatestRecommendation: db.prepare(`
    SELECT * FROM recommendations
    WHERE location_id = ?
    ORDER BY created_at DESC
    LIMIT 1
  `),
  updateAreaType: db.prepare('UPDATE locations SET area_type = ? WHERE id = ?'),
};

export function findOrCreate(lat, lon, kota = 'Sensor Lapangan') {
  let location = stmts.findByCoords.get(lat, lon, lat, lat, lon, lon);
  if (!location) {
    const id = uuid();
    stmts.insert.run(id, lat, lon, kota);
    location = stmts.findById.get(id);
  }
  return location;
}

export function findById(id) {
  return stmts.findById.get(id) || null;
}

export function findAllWithLatestScore() {
  return stmts.findAllWithLatestScore.all();
}

export function getNdviHistory(locationId, limit = 20) {
  return stmts.getNdviHistory.all(locationId, limit);
}

export function getLatestScore(locationId) {
  return stmts.getLatestScore.get(locationId) || null;
}

export function getLatestReading(locationId) {
  return stmts.getLatestReading.get(locationId) || null;
}

export function getLatestRecommendation(locationId) {
  return stmts.getLatestRecommendation.get(locationId) || null;
}

export function updateAreaType(locationId, areaType) {
  stmts.updateAreaType.run(areaType, locationId);
  return findById(locationId);
}
