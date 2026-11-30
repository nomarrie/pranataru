import * as locationService from '../services/locationService.js';
import * as recommendationService from '../services/recommendationService.js';
import * as co2EstimationService from '../services/co2EstimationService.js';
import { classifyLocation } from '../services/areaClassificationService.js';
import { computeAndSave } from '../services/scoringService.js';

export function list(req, res, next) {
  try {
    const locations = locationService.findAllWithLatestScore();
    res.json({ success: true, data: locations });
  } catch (err) {
    next(err);
  }
}

export function getDetail(req, res, next) {
  try {
    const location = locationService.findById(req.params.id);
    if (!location) {
      return res.status(404).json({ success: false, error: { message: 'Location not found' } });
    }

    const latestScore = locationService.getLatestScore(req.params.id);
    const latestReading = locationService.getLatestReading(req.params.id);
    const latestRec = locationService.getLatestRecommendation(req.params.id);

    res.json({
      success: true,
      data: {
        ...location,
        latest_score: latestScore,
        latest_reading: latestReading,
        latest_recommendation: latestRec ? JSON.parse(latestRec.plant_list) : null,
      },
    });
  } catch (err) {
    next(err);
  }
}

export function getNdviHistory(req, res, next) {
  try {
    const location = locationService.findById(req.params.id);
    if (!location) {
      return res.status(404).json({ success: false, error: { message: 'Location not found' } });
    }
    const history = locationService.getNdviHistory(req.params.id);
    res.json({ success: true, data: history });
  } catch (err) {
    next(err);
  }
}

export function getRecommendation(req, res, next) {
  try {
    const result = recommendationService.generate(req.params.id);
    res.json({ success: true, data: result });
  } catch (err) {
    if (err.message === 'Location not found') {
      return res.status(404).json({ success: false, error: { message: err.message } });
    }
    next(err);
  }
}

export function co2Estimation(req, res, next) {
  try {
    const location = locationService.findById(req.params.id);
    if (!location) {
      return res.status(404).json({ success: false, error: { message: 'Location not found' } });
    }
    const estimate = co2EstimationService.estimateForLocation(req.params.id);
    res.json({ success: true, data: estimate });
  } catch (err) {
    next(err);
  }
}

export async function classify(req, res, next) {
  try {
    const areaType = await classifyLocation(req.params.id);
    const score = await computeAndSave(req.params.id);
    res.json({ success: true, data: { area_type: areaType, score } });
  } catch (err) {
    if (err.message === 'Location not found') {
      return res.status(404).json({ success: false, error: { message: err.message } });
    }
    next(err);
  }
}

export async function overrideAreaType(req, res, next) {
  try {
    const location = locationService.findById(req.params.id);
    if (!location) {
      return res.status(404).json({ success: false, error: { message: 'Location not found' } });
    }

    const updated = locationService.updateAreaType(req.params.id, req.body.area_type);
    const score = await computeAndSave(req.params.id);
    res.json({ success: true, data: { location: updated, score } });
  } catch (err) {
    next(err);
  }
}
