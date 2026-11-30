import { Router } from 'express';
import { validate } from '../middleware/validate.js';
import { exportQuerySchema } from '../schemas/exportSchema.js';
import { exportData } from '../controllers/exportController.js';

const router = Router();

router.get('/', validate(exportQuerySchema, 'query'), exportData);

export default router;
