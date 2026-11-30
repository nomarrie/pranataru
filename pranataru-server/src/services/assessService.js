/**
 * Assess Location Service
 *
 * Calls AI server /api/v1/assess for arbitrary GPS coordinates.
 * Falls back to local IDW + formula if AI is unavailable.
 */

import config from '../config/index.js';
import { findNearestStations, idwInterpolate, getAreaTypeHeuristic } from './idwService.js';
import { applyModifiers } from './scoringModifier.js';
import { getPlantRecommendations } from './plantCatalogService.js';

function clamp(v, min, max) { return Math.min(Math.max(v, min), max); }
function normalize(v, min, max) { return clamp((v - min) / (max - min), 0, 1); }

function computeFormula(pm25, ndvi) {
  const pm25Norm = normalize(pm25, 0, 150);
  const ndviNorm = normalize(ndvi, -1, 1);
  const score = Math.round(((0.6 * pm25Norm + 0.4 * (1 - ndviNorm)) * 100) * 10) / 10;
  const status = score <= 40 ? 'Rendah' : score <= 70 ? 'Sedang' : 'Tinggi';
  const pDesc = pm25 <= 50 ? 'baik' : pm25 <= 100 ? 'sedang' : 'tinggi';
  const nDesc = ndvi >= 0.5 ? 'baik' : ndvi >= 0.2 ? 'cukup' : 'rendah';
  const reasoning = `PM2.5 ${pm25} µg/m³ (${pDesc}). NDVI ${ndvi} (${nDesc}). Prioritas ${status.toLowerCase()}.`;
  return { score, status, reasoning };
}

const cache = new Map();
const CACHE_TTL = 3600_000; // 1 hour

function getCacheKey(lat, lon) {
  return `${lat.toFixed(4)},${lon.toFixed(4)}`;
}

function getCached(key) {
  const entry = cache.get(key);
  if (entry && Date.now() - entry.ts < CACHE_TTL) return entry.data;
  cache.delete(key);
  return null;
}

function setCache(key, data) {
  cache.set(key, { data, ts: Date.now() });
}

export async function assessLocation(lat, lon, nNeighbors = 4) {
  const cacheKey = getCacheKey(lat, lon);
  const cached = getCached(cacheKey);
  if (cached) return { ...cached, cached: true };

  // Try AI server
  if (config.aiServerUrl) {
    try {
      const url = `${config.aiServerUrl}/api/v1/assess?lat=${lat}&lon=${lon}&n_neighbors=${nNeighbors}`;
      const res = await fetch(url, { signal: AbortSignal.timeout(config.aiTimeoutMs) });
      if (res.ok) {
        const json = await res.json();
        if (json.success) {
          setCache(cacheKey, json.data);
          return json.data;
        }
      }
    } catch (err) {
      console.warn(`[Assess] AI error: ${err.message}, using fallback`);
    }
  }

  // Fallback: local interpolation + formula
  const areaType = getAreaTypeHeuristic(lat, lon);
  const pm25Stations = findNearestStations(lat, lon, 'pm25', nNeighbors);
  const pm25Result = idwInterpolate(lat, lon, pm25Stations);
  const pm25 = pm25Result?.value ?? 40;

  const ndviStations = findNearestStations(lat, lon, 'ndvi', nNeighbors);
  const ndviResult = idwInterpolate(lat, lon, ndviStations);
  const ndvi = ndviResult?.value ?? 0.3;

  const rawFormula = computeFormula(pm25, ndvi);
  const nearestKm = pm25Stations[0]?.distance_km ?? 50;
  const mod = applyModifiers({
    rfScore: rawFormula.score,
    pm25,
    ndvi,
    areaType,
    lat,
    lon,
    nearestStationKm: nearestKm,
  });
  const formula = {
    score: mod.finalScore,
    status: mod.status,
    reasoning: rawFormula.reasoning,
    breakdown: mod.breakdown,
  };
  const plants = getPlantRecommendations(areaType, formula.status, 4);
  const totalCo2 = plants.reduce((s, p) => s + (p.co2KgPerTahun || 0), 0) * 0.8;

  const result = {
    location: {
      lat, lon, area_type: areaType,
      nearest_stations: pm25Stations.slice(0, 4).map(s => ({ kota: s.kota, distance_km: s.distance_km, pm25: s.value })),
    },
    pm25: { value: pm25, method: 'idw_fallback', stations_used: pm25Stations.length },
    ndvi: { value: ndvi, method: 'idw_fallback', stations_used: ndviStations.length },
    green_priority_score: formula.score,
    status: formula.status,
    reasoning: formula.reasoning,
    feature_importance: { pm25_avg: 0.6, ndvi_value: 0.4 },
    recommendations: plants,
    co2_estimation: { total_per_year: Math.round(totalCo2 * 10) / 10, methodology: 'Estimasi dengan survival rate 80%' },
    saran_aksi: `Lakukan penanaman di area ${areaType} dengan prioritas ${formula.status.toLowerCase()}.`,
    model_version: 'formula-fallback',
    score_source: 'formula-fallback',
    vision_source: null,
    computed_at: new Date().toISOString(),
  };

  setCache(cacheKey, result);
  return result;
}
