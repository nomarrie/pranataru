import db from '../database/connection.js';

function escapeCsv(value) {
  if (value === null || value === undefined) return '';
  let str = String(value);
  if (/^[=+\-@]/.test(str)) {
    str = `'${str}`;
  }
  if (str.includes(',') || str.includes('"') || str.includes('\n')) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function toCsv(rows) {
  if (rows.length === 0) return '';
  const headers = Object.keys(rows[0]);
  const lines = [];
  lines.push(headers.map(escapeCsv).join(','));
  for (const row of rows) {
    lines.push(headers.map(h => escapeCsv(row[h])).join(','));
  }
  return lines.join('\n');
}

export function generateReport({ from, to, format, location_id }) {
  let sql = `
    SELECT r.id, r.pm25, r.pm1, r.pm10,
           r.pm1_cf1, r.pm25_cf1, r.pm10_cf1,
           r.particles_03um, r.particles_05um, r.particles_10um,
           r.particles_25um, r.particles_50um, r.particles_100um,
           r.sensor_source, r.quality_flag, r.gateway_version,
           r.lat, r.lon, r.recorded_at,
           d.name AS device_name, l.area_type
    FROM readings r
    JOIN devices d ON d.id = r.device_id
    JOIN locations l ON l.id = r.location_id
    WHERE 1=1
  `;
  const params = [];

  if (from) { sql += ' AND r.recorded_at >= ?'; params.push(from); }
  if (to) { sql += ' AND r.recorded_at <= ?'; params.push(to); }
  if (location_id) { sql += ' AND r.location_id = ?'; params.push(location_id); }

  sql += ' ORDER BY r.recorded_at DESC';

  const rows = db.prepare(sql).all(...params);

  if (format === 'csv') {
    return { data: toCsv(rows), contentType: 'text/csv', filename: `pranataru-report-${Date.now()}.csv` };
  }

  return { data: JSON.stringify(rows, null, 2), contentType: 'application/json', filename: `pranataru-report-${Date.now()}.json` };
}

export function generateSummary() {
  const totalLocations = db.prepare('SELECT COUNT(*) AS count FROM locations').get();
  const totalReadings = db.prepare('SELECT COUNT(*) AS count FROM readings').get();

  const avgScore = db.prepare(`
    SELECT COALESCE(AVG(s.green_priority_score), 0) AS avg_score
    FROM (
      SELECT green_priority_score, ROW_NUMBER() OVER (PARTITION BY location_id ORDER BY computed_at DESC) AS rn
      FROM scores
    ) s
    WHERE s.rn = 1
  `).get();

  const statusBreakdown = db.prepare(`
    SELECT s.status, COUNT(*) AS count
    FROM (
      SELECT location_id, status, ROW_NUMBER() OVER (PARTITION BY location_id ORDER BY computed_at DESC) AS rn
      FROM scores
    ) s
    WHERE s.rn = 1
    GROUP BY s.status
  `).all();

  const latestUpdate = db.prepare('SELECT MAX(recorded_at) AS last_reading FROM readings').get();

  return {
    total_locations: totalLocations.count,
    total_readings: totalReadings.count,
    avg_score: Math.round(avgScore.avg_score * 10) / 10,
    status_breakdown: statusBreakdown.reduce((acc, row) => {
      acc[row.status] = row.count;
      return acc;
    }, {}),
    last_reading: latestUpdate?.last_reading || null,
  };
}
