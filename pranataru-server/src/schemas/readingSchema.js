import { z } from 'zod';

const optionalPm = z.number().min(0).max(1000).optional();
const optionalParticleCount = z.number().int().min(0).max(10_000_000).optional();

export const readingBodySchema = z.object({
  pm25: z.number().min(0).max(1000, 'PM2.5 melebihi batas wajar'),
  pm1: optionalPm,
  pm10: optionalPm,
  pm1_cf1: optionalPm,
  pm25_cf1: optionalPm,
  pm10_cf1: optionalPm,
  particles_03um: optionalParticleCount,
  particles_05um: optionalParticleCount,
  particles_10um: optionalParticleCount,
  particles_25um: optionalParticleCount,
  particles_50um: optionalParticleCount,
  particles_100um: optionalParticleCount,
  lat: z.number().min(-90).max(90),
  lon: z.number().min(-180).max(180),
  recorded_at: z.string().datetime().optional(),
  gateway_version: z.string().max(80).optional(),
  sensor_source: z.string().max(80).optional(),
  quality_flag: z.enum(['demo', 'pilot', 'verified']).optional(),
});

export const readingParamsSchema = z.object({
  id: z.string().min(1, 'ID is required'),
});

export const invalidateReadingBodySchema = z.object({
  reason: z.string().max(240).optional(),
});
