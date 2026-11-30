import * as compassService from '../services/compassService.js';

export function findTarget(req, res, next) {
  try {
    const target = compassService.findNearestTarget(req.query.lat, req.query.lon);
    if (!target) {
      return res.json({
        success: true,
        data: { target: null, message: 'Tidak ada zona urgent di sekitar 🎉' },
      });
    }
    res.json({ success: true, data: { target } });
  } catch (err) {
    next(err);
  }
}
