/**
 * iotService.js — In-memory IoT pairing broker.
 *
 * Flow:
 *   1. Pi calls POST /iot/register  → server stores code keyed by device_id
 *   2. HP calls GET  /iot/pair/status?code=XXXXXX → check if code valid
 *   3. HP calls POST /iot/pair {code} → get session_token + device_id
 *   4. HP calls POST /iot/env {session_token, lat, lon, ndvi, ...}
 *   5. Pi polls GET  /iot/mobile-env?device_id=xxx (auth via api_key header)
 *   6. Pi calls POST /iot/sensor {device_id, pm1_0, pm2_5, pm10} (auth via api_key)
 *   7. HP calls GET  /iot/sensor?session_token=yyy → gets latest PM from Pi
 *   8. HP calls POST /iot/shutdown → Pi ACKs before pairing is removed
 */

import crypto from 'crypto';
import { emitIotToDevice } from '../websocket/wsService.js';

// ── In-memory store (survives until server restarts) ──────────────────────
const pairings   = new Map(); // device_id → PairingRecord
const sessions   = new Map(); // session_token → device_id
const mobileEnv  = new Map(); // device_id → MobileEnvData
const sensorData = new Map(); // device_id → SensorData
const shutdownCommands = new Map(); // device_id → ShutdownCommand
const shutdownWaiters = new Map(); // command_id → Set<resolve>

const CODE_TTL_MS   = 5 * 60 * 1000;  // 5 minutes
const SESSION_TTL_MS = 24 * 60 * 60 * 1000; // 24 hours
const INACTIVITY_TIMEOUT_MS = 60 * 1000; // 60 seconds inactivity timeout
const SHUTDOWN_COMMAND_TTL_MS = 12 * 1000;

function genCode() {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'; // no ambiguous chars
  return Array.from({ length: 6 }, () => chars[crypto.randomInt(0, chars.length)]).join('');
}

function genToken() {
  return 'tok_' + crypto.randomBytes(20).toString('hex');
}

function genCommandId() {
  return 'cmd_' + crypto.randomBytes(16).toString('hex');
}

function isSessionActive(sessionToken) {
  if (!sessionToken) return false;
  const sess = sessions.get(sessionToken);
  if (!sess) return false;
  if (Date.now() >= sess.expiresAt) {
    sessions.delete(sessionToken);
    return false;
  }
  return true;
}

// ── Register / get code (called by Pi) ──────────────────────────────────
export function registerDevice(deviceId) {
  // If already registered and code still valid, return existing
  const existing = pairings.get(deviceId);
  if (existing?.paired) {
    if (isSessionActive(existing.sessionToken)) {
      return {
        code: '',
        expires_in: 0,
        paired: true,
        peer_label: existing.peerLabel || 'HP',
      };
    }
    pairings.delete(deviceId);
  }
  if (existing && !existing.paired && Date.now() < existing.expiresAt) {
    return {
      code: existing.code,
      expires_in: Math.floor((existing.expiresAt - Date.now()) / 1000),
      paired: false,
      peer_label: existing.peerLabel || '',
    };
  }

  // Generate new code
  const code = genCode();
  const expiresAt = Date.now() + CODE_TTL_MS;
  pairings.set(deviceId, { code, expiresAt, paired: false, sessionToken: null, peerLabel: '' });
  return {
    code,
    expires_in: Math.floor(CODE_TTL_MS / 1000),
    paired: false,
    peer_label: '',
  };
}

export function getDevicePairingState(deviceId) {
  const rec = pairings.get(deviceId);
  if (!rec) {
    return {
      paired: false,
      code_valid: false,
      expires_in: 0,
      peer_label: '',
    };
  }
  if (rec.paired && !isSessionActive(rec.sessionToken)) {
    pairings.delete(deviceId);
    return {
      paired: false,
      code_valid: false,
      expires_in: 0,
      peer_label: '',
    };
  }
  const expired = Date.now() >= rec.expiresAt;
  return {
    paired: Boolean(rec.paired),
    code_valid: !rec.paired && !expired,
    expires_in: rec.paired || expired ? 0 : Math.floor((rec.expiresAt - Date.now()) / 1000),
    peer_label: rec.peerLabel || '',
  };
}

