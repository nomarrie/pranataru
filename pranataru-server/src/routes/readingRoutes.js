import { Router } from 'express';
import { create, invalidate } from '../controllers/readingController.js';
import { deviceAuth } from '../middleware/deviceAuth.js';
import { rateLimiter } from '../middleware/rateLimiter.js';
import { validate } from '../middleware/validate.js';
import { invalidateReadingBodySchema, readingBodySchema, readingParamsSchema } from '../schemas/readingSchema.js';

const router = Router();

router.post('/', deviceAuth, rateLimiter, validate(readingBodySchema), create);
router.patch('/:id/invalid', validate(readingParamsSchema, 'params'), validate(invalidateReadingBodySchema), invalidate);

export default router;
