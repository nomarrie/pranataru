import { Router } from 'express';
import config from '../config/index.js';

const router = Router();

router.get('/status', async (_req, res, next) => {
  try {
    let online = false;
    let modelVersion = null;
    let aiRuntime = null;
    let models = null;
    let modelInfo = null;

    if (config.aiServerUrl) {
      try {
        const aiRes = await fetch(`${config.aiServerUrl}/api/v1/health`, {
          signal: AbortSignal.timeout(3000),
        });
        if (aiRes.ok) {
          const data = await aiRes.json();
          online = true;
          modelVersion = data.models?.green_scorer?.version || 'unknown';
          models = data.models || null;
          aiRuntime = data.ai_runtime || null;
        }

        if (online) {
          const modelInfoRes = await fetch(`${config.aiServerUrl}/api/v1/model/info`, {
            signal: AbortSignal.timeout(3000),
          });
          if (modelInfoRes.ok) {
            modelInfo = await modelInfoRes.json();
          }
        }
      } catch {
        online = false;
      }
    }

    res.json({
      success: true,
      data: {
        online,
        model_version: modelVersion,
        models,
        model_info: modelInfo,
        ai_runtime: aiRuntime,
        ai_server_url: config.aiServerUrl || null,
        ai_fallback_enabled: config.aiFallbackEnabled,
      },
    });
  } catch (err) {
    next(err);
  }
});

export default router;
