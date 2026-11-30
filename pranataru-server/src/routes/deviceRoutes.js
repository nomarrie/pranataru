import { Router } from 'express';
import { heartbeat, list } from '../controllers/deviceController.js';
import { deviceAuth } from '../middleware/deviceAuth.js';
import { validate } from '../middleware/validate.js';
import { heartbeatBodySchema } from '../schemas/deviceSchema.js';

const router = Router();

router.get('/', list);
router.post('/heartbeat', deviceAuth, validate(heartbeatBodySchema), heartbeat);

export default router;
