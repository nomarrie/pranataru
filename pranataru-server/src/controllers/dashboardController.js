import * as exportService from '../services/exportService.js';

export function summary(req, res, next) {
  try {
    const data = exportService.generateSummary();
    res.json({ success: true, data });
  } catch (err) {
    next(err);
  }
}
