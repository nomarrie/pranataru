/**
 * AI Server HTTP Client
 *
 * Proxies scoring requests to the Python AI server.
 * Uses AbortController for timeout.
 * Falls back to null on failure (caller handles fallback).
 */

import config from '../config/index.js';

const HEADERS = { 'Content-Type': 'application/json', 'Accept': 'application/json' };

/**
 * Call AI server /predict with features + optional image.
 * Returns structured result or null on any failure.
 */
export async function callAiPredict(features, locationId, imageBase64 = null, plantCandidates = [], externalContext = {}) {
  if (!config.aiServerUrl) return null;

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), config.aiTimeoutMs);

  try {
    // Routine background sensor scoring uses the fast ML scorer without hogging the local LLM queue
    const body = { location_id: locationId, features, skip_llm: true };
    if (imageBase64) body.image_base64 = imageBase64;
    if (plantCandidates.length > 0) body.plant_candidates = plantCandidates;
    if (externalContext && Object.keys(externalContext).length > 0) body.external_context = externalContext;

    const res = await fetch(`${config.aiServerUrl}/api/v1/predict`, {
      method: 'POST',
      headers: HEADERS,
      body: JSON.stringify(body),
      signal: controller.signal,
    });

    if (!res.ok) return null;

    const json = await res.json();
    if (!json.success || !json.data) return null;

    const d = json.data;
    return {
      score: d.score,
      status: d.status,
      reasoning: d.reasoning,
      recommendations: d.recommendations || [],
      co2Estimation: d.co2_estimation || null,
      saranAksi: d.saran_aksi || '',
      featureImportance: d.feature_importance || {},
      areaType: d.area_type || null,
      areaConfidence: d.area_confidence || null,
      llmUsed: d.llm_used || false,
      scoreSource: d.score_source || null,
      visionSource: d.vision_source || null,
      visionReasoning: d.vision_reasoning || null,
      modelVersion: d.model_version || 'ai',
    };
  } catch (err) {
    if (err.name === 'AbortError') {
      console.warn(`[AI] Timeout after ${config.aiTimeoutMs}ms`);
    } else {
      console.warn(`[AI] Error: ${err.message}`);
    }
    return null;
  } finally {
    clearTimeout(timeoutId);
  }
}

/**
 * Check if AI server is healthy.
 */
export async function checkAiHealth() {
  if (!config.aiServerUrl) return false;
  try {
    const res = await fetch(`${config.aiServerUrl}/api/v1/health`, {
      signal: AbortSignal.timeout(2000),
    });
    return res.ok;
  } catch {
    return false;
  }
}