// ── Status for HP before pairing ────────────────────────────────────────
export function getPairingStatus(code) {
  for (const [deviceId, rec] of pairings.entries()) {
    if (rec.code === code.toUpperCase()) {
      const expired = Date.now() >= rec.expiresAt;
      return {
        found: true,
        device_id: deviceId,
        paired: rec.paired,
        code_valid: !rec.paired && !expired,
        expires_in: expired ? 0 : Math.floor((rec.expiresAt - Date.now()) / 1000),
      };
    }
  }
  return { found: false, code_valid: false, paired: false, expires_in: 0 };
}

// ── HP submits code → gets session token ────────────────────────────────
export function pairWithCode(code, label) {
  const upperCode = code.toUpperCase().trim();
  for (const [deviceId, rec] of pairings.entries()) {
    if (rec.code !== upperCode) continue;
    if (rec.paired)           return { ok: false, error: 'Perangkat sudah terhubung ke HP lain.' };
    if (Date.now() >= rec.expiresAt) return { ok: false, error: 'Kode sudah expired. Lihat kode baru di LCD.' };

    const sessionToken = genToken();
    const sessionExpiresAt = Date.now() + SESSION_TTL_MS;
    rec.paired = true;
    rec.sessionToken = sessionToken;
    rec.peerLabel = (label || 'HP').slice(0, 64);
    sessions.set(sessionToken, { deviceId, expiresAt: sessionExpiresAt, lastActiveAt: Date.now() });
    return {
      ok: true,
      session_token: sessionToken,
      device_id: deviceId,
      peer_label: rec.peerLabel,
      expires_in: Math.floor(SESSION_TTL_MS / 1000),
    };
  }
  return { ok: false, error: 'Kode tidak ditemukan atau sudah expired.' };
}

// ── Validate HP session ──────────────────────────────────────────────────
export function validateSession(sessionToken) {
  const sess = sessions.get(sessionToken);
  if (!sess) return null;
  if (Date.now() >= sess.expiresAt) {
    sessions.delete(sessionToken);
    for (const [deviceId, rec] of pairings.entries()) {
      if (rec.sessionToken === sessionToken) pairings.delete(deviceId);
    }
    return null;
  }
  sess.lastActiveAt = Date.now();
  return sess.deviceId;
}

export function validateSessionDetail(sessionToken) {
  const deviceId = validateSession(sessionToken);
  if (!deviceId) return null;
  const rec = pairings.get(deviceId);
  return {
    deviceId,
    peerLabel: rec?.peerLabel || 'HP',
    paired: Boolean(rec?.paired),
  };
}

// ── HP pushes GPS + env data → stored for Pi to poll ────────────────────
export function setMobileEnv(deviceId, data) {
  mobileEnv.set(deviceId, { ...data, updated_at: new Date().toISOString() });
}

// ── Pi polls GPS + env data from HP ─────────────────────────────────────
export function getMobileEnv(deviceId) {
  return mobileEnv.get(deviceId) || null;
}

// ── Pi pushes PM sensor data → stored for HP to poll ────────────────────
export function setSensorData(deviceId, data) {
  sensorData.set(deviceId, { ...data, recorded_at: new Date().toISOString() });
}

// ── HP polls PM sensor data from Pi ─────────────────────────────────────
export function getSensorData(deviceId) {
  return sensorData.get(deviceId) || null;
}

// ── Remote shutdown command ─────────────────────────────────────────────
export function createShutdownCommand(deviceId) {
  const now = Date.now();
  const existing = shutdownCommands.get(deviceId);
  if (existing && ['pending', 'accepted'].includes(existing.status) && now < existing.expiresAt) {
    return existing;
  }

  if (existing) cancelShutdownCommand(deviceId, existing.id);
  const command = {
    id: genCommandId(),
    deviceId,
    status: 'pending',
    requestedAt: now,
    expiresAt: now + SHUTDOWN_COMMAND_TTL_MS,
    acceptedAt: null,
  };
  shutdownCommands.set(deviceId, command);
  return command;
}

