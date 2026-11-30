import { Router } from 'express';
import { validate } from '../middleware/validate.js';
import { areaTypeBodySchema, locationParamsSchema } from '../schemas/locationSchema.js';
import * as ctrl from '../controllers/locationController.js';

const router = Router();

router.get('/', ctrl.list);
router.get('/:id', validate(locationParamsSchema, 'params'), ctrl.getDetail);
router.get('/:id/ndvi-history', validate(locationParamsSchema, 'params'), ctrl.getNdviHistory);
router.get('/:id/recommendation', validate(locationParamsSchema, 'params'), ctrl.getRecommendation);
router.get('/:id/co2-estimation', validate(locationParamsSchema, 'params'), ctrl.co2Estimation);
router.post('/:id/classify', validate(locationParamsSchema, 'params'), ctrl.classify);
router.patch('/:id/area-type', validate(locationParamsSchema, 'params'), validate(areaTypeBodySchema), ctrl.overrideAreaType);

export default router;
