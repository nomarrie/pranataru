import * as iotService from '../services/iotService.js';
import { AppError } from '../middleware/errorHandler.js';
import { emitIotToDevice } from '../websocket/wsService.js';

// ── Pi: register & get pairing code ──────────────────────────────────────
// POST /api/v1/iot/register  (auth: x-api-key)
export function register(req, res, next) {
  try {
    const deviceId = req.device.id;
    const result = iotService.registerDevice(deviceId);
    if (result.paired) {
      emitIotToDevice(deviceId, 'iot:paired', {
        device_id: deviceId,
        peer_label: result.peer_label || 'HP',
      });
    }
    res.json({ success: true, data: result });
  } catch (err) { next(err); }
}

// ── HP: check pairing status by code ─────────────────────────────────────
// GET /api/v1/iot/pair/status?code=XXXXXX  (no auth)
export function pairingStatus(req, res, next) {
  try {
    const { code } = req.query;
    if (!code) return next(new AppError('code query param required', 400));
    const data = iotService.getPairingStatus(code);
    res.json({ success: true, data });
  } catch (err) { next(err); }
}

// ── HP: submit code → get session_token ──────────────────────────────────
// POST /api/v1/iot/pair  (no auth)
export function pair(req, res, next) {
  try {
    const { code, label } = req.body;
    if (!code) return next(new AppError('code required', 400));
    const result = iotService.pairWithCode(code, label);
    if (!result.ok) return next(new AppError(result.error, 401));
    emitIotToDevice(result.device_id, 'iot:paired', {
      device_id: result.device_id,
      peer_label: result.peer_label || label || 'HP',
    });
    res.json({ success: true, data: {
      session_token: result.session_token,
      device_id: result.device_id,
      expires_in: result.expires_in,
    } });
  } catch (err) { next(err); }
}

// ── HP: push GPS + env data → server stores for Pi ───────────────────────
// POST /api/v1/iot/env  (auth: X-Session-Token header)
export function pushEnv(req, res, next) {
  try {
    const token = req.headers['x-session-token'];
    const deviceId = iotService.validateSession(token);
    if (!deviceId) return next(new AppError('Invalid or expired session token', 401));

    const allowed = ['lat','lon','accuracy','heading','ndvi','lst','no2','pm25_gee','score','status','area_type'];
    const data = {};
    for (const key of allowed) {
      if (req.body[key] != null) data[key] = req.body[key];
    }
    iotService.setMobileEnv(deviceId, data);
    emitIotToDevice(deviceId, 'iot:env', { ...data, updated_at: new Date().toISOString() });
    res.json({ success: true, data: { received: true } });
  } catch (err) { next(err); }
}

// ── Pi: poll GPS + env data from HP ──────────────────────────────────────
// GET /api/v1/iot/mobile-env  (auth: x-api-key)
export function getMobileEnv(req, res, next) {
  try {
    const data = iotService.getMobileEnv(req.device.id);
    res.json({ success: true, data });
  } catch (err) { next(err); }
}

// ── Pi: push PM sensor data → server stores for HP ───────────────────────
// POST /api/v1/iot/sensor  (auth: x-api-key)
export function pushSensor(req, res, next) {
  try {
    const allowed = [
      'pm1_0', 'pm2_5', 'pm10', 'pm1_0_cf1', 'pm2_5_cf1', 'status',
      'sensor_source', 'backend_pm_enabled',
      'soil_raw', 'soil_moisture_percent', 'soil_status',
      'light_lux', 'light_status',
      'temperature_c', 'humidity_percent', 'pressure_hpa',
    ];
    const numericFields = new Set([
      'pm1_0', 'pm2_5', 'pm10', 'pm1_0_cf1', 'pm2_5_cf1',
      'soil_raw', 'soil_moisture_percent', 'light_lux',
      'temperature_c', 'humidity_percent', 'pressure_hpa',
    ]);
    const payload = {};
    for (const key of allowed) {
      if (req.body[key] == null) continue;
      if (numericFields.has(key)) {
        const value = Number(req.body[key]);
        if (!Number.isFinite(value)) continue;
        payload[key] = value;
      } else {
        payload[key] = req.body[key];
      }
    }
    if (Object.keys(payload).length === 0) return next(new AppError('sensor payload required', 400));
    iotService.setSensorData(req.device.id, payload);
    emitIotToDevice(req.device.id, 'iot:sensor', {
      ...payload,
      recorded_at: new Date().toISOString(),
    });
    res.json({ success: true, data: { stored: true } });
  } catch (err) { next(err); }
}

// ── HP: poll PM sensor data from Pi ──────────────────────────────────────
// GET /api/v1/iot/sensor  (auth: X-Session-Token header)
export function getSensor(req, res, next) {
  try {
    const token = req.headers['x-session-token'];
    const deviceId = iotService.validateSession(token);
    if (!deviceId) return next(new AppError('Invalid or expired session token', 401));
    const data = iotService.getSensorData(deviceId);
    res.json({ success: true, data });
  } catch (err) { next(err); }
}

// ── HP: request disconnect + safe shutdown ──────────────────────────────
// POST /api/v1/iot/shutdown  (auth: X-Session-Token header)
export async function shutdown(req, res, next) {
  try {
    const token = req.headers['x-session-token'];
    const deviceId = iotService.validateSession(token);
    if (!deviceId) return next(new AppError('Invalid or expired session token', 401));

    const command = iotService.createShutdownCommand(deviceId);
    const payload = {
      device_id: deviceId,
      command_id: command.id,
      action: 'shutdown',
      requested_at: new Date(command.requestedAt).toISOString(),
      expires_at: new Date(command.expiresAt).toISOString(),
    };
    emitIotToDevice(deviceId, 'iot:shutdown-request', payload);

    const accepted = await iotService.waitForShutdownAck(command.id, 10_000);
    if (!accepted) {
      iotService.cancelShutdownCommand(deviceId, command.id);
      return next(new AppError('Raspberry Pi tidak merespons. Pairing tetap aktif.', 503));
    }

    iotService.unpair(deviceId);
    emitIotToDevice(deviceId, 'iot:unpaired', {
      device_id: deviceId,
      reason: 'shutdown',
    });
    res.json({
      success: true,
      data: {
        command_id: command.id,
        status: 'accepted',
        message: 'Shutdown diterima Raspberry Pi',
      },
    });
  } catch (err) { next(err); }
}

// ── Pi: poll and acknowledge pending shutdown ───────────────────────────
export function getShutdownCommand(req, res, next) {
  try {
    const command = iotService.getPendingShutdownCommand(req.device.id);
    res.json({ success: true, data: command });
  } catch (err) { next(err); }
}

export function acknowledgeShutdown(req, res, next) {
  try {
    const command = iotService.acknowledgeShutdownCommand(req.device.id, req.params.commandId);
    if (!command) return next(new AppError('Shutdown command tidak ditemukan atau sudah expired', 404));
    res.json({
      success: true,
      data: {
        command_id: command.id,
        status: command.status,
      },
    });
  } catch (err) { next(err); }
}

// ── HP: unpair ────────────────────────────────────────────────────────────
// DELETE /api/v1/iot/pair  (auth: X-Session-Token header)
export function unpair(req, res, next) {
  try {
    const token = req.headers['x-session-token'];
    const deviceId = iotService.validateSession(token);
    if (!deviceId) return next(new AppError('Invalid or expired session token', 401));
    iotService.unpair(deviceId);
    emitIotToDevice(deviceId, 'iot:unpaired', { device_id: deviceId });
    res.json({ success: true, data: { message: 'Unpaired' } });
  } catch (err) { next(err); }
}
