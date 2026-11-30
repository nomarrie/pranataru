import { Router } from 'express';
import { deviceAuth } from '../middleware/deviceAuth.js';
import * as iot from '../controllers/iotController.js';

const router = Router();

// ── Pi endpoints (authenticated with x-api-key) ──────────────────────────
router.post('/register',    deviceAuth, iot.register);      // Pi registers & gets pairing code
router.get('/mobile-env',   deviceAuth, iot.getMobileEnv);  // Pi polls GPS/env from HP
router.post('/sensor',      deviceAuth, iot.pushSensor);    // Pi pushes PM data to server
router.get('/commands/shutdown', deviceAuth, iot.getShutdownCommand);
router.post('/commands/shutdown/:commandId/ack', deviceAuth, iot.acknowledgeShutdown);

// ── HP endpoints (no auth needed — session_token in header) ──────────────
router.get('/pair/status',  iot.pairingStatus);   // HP checks if code is valid
router.post('/pair',        iot.pair);             // HP submits code → gets session_token
router.delete('/pair',      iot.unpair);           // HP unpairs
router.post('/shutdown',     iot.shutdown);         // HP unpairs after Pi ACKs shutdown
router.post('/env',         iot.pushEnv);          // HP pushes GPS + assessData
router.get('/sensor',       iot.getSensor);        // HP polls PM from Pi

export default router;
