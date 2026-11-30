import { AppError } from './errorHandler.js';
import * as deviceService from '../services/deviceService.js';
import config from '../config/index.js';

export function deviceAuth(req, _res, next) {
  // Express lowercases all header names from clients
  const headerName = config.apiKeyHeader.toLowerCase();
  const apiKey = req.headers[headerName];

  if (!apiKey) {
    return next(new AppError('Missing API key', 401));
  }

  const device = deviceService.findByApiKey(apiKey);
  if (!device) {
    return next(new AppError('Invalid API key', 401));
  }

  req.device = device;
  next();
}
