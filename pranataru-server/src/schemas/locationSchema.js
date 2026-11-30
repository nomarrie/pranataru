import { z } from 'zod';

// Accept any string as ID param (UUIDs stored as TEXT in SQLite)
export const locationParamsSchema = z.object({
  id: z.string().min(1, 'ID is required'),
});

export const compassQuerySchema = z.object({
  lat: z.coerce.number().min(-90).max(90),
  lon: z.coerce.number().min(-180).max(180),
});

export const classifyBodySchema = z.object({}).optional();

export const areaTypeBodySchema = z.object({
  area_type: z.enum([
    'kota',
    'urban',
    'industrial',
    'pantai',
    'desa',
    'hotel',
    'hutan',
    'lahan_kosong',
    'tegalan',
    'gurun',
    'unknown',
  ]),
});
