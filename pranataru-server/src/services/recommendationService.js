import { v4 as uuid } from 'uuid';
import db from '../database/connection.js';
import * as locationService from './locationService.js';
import eventBus from '../events/index.js';
import { getPlantCatalogSummary, getPlantRecommendations } from './plantCatalogService.js';

const insertRec = db.prepare(`
  INSERT INTO recommendations (id, location_id, plant_list, created_at)
  VALUES (?, ?, ?, ?)
`);

export function generate(locationId) {
  const location = locationService.findById(locationId);
  if (!location) throw new Error('Location not found');

  const latestScore = locationService.getLatestScore(locationId);
  const status = latestScore?.status || 'Rendah';
  const areaType = location.area_type || 'unknown';
  const catalog = getPlantCatalogSummary();

  // Check if AI just saved actual recommendations in the DB
  const latestRec = locationService.getLatestRecommendation(locationId);
  let plants = [];
  if (latestRec && latestRec.plant_list) {
    plants = JSON.parse(latestRec.plant_list);
    // Return existing actual recommendations instead of regenerating dummy ones
    return { location, plants, status, areaType, catalog };
  }

  // Fallback if AI didn't provide any (dummy bali_plants.json)
  plants = getPlantRecommendations(areaType, status, 4);

  const recommendation = {
    id: uuid(),
    location_id: locationId,
    plant_list: JSON.stringify(plants),
    created_at: new Date().toISOString(),
  };

  insertRec.run(recommendation.id, recommendation.location_id, recommendation.plant_list, recommendation.created_at);

  process.nextTick(() => {
    eventBus.emit('recommendation:generated', { locationId, plants });
  });

  return { location, plants, status, areaType, catalog };
}
