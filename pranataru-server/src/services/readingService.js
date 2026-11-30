import db from '../database/connection.js';
import { computeAndSave } from './scoringService.js';

const getReading = db.prepare('SELECT * FROM readings WHERE id = ?');
const invalidateStmt = db.prepare(`
  UPDATE readings
  SET is_valid = 0, invalid_reason = ?, invalidated_at = ?
  WHERE id = ?
`);

export async function invalidate(readingId, reason = '') {
  const reading = getReading.get(readingId);
  if (!reading) throw new Error('Reading not found');
  invalidateStmt.run(reason || 'Ditandai invalid oleh operator', new Date().toISOString(), readingId);
  await computeAndSave(reading.location_id);
  return getReading.get(readingId);
}
