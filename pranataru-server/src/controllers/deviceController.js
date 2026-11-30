import * as deviceService from '../services/deviceService.js';

export function list(_req, res, next) {
  try {
    res.json({ success: true, data: deviceService.listWithStatus() });
  } catch (err) {
    next(err);
  }
}

export function heartbeat(req, res, next) {
  try {
    const data = deviceService.recordHeartbeat(req.device.id, req.body);
    res.status(201).json({ success: true, data });
  } catch (err) {
    next(err);
  }
}
