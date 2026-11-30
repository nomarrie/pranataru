import db from '../database/connection.js';
import { v4 as uuid } from 'uuid';
import * as locationService from './locationService.js';
import eventBus from '../events/index.js';

const insertReading = db.prepare(`
  INSERT INTO readings (
    id, device_id, location_id, pm25, lat, lon, recorded_at,
    pm1, pm10, pm1_cf1, pm25_cf1, pm10_cf1,
    particles_03um, particles_05um, particles_10um, particles_25um, particles_50um, particles_100um,
    raw_payload_json, gateway_version, sensor_source, quality_flag
  )
  VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
`);

export function processReading(data, deviceId) {
  const location = locationService.findOrCreate(data.lat, data.lon);
  const now = data.recorded_at || new Date().toISOString();

  const reading = {
    id: uuid(),
    device_id: deviceId,
    location_id: location.id,
    pm25: data.pm25,
    lat: data.lat,
    lon: data.lon,
    recorded_at: now,
    pm1: data.pm1 ?? null,
    pm10: data.pm10 ?? null,
    pm1_cf1: data.pm1_cf1 ?? null,
    pm25_cf1: data.pm25_cf1 ?? null,
    pm10_cf1: data.pm10_cf1 ?? null,
    particles_03um: data.particles_03um ?? null,
    particles_05um: data.particles_05um ?? null,
    particles_10um: data.particles_10um ?? null,
    particles_25um: data.particles_25um ?? null,
    particles_50um: data.particles_50um ?? null,
    particles_100um: data.particles_100um ?? null,
    gateway_version: data.gateway_version ?? null,
    sensor_source: data.sensor_source ?? 'unknown',
    quality_flag: data.quality_flag ?? 'pilot',
  };

  insertReading.run(
    reading.id, reading.device_id, reading.location_id,
    reading.pm25, reading.lat, reading.lon, reading.recorded_at,
    reading.pm1, reading.pm10, reading.pm1_cf1, reading.pm25_cf1, reading.pm10_cf1,
    reading.particles_03um, reading.particles_05um, reading.particles_10um,
    reading.particles_25um, reading.particles_50um, reading.particles_100um,
    JSON.stringify(data), reading.gateway_version, reading.sensor_source, reading.quality_flag,
  );

  // Trigger downstream services asynchronously
  process.nextTick(() => {
    eventBus.emit('reading:processed', {
      reading,
      location,
    });
  });

  return reading;
}
