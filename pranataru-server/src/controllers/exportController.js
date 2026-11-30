import * as exportService from '../services/exportService.js';

export function exportData(req, res, next) {
  try {
    const result = exportService.generateReport(req.query);
    res.setHeader('Content-Type', result.contentType);
    res.setHeader('Content-Disposition', `attachment; filename="${result.filename}"`);
    res.send(result.data);
  } catch (err) {
    next(err);
  }
}