export function getPendingShutdownCommand(deviceId) {
  const command = shutdownCommands.get(deviceId);
  if (!command) return null;
  if (Date.now() >= command.expiresAt) {
    cancelShutdownCommand(deviceId, command.id);
    return null;
  }
  if (command.status !== 'pending') return null;
  return {
    command_id: command.id,
    action: 'shutdown',
    requested_at: new Date(command.requestedAt).toISOString(),
    expires_at: new Date(command.expiresAt).toISOString(),
  };
}

export function acknowledgeShutdownCommand(deviceId, commandId) {
  const command = shutdownCommands.get(deviceId);
  if (!command || command.id !== commandId || command.status !== 'pending') return null;
  if (Date.now() >= command.expiresAt) {
    cancelShutdownCommand(deviceId, commandId);
    return null;
  }

  command.status = 'accepted';
  command.acceptedAt = Date.now();
  const waiters = shutdownWaiters.get(commandId);
  if (waiters) {
    for (const resolve of waiters) resolve(command);
    shutdownWaiters.delete(commandId);
  }
  return command;
}

export function waitForShutdownAck(commandId, timeoutMs = 10_000) {
  for (const command of shutdownCommands.values()) {
    if (command.id === commandId && command.status === 'accepted') {
      return Promise.resolve(command);
    }
  }

  return new Promise(resolve => {
    let timer = null;
    const wrappedResolve = (value) => {
      if (timer) clearTimeout(timer);
      const current = shutdownWaiters.get(commandId);
      current?.delete(wrappedResolve);
      if (current?.size === 0) shutdownWaiters.delete(commandId);
      resolve(value);
    };

    const waiters = shutdownWaiters.get(commandId) || new Set();
    waiters.add(wrappedResolve);
    shutdownWaiters.set(commandId, waiters);

    timer = setTimeout(() => {
      wrappedResolve(null);
    }, timeoutMs);
  });
}

export function cancelShutdownCommand(deviceId, commandId) {
  const command = shutdownCommands.get(deviceId);
  if (!command || command.id !== commandId) return false;
  shutdownCommands.delete(deviceId);
  const waiters = shutdownWaiters.get(commandId);
  if (waiters) {
    for (const resolve of waiters) resolve(null);
    shutdownWaiters.delete(commandId);
  }
  return true;
}

// ── Unpair ───────────────────────────────────────────────────────────────
export function unpair(deviceId) {
  const rec = pairings.get(deviceId);
  if (rec?.sessionToken) sessions.delete(rec.sessionToken);
  pairings.delete(deviceId);
  mobileEnv.delete(deviceId);
  sensorData.delete(deviceId);
  const command = shutdownCommands.get(deviceId);
  if (command) cancelShutdownCommand(deviceId, command.id);
}

// ── Cleanup expired entries every 10 seconds ────────────────────────────────
const cleanupTimer = setInterval(() => {
  const now = Date.now();
  for (const [id, rec] of pairings.entries()) {
    if (!rec.paired && now >= rec.expiresAt) pairings.delete(id);
  }
  for (const [tok, sess] of sessions.entries()) {
    const isExpired = now >= sess.expiresAt;
    const isInactive = (now - (sess.lastActiveAt || now)) > INACTIVITY_TIMEOUT_MS;
    
    if (isExpired || isInactive) {
      sessions.delete(tok);
      const deviceId = sess.deviceId;
      if (deviceId) {
        pairings.delete(deviceId);
        mobileEnv.delete(deviceId);
        sensorData.delete(deviceId);
        
        // Notify Raspberry Pi that it has been unpaired due to inactivity/expiration
        emitIotToDevice(deviceId, 'iot:unpaired', { device_id: deviceId, reason: isInactive ? 'inactivity' : 'expired' });
      }
    }
  }
  for (const [deviceId, command] of shutdownCommands.entries()) {
    if (now >= command.expiresAt) cancelShutdownCommand(deviceId, command.id);
  }
}, 10 * 1000); // Check every 10 seconds
cleanupTimer.unref?.();
