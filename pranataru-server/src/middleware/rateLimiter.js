// In-memory rate limiter per device_id
const buckets = new Map();
const WINDOW_MS = 60_000;  // 1 minute
const MAX_REQUESTS = 30;   // per window

// Cleanup stale entries every 5 minutes. Do not keep tests/import-only smoke checks alive.
const cleanupTimer = setInterval(() => {
  const now = Date.now();
  for (const [key, bucket] of buckets) {
    if (now - bucket.resetAt > WINDOW_MS * 2) {
      buckets.delete(key);
    }
  }
}, 300_000);
cleanupTimer.unref?.();

export function rateLimiter(req, res, next) {
  const deviceId = req.device?.id || req.ip;
  const now = Date.now();

  let bucket = buckets.get(deviceId);
  if (!bucket || now > bucket.resetAt) {
    bucket = { count: 0, resetAt: now + WINDOW_MS };
    buckets.set(deviceId, bucket);
  }

  bucket.count++;
  res.setHeader('X-RateLimit-Limit', MAX_REQUESTS);
  res.setHeader('X-RateLimit-Remaining', Math.max(0, MAX_REQUESTS - bucket.count));
  res.setHeader('X-RateLimit-Reset', bucket.resetAt);

  if (bucket.count > MAX_REQUESTS) {
    return res.status(429).json({
      success: false,
      error: { message: 'Too many requests. Try again later.' },
    });
  }

  next();
}
