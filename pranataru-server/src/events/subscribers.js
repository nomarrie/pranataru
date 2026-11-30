import eventBus from './index.js';
import { computeAndSave } from '../services/scoringService.js';
import { broadcastToClients } from '../websocket/wsService.js';

export function registerSubscribers() {
  // After reading saved → broadcast + compute score
  eventBus.on('reading:processed', async ({ reading, location }) => {
    try {
      broadcastToClients('new_reading', {
        location_id: location.id,
        pm25: reading.pm25,
        timestamp: reading.recorded_at,
      });
      await computeAndSave(location.id);
    } catch (err) {
      console.error('[subscriber] reading broadcast/scoring error:', err.message);
    }
  });

  // After score computed → broadcast latest score
  eventBus.on('score:updated', ({ locationId, score, status }) => {
    try {
      broadcastToClients('score_updated', { location_id: locationId, score, status });
    } catch (err) {
      console.error('[subscriber] score broadcast error:', err.message);
    }
  });

  // After NDVI fetched → recompute score
  eventBus.on('ndvi:fetched', async ({ locationId }) => {
    try {
      await computeAndSave(locationId);
    } catch (err) {
      console.error('[subscriber] ndvi score recompute error:', err.message);
    }
  });

  console.log('Event subscribers registered.');
}
