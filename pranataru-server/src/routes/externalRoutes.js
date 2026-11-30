import { Router } from 'express';
import { validate } from '../middleware/validate.js';
import { locationContextQuerySchema, pointQuerySchema, speciesQuerySchema } from '../schemas/externalSchema.js';
import * as ctrl from '../controllers/externalController.js';

const router = Router();

router.get('/status', ctrl.status);
router.get('/weather', validate(pointQuerySchema, 'query'), ctrl.weather);
router.get('/air-quality', validate(pointQuerySchema, 'query'), ctrl.airQuality);
router.get('/species/match', validate(speciesQuerySchema, 'query'), ctrl.speciesMatch);
router.get('/context', validate(locationContextQuerySchema, 'query'), ctrl.context);

export default router;
