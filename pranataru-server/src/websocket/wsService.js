import { getIO } from './index.js';

export function broadcastToClients(event, data) {
  const io = getIO();
  if (!io) return;

  // Broadcast globally once (includes clients in location rooms without duplicate delivery)
  io.emit(event, data);
}

export function emitIotToDevice(deviceId, event, data) {
  const io = getIO();
  if (!io || !deviceId) return;
  io.to(`iot:device:${deviceId}`).emit(event, data);
}
