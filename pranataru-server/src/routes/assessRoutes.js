import { Router } from 'express';
import { z } from 'zod';
import { validate } from '../middleware/validate.js';
import { assess } from '../controllers/assessController.js';

const router = Router();

const assessQuerySchema = z.object({
  lat: z.coerce.number().min(-90).max(90),
  lon: z.coerce.number().min(-180).max(180),
  n_neighbors: z.coerce.number().int().min(2).max(10).default(4).optional(),
});

router.get('/', validate(assessQuerySchema, 'query'), assess);

export default router;
