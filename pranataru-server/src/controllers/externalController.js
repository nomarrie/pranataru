import * as externalDataService from '../services/externalDataService.js';

function notFound(err, res) {
  if (err.message === 'Location not found') {
    res.status(404).json({ success: false, error: { message: err.message } });
    return true;
  }
  return false;
}

export async function status(_req, res, next) {
  try {
    const data = await externalDataService.getStatus();
    res.json({ success: true, data });
  } catch (err) {
    next(err);
  }
}

export async function weather(req, res, next) {
  try {
    const data = await externalDataService.getWeather({
      lat: req.query.lat,
      lon: req.query.lon,
      locationId: req.query.location_id || null,
      start: req.query.start,
      end: req.query.end,
    });
    res.json({ success: true, data });
  } catch (err) {
    next(err);
  }
}

export async function airQuality(req, res, next) {
  try {
    const data = await externalDataService.getAirQuality({
      lat: req.query.lat,
      lon: req.query.lon,
      locationId: req.query.location_id || null,
    });
    res.json({ success: true, data });
  } catch (err) {
    next(err);
  }
}

export async function speciesMatch(req, res, next) {
  try {
    const data = await externalDataService.matchSpecies(req.query.name);
    res.json({ success: true, data });
  } catch (err) {
    next(err);
  }
}

export async function context(req, res, next) {
  try {
    const data = await externalDataService.getLocationContext(req.query.location_id);
    res.json({ success: true, data });
  } catch (err) {
    if (notFound(err, res)) return;
    next(err);
  }
}
