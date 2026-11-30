import cron from 'node-cron';
import config from '../config/index.js';
import { fetchAndSaveForAllLocations } from '../services/ndviFetchService.js';

let job;

export function startNdviJob() {
  if (job) return;

  const isValid = cron.validate(config.ndviCronSchedule);
  if (!isValid) {
    console.warn(`[Cron] Invalid schedule: "${config.ndviCronSchedule}" — NDVI job not started.`);
    return;
  }

  job = cron.schedule(config.ndviCronSchedule, async () => {
    console.log('[Cron] Starting NDVI batch fetch...');
    try {
      const result = await fetchAndSaveForAllLocations();
      console.log(`[Cron] NDVI fetch complete: ${result.count} locations, ${result.fetched_at}`);
    } catch (err) {
      console.error('[Cron] NDVI fetch error:', err.message);
    }
  });

  console.log(`[Cron] NDVI job scheduled: "${config.ndviCronSchedule}"`);
}

export function stopNdviJob() {
  if (job) {
    job.stop();
    job = null;
    console.log('[Cron] NDVI job stopped.');
  }
}
