import { Router } from 'express';
import { validate } from '../middleware/validate.js';
import { compassQuerySchema } from '../schemas/locationSchema.js';
import { findTarget } from '../controllers/compassController.js';

const router = Router();

router.get('/target', validate(compassQuerySchema, 'query'), findTarget);

export default router;
