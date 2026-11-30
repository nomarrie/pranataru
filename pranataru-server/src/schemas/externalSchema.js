import { z } from 'zod';

export const pointQuerySchema = z.object({
  lat: z.coerce.number().min(-90).max(90),
  lon: z.coerce.number().min(-180).max(180),
  location_id: z.string().min(1).optional(),
  start: z.string().regex(/^\d{8}$/, 'start must be YYYYMMDD').optional(),
  end: z.string().regex(/^\d{8}$/, 'end must be YYYYMMDD').optional(),
});

export const speciesQuerySchema = z.object({
  name: z.string().min(2),
});

export const locationContextQuerySchema = z.object({
  location_id: z.string().min(1),
});
