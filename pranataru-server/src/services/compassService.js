import db from '../database/connection.js';
import config from '../config/index.js';

const getUrgentLocations = db.prepare(`
  SELECT
    l.id AS location_id,
    l.lat,
    l.lon,
    s.green_priority_score,
    s.status,
    s.reasoning
  FROM locations l
  LEFT JOIN scores s
    ON s.location_id = l.id
   AND NOT EXISTS (
      SELECT 1 FROM scores newer
      WHERE newer.location_id = s.location_id
        AND newer.computed_at > s.computed_at
    )
  WHERE s.status = 'Tinggi'
`);

function toRad(deg) {
  return (deg * Math.PI) / 180;
}

function haversineDistance(lat1, lon1, lat2, lon2) {
  const R = 6371000;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a = Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function bearing(lat1, lon1, lat2, lon2) {
  const dLon = toRad(lon2 - lon1);
  const y = Math.sin(dLon) * Math.cos(toRad(lat2));
  const x = Math.cos(toRad(lat1)) * Math.sin(toRad(lat2)) -
    Math.sin(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.cos(dLon);
  let brng = (toDeg(Math.atan2(y, x)) + 360) % 360;
  return Math.round(brng * 10) / 10;
}

function toDeg(rad) {
  return (rad * 180) / Math.PI;
}

export function findNearestTarget(userLat, userLon) {
  const urgentLocations = getUrgentLocations.all();
  if (urgentLocations.length === 0) return null;

  // Calculate distance for all urgent locations
  const withDistance = urgentLocations.map(loc => {
    const score = Number(loc.green_priority_score || 0);
    return {
      ...loc,
      green_priority_score: Math.round(score * 10) / 10,
      status: score >= 70 ? 'Tinggi' : (loc.status || 'Sedang'),
      reasoning: loc.reasoning,
      distance: haversineDistance(userLat, userLon, loc.lat, loc.lon),
    };
  });

  // PRD spec: expand radius incrementally (5km, 10km, 15km, ... up to max)
  const maxRadius = config.compassMaxRadiusKm * 1000;
  const stepMeters = 5000;
  for (let r = stepMeters; r <= maxRadius; r += stepMeters) {
    const inRange = withDistance.filter(loc => loc.distance <= r);
    if (inRange.length > 0) {
      // Pick the HIGHEST scoring one, not closest
      const target = inRange.sort((a, b) => b.green_priority_score - a.green_priority_score)[0];
      const brng = bearing(userLat, userLon, target.lat, target.lon);
      return {
        location_id: target.location_id,
        lat: target.lat,
        lon: target.lon,
        distance_m: Math.round(target.distance),
        bearing_deg: brng,
        score: target.green_priority_score,
        status: target.status,
        reasoning: target.reasoning,
      };
    }
  }

  return null;
}
