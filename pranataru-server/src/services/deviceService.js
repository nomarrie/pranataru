import { v4 as uuid } from 'uuid';
import db from '../database/connection.js';

const stmts = {
  findByApiKey: db.prepare('SELECT * FROM devices WHERE api_key = ?'),
  findById: db.prepare('SELECT * FROM devices WHERE id = ?'),
  create: db.prepare('INSERT INTO devices (id, name, api_key) VALUES (?, ?, ?)'),
  insertHeartbeat: db.prepare(`
    INSERT INTO device_heartbeats (
      id, device_id, gateway_version, sensor_status, backend_status,
      buffer_count, uptime_seconds, local_ip, label, metadata_json, reported_at
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
  `),
  listWithStatus: db.prepare(`
    SELECT
      d.id,
      d.name,
      d.api_key,
      COUNT(r.id) AS reading_count,
      MAX(r.recorded_at) AS last_seen_at,
      (
        SELECT latest.pm25
        FROM readings latest
        WHERE latest.device_id = d.id
        ORDER BY latest.recorded_at DESC
        LIMIT 1
      ) AS latest_pm25
    FROM devices d
    LEFT JOIN readings r ON r.device_id = d.id
    GROUP BY d.id
    ORDER BY d.name ASC
  `),
  latestHeartbeat: db.prepare(`
    SELECT *
    FROM device_heartbeats
    WHERE device_id = ?
    ORDER BY received_at DESC
    LIMIT 1
  `),
};

export function findByApiKey(apiKey) {
  let device = stmts.findByApiKey.get(apiKey) || null;
  if (!device && typeof apiKey === 'string' && apiKey.startsWith('ecokey-')) {
    device = stmts.findByApiKey.get(apiKey.replace(/^ecokey-/, 'pranataru-')) || null;
  }
  return device;
}

export function findById(id) {
  return stmts.findById.get(id) || null;
}

export function create(name, apiKey) {
  const id = uuid();
  stmts.create.run(id, name, apiKey);
  return findById(id);
}

export function listWithStatus() {
  const now = Date.now();
  return stmts.listWithStatus.all().map(device => {
    const lastSeenMs = device.last_seen_at ? new Date(device.last_seen_at).getTime() : null;
    const ageMinutes = Number.isFinite(lastSeenMs)
      ? Math.max(0, Math.round((now - lastSeenMs) / 60000))
      : null;
    const heartbeat = stmts.latestHeartbeat.get(device.id) || null;
    const heartbeatMs = heartbeat?.received_at ? new Date(heartbeat.received_at).getTime() : null;
    const heartbeatAgeMinutes = Number.isFinite(heartbeatMs)
      ? Math.max(0, Math.round((now - heartbeatMs) / 60000))
      : null;

    return {
      id: device.id,
      name: device.name,
      api_key_masked: device.api_key
        ? `${device.api_key.slice(0, 4)}****${device.api_key.slice(-3)}`
        : null,
      reading_count: Number(device.reading_count || 0),
      last_seen_at: device.last_seen_at,
      last_seen_age_minutes: ageMinutes,
      latest_pm25: device.latest_pm25,
      online: ageMinutes !== null && ageMinutes <= 10,
      heartbeat: heartbeat ? {
        gateway_version: heartbeat.gateway_version,
        sensor_status: heartbeat.sensor_status,
        backend_status: heartbeat.backend_status,
        buffer_count: Number(heartbeat.buffer_count || 0),
        uptime_seconds: heartbeat.uptime_seconds,
        local_ip: heartbeat.local_ip,
        label: heartbeat.label,
        reported_at: heartbeat.reported_at,
        received_at: heartbeat.received_at,
        age_minutes: heartbeatAgeMinutes,
        online: heartbeatAgeMinutes !== null && heartbeatAgeMinutes <= 10,
      } : null,
    };
  });
}

export function recordHeartbeat(deviceId, data) {
  const heartbeat = {
    id: uuid(),
    device_id: deviceId,
    gateway_version: data.gateway_version || null,
    sensor_status: data.sensor_status || 'unknown',
    backend_status: data.backend_status || 'unknown',
    buffer_count: data.buffer_count || 0,
    uptime_seconds: data.uptime_seconds ?? null,
    local_ip: data.local_ip || null,
    label: data.label || null,
    metadata_json: JSON.stringify(data.metadata || {}),
    reported_at: data.reported_at || new Date().toISOString(),
  };

  stmts.insertHeartbeat.run(
    heartbeat.id, heartbeat.device_id, heartbeat.gateway_version,
    heartbeat.sensor_status, heartbeat.backend_status, heartbeat.buffer_count,
    heartbeat.uptime_seconds, heartbeat.local_ip, heartbeat.label,
    heartbeat.metadata_json, heartbeat.reported_at,
  );

  return heartbeat;
}
