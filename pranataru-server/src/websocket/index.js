import * as deviceService from '../services/deviceService.js';
import * as iotService from '../services/iotService.js';

let io;

function iotRoom(deviceId) {
  return `iot:device:${deviceId}`;
}

export function setupSocket(socketIo) {
  io = socketIo;

  io.on('connection', (socket) => {
    console.log(`[WS] Client connected: ${socket.id}`);

    // Allow client to subscribe to specific location updates
    socket.on('subscribe:location', (locationId) => {
      socket.join(`location:${locationId}`);
    });

    socket.on('unsubscribe:location', (locationId) => {
      socket.leave(`location:${locationId}`);
    });

    socket.on('iot:pi:join', (payload = {}, ack) => {
      const apiKey = payload.api_key || payload.apiKey || socket.handshake.auth?.apiKey;
      const device = apiKey ? deviceService.findByApiKey(apiKey) : null;
      if (!device) {
        ack?.({ success: false, error: 'Invalid API key' });
        socket.emit('iot:error', { message: 'Invalid API key' });
        return;
      }

      socket.data.iotRole = 'pi';
      socket.data.deviceId = device.id;
      socket.join(iotRoom(device.id));

      const pairing = iotService.getDevicePairingState(device.id);
      socket.emit(pairing.paired ? 'iot:paired' : 'iot:pairing', {
        device_id: device.id,
        ...pairing,
      });
      socket.to(iotRoom(device.id)).emit('iot:presence', {
        device_id: device.id,
        pi_online: true,
      });
      ack?.({ success: true, data: { device_id: device.id, ...pairing } });
    });

    socket.on('iot:phone:join', (payload = {}, ack) => {
      const sessionToken = payload.session_token || payload.sessionToken || socket.handshake.auth?.sessionToken;
      const session = sessionToken ? iotService.validateSessionDetail(sessionToken) : null;
      if (!session) {
        ack?.({ success: false, error: 'Invalid or expired session token' });
        socket.emit('iot:error', { message: 'Invalid or expired session token' });
        return;
      }

      socket.data.iotRole = 'phone';
      socket.data.sessionToken = sessionToken;
      socket.data.deviceId = session.deviceId;
      socket.join(iotRoom(session.deviceId));

      socket.emit('iot:paired', {
        device_id: session.deviceId,
        peer_label: session.peerLabel,
      });
      socket.to(iotRoom(session.deviceId)).emit('iot:presence', {
        device_id: session.deviceId,
        phone_online: true,
        peer_label: session.peerLabel,
      });
      const sensor = iotService.getSensorData(session.deviceId);
      if (sensor) socket.emit('iot:sensor', sensor);
      ack?.({ success: true, data: { device_id: session.deviceId, peer_label: session.peerLabel } });
    });

    socket.on('iot:env', (payload = {}, ack) => {
      if (socket.data.iotRole !== 'phone' || !socket.data.sessionToken) {
        ack?.({ success: false, error: 'Phone session required' });
        return;
      }
      const session = iotService.validateSessionDetail(socket.data.sessionToken);
      if (!session || session.deviceId !== socket.data.deviceId) {
        ack?.({ success: false, error: 'Invalid or expired session token' });
        socket.emit('iot:error', { message: 'Invalid or expired session token' });
        return;
      }

      const allowed = ['lat','lon','accuracy','heading','ndvi','lst','no2','pm25_gee','score','status','area_type'];
      const data = {};
      for (const key of allowed) {
        if (payload[key] != null) data[key] = payload[key];
      }
      iotService.setMobileEnv(session.deviceId, data);
      const message = { ...data, updated_at: new Date().toISOString() };
      socket.to(iotRoom(session.deviceId)).emit('iot:env', message);
      ack?.({ success: true, data: { received: true } });
    });

    socket.on('iot:sensor', (payload = {}, ack) => {
      if (socket.data.iotRole !== 'pi' || !socket.data.deviceId) {
        ack?.({ success: false, error: 'Pi session required' });
        return;
      }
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
      const data = {};
      for (const key of allowed) {
        if (payload[key] == null) continue;
        if (numericFields.has(key)) {
          const value = Number(payload[key]);
          if (!Number.isFinite(value)) continue;
          data[key] = value;
        } else {
          data[key] = payload[key];
        }
      }
      if (Object.keys(data).length === 0) {
        ack?.({ success: false, error: 'sensor payload required' });
        return;
      }
      iotService.setSensorData(socket.data.deviceId, data);
      const message = { ...data, recorded_at: new Date().toISOString() };
      socket.to(iotRoom(socket.data.deviceId)).emit('iot:sensor', message);
      ack?.({ success: true, data: { stored: true } });
    });

    socket.on('iot:shutdown:ack', (payload = {}, ack) => {
      if (socket.data.iotRole !== 'pi' || !socket.data.deviceId) {
        ack?.({ success: false, error: 'Pi session required' });
        return;
      }
      const commandId = String(payload.command_id || '').trim();
      const command = commandId
        ? iotService.acknowledgeShutdownCommand(socket.data.deviceId, commandId)
        : null;
      if (!command) {
        ack?.({ success: false, error: 'Shutdown command not found or expired' });
        return;
      }
      ack?.({ success: true, data: { command_id: command.id, status: command.status } });
    });

    socket.on('disconnect', () => {
      if (socket.data.deviceId) {
        socket.to(iotRoom(socket.data.deviceId)).emit('iot:presence', {
          device_id: socket.data.deviceId,
          pi_online: socket.data.iotRole === 'pi' ? false : undefined,
          phone_online: socket.data.iotRole === 'phone' ? false : undefined,
        });
      }
      console.log(`[WS] Client disconnected: ${socket.id}`);
    });
  });

  console.log('[WS] Socket.IO initialized');
}

export function getIO() {
  return io;
}
