import { assessLocation } from '../services/assessService.js';

export async function assess(req, res, next) {
  try {
    const { lat, lon, n_neighbors } = req.query;
    const result = await assessLocation(lat, lon, n_neighbors || 4);
    res.json({ success: true, data: result });
  } catch (err) {
    next(err);
  }
}
