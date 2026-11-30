/**
 * Scoring Modifier (JS) — Two-Stage Hybrid for BE fallback
 *
 * Mirrors Python scoring_modifier.py logic.
 */

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DATA_DIR = path.resolve(__dirname, '../../data');

// ── Modifier params ──
const AREA_MULTIPLIERS = {
  kota: 1.35, urban: 1.35, industrial: 1.40, hotel: 1.15,
  pantai: 0.85, gurun: 1.15, desa: 0.75, hutan: 0.55,
  lahan_kosong: 1.45, tegalan: 1.20, unknown: 1.00,
};

const POP_BONUS = { megacity: 18, big: 12, medium: 6, small: 2, rural: 0 };

const ELEVATION_BANDS = [
  [0, 500, 1.00], [500, 1000, 0.92], [1000, 2000, 0.82], [2000, 99999, 0.72],
];

const DISTANCE_CONFIDENCE = [
  [5, 1.00], [20, 0.95], [50, 0.88], [100, 0.78], [99999, 0.60],
];

// ── Load data ──
function loadJson(name) {
  try {
    const p = path.join(DATA_DIR, name);
    return JSON.parse(fs.readFileSync(p, 'utf-8'));
  } catch {
    return null;
  }
}

const cityData = loadJson('city_population.json');
const industryData = loadJson('industrial_zones.json');
const elevationData = loadJson('elevation_grid.json');

const CITIES = cityData?.cities ?? [];
const ZONES = industryData?.zones ?? [];
const ELEV_CELLS = elevationData?.cells ?? {};
const ELEV_RES = elevationData?.resolution ?? 0.5;

// ── Helpers ──
function haversineKm(lat1, lon1, lat2, lon2) {
  const R = 6371;
  const dLat = (lat2 - lat1) * Math.PI / 180;
  const dLon = (lon2 - lon1) * Math.PI / 180;
  const a = Math.sin(dLat / 2) ** 2
    + Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) * Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

// ── Modifier functions ──

export function getAreaMultiplier(areaType) {
  return AREA_MULTIPLIERS[areaType] ?? 1.0;
}

export function getPopulationProxy(lat, lon) {
  const distances = CITIES.map(c => ({ ...c, d: haversineKm(lat, lon, c.lat, c.lon) }));
  distances.sort((a, b) => a.d - b.d);

  const nearest = distances[0];
  if (nearest?.d < 5) return POP_BONUS[nearest.tier] ?? 0;

  let totalW = 0, weighted = 0;
  for (const c of distances.slice(0, 3)) {
    const w = c.d < 1 ? 1 : 1 / c.d;
    weighted += (POP_BONUS[c.tier] ?? 0) * w;
    totalW += w;
  }
  return totalW > 0 ? Math.round(weighted / totalW) : 0;
}

export function getElevationFactor(lat, lon) {
  const cellLat = lat >= 0
    ? Math.round(lat / ELEV_RES) * ELEV_RES + ELEV_RES / 2
    : Math.round(lat / ELEV_RES) * ELEV_RES - ELEV_RES / 2;
  const cellLon = lon >= 0
    ? Math.round(lon / ELEV_RES) * ELEV_RES + ELEV_RES / 2
    : Math.round(lon / ELEV_RES) * ELEV_RES - ELEV_RES / 2;
  const key = `${cellLat.toFixed(1)},${cellLon.toFixed(1)}`;
  const elev = ELEV_CELLS[key] ?? 50;

  for (const [lo, hi, factor] of ELEVATION_BANDS) {
    if (elev >= lo && elev < hi) return factor;
  }
  return 1.0;
}

export function getIndustryPenalty(lat, lon) {
  let penalty = 0;
  for (const z of ZONES) {
    const d = haversineKm(lat, lon, z.lat, z.lon);
    const r = z.radius_km ?? 5;
    if (d < r) {
      const factor = 1 - (d / r) ** 2;
      const base = z.type === 'powerplant' ? 15 : z.type === 'industrial' ? 12 : 8;
      penalty = Math.max(penalty, Math.round(base * factor));
    } else if (d < r * 3) {
      const factor = Math.max(0, (r * 3 - d) / (r * 2));
      const base = z.type?.includes?.('industrial') ? 8 : 5;
      penalty = Math.max(penalty, Math.round(base * factor));
    }
  }
  return penalty;
}

export function getDistanceConfidence(nearestStationKm) {
  for (const [maxKm, factor] of DISTANCE_CONFIDENCE) {
    if (nearestStationKm <= maxKm) return factor;
  }
  return 0.60;
}

export function applyModifiers({ rfScore, pm25, ndvi, areaType, lat, lon, nearestStationKm = 50 }) {
  const areaMult = getAreaMultiplier(areaType);
  const popBonus = getPopulationProxy(lat, lon);
  const elevFactor = getElevationFactor(lat, lon);
  const industryPenalty = getIndustryPenalty(lat, lon);
  const confidence = getDistanceConfidence(nearestStationKm);

  // NDVI degradation floor
  let ndviFloor = 0;
  if (ndvi < 0.12) ndviFloor = Math.round((0.12 - ndvi) * 150);

  const afterArea = rfScore * areaMult;
  const afterElev = afterArea * elevFactor;
  const afterPop = afterElev + popBonus;
  const afterIndustry = afterPop + industryPenalty;
  const afterNdviFloor = afterIndustry + ndviFloor;

  let final = Math.round(Math.max(0, Math.min(100, afterNdviFloor * confidence)) * 10) / 10;

  // Enforce minimum for degraded land
  if (ndvi < 0.1 && final < 50) final = Math.round((50 + (0.1 - ndvi) * 100) * 10) / 10;

  const status = final <= 40 ? 'Rendah' : final <= 70 ? 'Sedang' : 'Tinggi';

  return {
    finalScore: final,
    status,
    breakdown: {
      baseRfScore: Math.round(rfScore * 10) / 10,
      areaMultiplier: Math.round(areaMult * 100) / 100,
      afterArea: Math.round(afterArea * 10) / 10,
      elevationFactor: Math.round(elevFactor * 100) / 100,
      afterElevation: Math.round(afterElev * 10) / 10,
      populationBonus: popBonus,
      afterPopulation: Math.round(afterPop * 10) / 10,
      industryPenalty,
      afterIndustry: Math.round(afterIndustry * 10) / 10,
      ndviDegradationFloor: ndviFloor,
      afterNdviFloor: Math.round(afterNdviFloor * 10) / 10,
      distanceConfidence: Math.round(confidence * 100) / 100,
      closestStationKm: Math.round(nearestStationKm * 10) / 10,
    },
  };
}
