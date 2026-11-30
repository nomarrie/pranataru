import { v4 as uuid } from 'uuid';
import db from '../database/connection.js';
import eventBus from '../events/index.js';
import config from '../config/index.js';

const insertNdvi = db.prepare(`
  INSERT INTO ndvi_logs (id, location_id, ndvi_value, fetched_at, source)
  VALUES (?, ?, ?, ?, ?)
`);

const getLocations = db.prepare('SELECT * FROM locations');

export async function fetchNdviForLocation(lat, lon) {
  try {
    const response = await fetch(`${config.aiServerUrl}/api/v1/gee/ndvi?lat=${lat}&lon=${lon}`, {
      signal: AbortSignal.timeout(config.aiTimeoutMs),
    });
    
    if (!response.ok) {
      throw new Error(`AI Server responded with status: ${response.status}`);
    }
    
    const data = await response.json();
    return {
      ndvi_value: data.ndvi_value, // can be null if unavailable
      source: data.source, // 'gee_sentinel2' or 'unavailable'
    };
  } catch (error) {
    console.error(`[GEE] Error fetching real-time NDVI for ${lat}, ${lon}:`, error.message);
    return {
      ndvi_value: null,
      source: 'error',
    };
  }
}

export async function fetchAndSaveForAllLocations() {
  const locations = getLocations.all();
  const now = new Date().toISOString();
  let successCount = 0;

  for (const location of locations) {
    console.log(`[GEE] Fetching real-time NDVI from satellite for ${location.kota || location.id}...`);
    const ndviResult = await fetchNdviForLocation(location.lat, location.lon);
    
    if (ndviResult.ndvi_value !== null) {
      insertNdvi.run(uuid(), location.id, ndviResult.ndvi_value, now, ndviResult.source);
      
      process.nextTick(() => {
        eventBus.emit('ndvi:fetched', { locationId: location.id, ndvi: ndviResult.ndvi_value });
      });
      successCount++;
    }

    // Respect rate limits — small delay between requests
    await new Promise(resolve => setTimeout(resolve, 1000));
  }

  return { count: successCount, total: locations.length, fetched_at: now };
}
