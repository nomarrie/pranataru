import { z } from 'zod';

export const exportQuerySchema = z.object({
  from: z.string().datetime().optional(),
  to: z.string().datetime().optional(),
  format: z.enum(['csv', 'json']).default('csv'),
  location_id: z.string().optional(),
});
