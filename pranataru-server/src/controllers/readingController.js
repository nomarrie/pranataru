import * as ingestionService from '../services/ingestionService.js';
import * as readingService from '../services/readingService.js';

export function create(req, res, next) {
  try {
    const reading = ingestionService.processReading(req.body, req.device.id);
    res.status(201).json({ success: true, data: reading });
  } catch (err) {
    next(err);
  }
}

export async function invalidate(req, res, next) {
  try {
    const reading = await readingService.invalidate(req.params.id, req.body?.reason);
    res.json({ success: true, data: reading });
  } catch (err) {
    if (err.message === 'Reading not found') {
      return res.status(404).json({ success: false, error: { message: err.message } });
    }
    next(err);
  }
}
