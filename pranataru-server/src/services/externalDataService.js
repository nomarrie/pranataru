import crypto from 'node:crypto';
import { v4 as uuid } from 'uuid';
import db from '../database/connection.js';
import config from '../config/index.js';
import * as locationService from './locationService.js';

const DEFAULT_TTL_MS = 60 * 60 * 1000;
const HEADERS = { Accept: 'application/json' };

const stmts = {
  findFreshByHash: db.prepare(`
    SELECT * FROM external_observations
    WHERE request_hash = ?
      AND datetime(expires_at) > datetime('now')
    ORDER BY fetched_at DESC
    LIMIT 1
  `),
  insert: db.prepare(`
    INSERT OR REPLACE INTO external_observations (
      id, provider, data_type, location_id, lat, lon, request_hash,
      request_json, payload_json, source_url, fetched_at, expires_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
  `),
  latestByLocation: db.prepare(`
    SELECT * FROM external_observations
    WHERE location_id = ?
    ORDER BY fetched_at DESC
    LIMIT ?
  `),
  latestByLocationType: db.prepare(`
    SELECT * FROM external_observations
    WHERE location_id = ?
      AND data_type = ?
    ORDER BY fetched_at DESC
    LIMIT 1
  `),
};

function stableJson(value) {
  if (value === null || typeof value !== 'object') return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(stableJson).join(',')}]`;
  return `{${Object.keys(value).sort().map(key => `${JSON.stringify(key)}:${stableJson(value[key])}`).join(',')}}`;
}

function requestHash(provider, dataType, request) {
  return crypto
    .createHash('sha256')
    .update(`${provider}:${dataType}:${stableJson(request)}`)
    .digest('hex');
}

function parseObservation(row, cached = true) {
  if (!row) return null;
  return {
    id: row.id,
    provider: row.provider,
    data_type: row.data_type,
    location_id: row.location_id,
    lat: row.lat,
    lon: row.lon,
    request_hash: row.request_hash,
    request: JSON.parse(row.request_json || '{}'),
    payload: JSON.parse(row.payload_json || '{}'),
    source_url: row.source_url,
    fetched_at: row.fetched_at,
    expires_at: row.expires_at,
    cached,
  };
}

function expiry(ttlMs = DEFAULT_TTL_MS) {
  return new Date(Date.now() + ttlMs).toISOString();
}

function assertLocation(locationId) {
  if (!locationId) return;
  if (!locationService.findById(locationId)) {
    throw new Error('Location not found');
  }
}

async function fetchAiExternal(path) {
  if (!config.aiServerUrl) {
    throw new Error('AI server URL is not configured');
  }
  const res = await fetch(`${config.aiServerUrl}/api/v1/external${path}`, {
    headers: HEADERS,
    signal: AbortSignal.timeout(config.aiTimeoutMs),
  });
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`External data fetch failed (${res.status}): ${text.slice(0, 240)}`);
  }
  const json = await res.json();
  if (!json.success) {
    throw new Error(json.error?.message || json.detail || 'External data response was not successful');
  }
  return json.data;
}

function saveObservation({ provider, dataType, locationId = null, lat = null, lon = null, request, payload, ttlMs = DEFAULT_TTL_MS }) {
  const hash = requestHash(provider, dataType, request);
  const now = new Date().toISOString();
  const sourceUrl = payload?.source_url || request?.source_url || null;
  stmts.insert.run(
    uuid(),
    provider,
    dataType,
    locationId,
    lat,
    lon,
    hash,
    JSON.stringify(request),
    JSON.stringify(payload),
    sourceUrl,
    now,
    expiry(ttlMs),
  );
  return parseObservation(stmts.findFreshByHash.get(hash), false);
}

async function cachedFetch({ provider, dataType, locationId = null, lat, lon, params = {}, path, ttlMs }) {
  const request = { lat, lon, ...params, path };
  const hash = requestHash(provider, dataType, request);
  const cached = parseObservation(stmts.findFreshByHash.get(hash), true);
  if (cached) return cached;

  const payload = await fetchAiExternal(path);
  return saveObservation({
    provider,
    dataType,
    locationId,
    lat,
    lon,
    request,
    payload,
    ttlMs,
  });
}

function queryString(params) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') {
      search.set(key, String(value));
    }
  }
  return search.toString();
}

export async function getStatus() {
  if (!config.aiServerUrl) {
    return {
      ai_server_url: null,
      sources: {},
      online: false,
    };
  }
  const res = await fetch(`${config.aiServerUrl}/api/v1/external/status`, {
    headers: HEADERS,
    signal: AbortSignal.timeout(3000),
  });
  if (!res.ok) throw new Error(`External status failed (${res.status})`);
  const json = await res.json();
  return {
    ai_server_url: config.aiServerUrl,
    online: true,
    sources: json.data || {},
  };
}

export async function getWeather({ lat, lon, locationId = null, start, end }) {
  assertLocation(locationId);
  const params = { lat, lon, start, end };
  return cachedFetch({
    provider: 'nasa_power',
    dataType: 'weather_daily',
    locationId,
    lat,
    lon,
    params,
    path: `/weather/nasa-power?${queryString(params)}`,
    ttlMs: 6 * DEFAULT_TTL_MS,
  });
}

export async function getAirQuality({ lat, lon, locationId = null }) {
  assertLocation(locationId);
  const [openMeteo, openAq] = await Promise.allSettled([
    cachedFetch({
      provider: 'open_meteo',
      dataType: 'air_quality_modelled',
      locationId,
      lat,
      lon,
      params: { lat, lon },
      path: `/air-quality/open-meteo?${queryString({ lat, lon })}`,
      ttlMs: DEFAULT_TTL_MS,
    }),
    cachedFetch({
      provider: 'openaq',
      dataType: 'air_quality_locations',
      locationId,
      lat,
      lon,
      params: { lat, lon, radius: 25000, parameter_id: 2, limit: 100 },
      path: `/air-quality/openaq/locations?${queryString({ lat, lon, radius: 25000, parameter_id: 2, limit: 100 })}`,
      ttlMs: 6 * DEFAULT_TTL_MS,
    }),
  ]);

  return {
    open_meteo: openMeteo.status === 'fulfilled' ? openMeteo.value : { error: openMeteo.reason?.message || 'Open-Meteo failed' },
    openaq: openAq.status === 'fulfilled' ? openAq.value : { error: openAq.reason?.message || 'OpenAQ failed' },
  };
}

export async function matchSpecies(name) {
  const params = { name };
  return cachedFetch({
    provider: 'gbif',
    dataType: 'species_match',
    params,
    path: `/species/gbif/match?${queryString(params)}`,
    ttlMs: 24 * DEFAULT_TTL_MS,
  });
}

export async function getLocationContext(locationId) {
  const location = locationService.findById(locationId);
  if (!location) throw new Error('Location not found');
  const lat = Number(location.lat);
  const lon = Number(location.lon);
  const [weather, airQuality] = await Promise.allSettled([
    getWeather({ lat, lon, locationId }),
    getAirQuality({ lat, lon, locationId }),
  ]);

  return {
    location_id: locationId,
    lat,
    lon,
    weather: weather.status === 'fulfilled' ? weather.value : { error: weather.reason?.message || 'Weather fetch failed' },
    air_quality: airQuality.status === 'fulfilled' ? airQuality.value : { error: airQuality.reason?.message || 'Air quality fetch failed' },
    fetched_at: new Date().toISOString(),
  };
}

export function latestForLocation(locationId, limit = 10) {
  return stmts.latestByLocation.all(locationId, limit).map(row => parseObservation(row, true));
}

export function latestContextSummary(locationId) {
  const rows = stmts.latestByLocation.all(locationId, 20).map(row => parseObservation(row, true));
  const byType = {};
  for (const row of rows) {
    if (!byType[row.data_type]) byType[row.data_type] = row;
  }
  return {
    sources: rows.map(row => ({
      provider: row.provider,
      data_type: row.data_type,
      source_url: row.source_url,
      fetched_at: row.fetched_at,
      expires_at: row.expires_at,
    })),
    weather_source: byType.weather_daily?.provider || null,
    air_quality_sources: rows
      .filter(row => row.data_type.startsWith('air_quality'))
      .map(row => row.provider),
  };
}
