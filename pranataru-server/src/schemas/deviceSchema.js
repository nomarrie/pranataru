import { z } from 'zod';

export const heartbeatBodySchema = z.object({
  gateway_version: z.string().max(80).optional(),
  sensor_status: z.enum(['ok', 'error', 'unknown']).default('unknown'),
  backend_status: z.enum(['ok', 'offline', 'unknown']).default('unknown'),
  buffer_count: z.number().int().min(0).max(1_000_000).default(0),
  uptime_seconds: z.number().int().min(0).optional(),
  local_ip: z.string().max(80).optional(),
  label: z.string().max(120).optional(),
  metadata: z.record(z.any()).optional(),
  reported_at: z.string().datetime().optional(),
});
