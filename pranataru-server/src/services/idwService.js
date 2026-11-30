/**
 * IDW Interpolation Service — Fallback when AI server is down.
 *
 * Finds nearest BMKG stations from DB and interpolates PM2.5/NDVI.
 */

import db from '../database/connection.js';

const getStations = db.prepare(`
  SELECT l.id, l.lat, l.lon, l.kota, l.provinsi,
         r.pm25,
         (SELECT ndvi_value FROM ndvi_logs WHERE location_id = l.id ORDER BY fetched_at DESC LIMIT 1) as ndvi
  FROM locations l
  LEFT JOIN (
    SELECT location_id, pm25, ROW_NUMBER() OVER (PARTITION BY location_id ORDER BY recorded_at DESC) as rn
    FROM readings
    WHERE is_valid = 1
  ) r ON l.id = r.location_id AND r.rn = 1
  WHERE l.lat IS NOT NULL
`);

function haversineKm(lat1, lon1, lat2, lon2) {
  const R = 6371;
  const dLat = (lat2 - lat1) * Math.PI / 180;
  const dLon = (lon2 - lon1) * Math.PI / 180;
  const a = Math.sin(dLat / 2) ** 2 +
    Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) * Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export function findNearestStations(targetLat, targetLon, field = 'pm25', n = 4) {
  const stations = getStations.all().filter(s => s[field] != null);

  const withDist = stations.map(s => ({
    kota: s.kota,
    lat: s.lat,
    lon: s.lon,
    distance_km: Math.round(haversineKm(targetLat, targetLon, s.lat, s.lon) * 100) / 100,
    value: s[field],
  }));

  withDist.sort((a, b) => a.distance_km - b.distance_km);
  return withDist.slice(0, n);
}

export function idwInterpolate(targetLat, targetLon, stations, power = 2) {
  const valid = stations.filter(s => s.value != null);
  if (valid.length === 0) return null;

  // Exact match
  for (const s of valid) {
    if (s.distance_km < 0.1) return { value: s.value, method: 'exact_match', stations_used: 1 };
  }

  let numerator = 0, denominator = 0;
  const used = [];
  for (const s of valid) {
    if (s.distance_km < 0.01) continue;
    const w = 1 / Math.pow(s.distance_km, power);
    numerator += w * s.value;
    denominator += w;
    used.push({ kota: s.kota, distance_km: s.distance_km });
  }

  if (denominator === 0) return null;

  return {
    value: Math.round((numerator / denominator) * 100) / 100,
    method: `idw_p${power}`,
    stations_used: valid.length,
    nearest: used.slice(0, 3),
  };
}

export function getAreaTypeHeuristic(lat, lon) {
  // Simple heuristics
  const absLat = Math.abs(lat);

  // Coastal check (simplified)
  if (absLat < 1 && lon > 100 && lon < 120) return 'pantai';  // equatorial belt
  if ((absLat > 8 && absLat < 9) && (lon > 114 && lon < 116)) return 'pantai'; // Bali

  // Urban check (near known major cities)
  const urbanCenters = [
    { lat: -6.2, lon: 106.8, radius: 0.5 },   // Jakarta
    { lat: -6.9, lon: 107.6, radius: 0.3 },   // Bandung
    { lat: -7.25, lon: 112.75, radius: 0.3 }, // Surabaya
  ];
  for (const center of urbanCenters) {
    if (Math.abs(lat - center.lat) < center.radius && Math.abs(lon - center.lon) < center.radius) {
      return 'urban';
    }
  }

  return 'desa';
}
