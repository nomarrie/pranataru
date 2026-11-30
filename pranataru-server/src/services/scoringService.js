/**
 * Scoring Service — AI First, Formula Fallback
 *
 * 1. Build feature vector from DB
 * 2. Try calling AI server /predict
 * 3. If AI fails/timeout, use formula
 * 4. Save to scores table
 * 5. Emit score:updated event
 */

import db from '../database/connection.js';
import { v4 as uuid } from 'uuid';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import * as locationService from './locationService.js';
import eventBus from '../events/index.js';
import config from '../config/index.js';
import { callAiPredict } from './aiClient.js';
import { buildAiFeatures } from './aiFeatureBuilder.js';
import { latestContextSummary } from './externalDataService.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const uploadsDir = path.join(__dirname, '../../uploads');

// ── Prepared statements ──

const getRecentReadings = db.prepare(`
  SELECT pm25 FROM readings
  WHERE location_id = ?
    AND COALESCE(is_valid, 1) = 1
  ORDER BY recorded_at DESC LIMIT 10
`);

const getLatestNdvi = db.prepare(`
  SELECT ndvi_value FROM ndvi_logs
  WHERE location_id = ?
  ORDER BY fetched_at DESC LIMIT 1
`);

const insertScore = db.prepare(`
  INSERT INTO scores (id, location_id, pm25_avg, ndvi_value,
    green_priority_score, status, reasoning, computed_at,
    ai_model_version, ai_used, score_source, vision_source, external_context_json)
  VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
`);

const getPlantCandidates = db.prepare(`
  SELECT plant_list FROM recommendations
  WHERE location_id = ?
  ORDER BY created_at DESC LIMIT 1
`);

const getLatestPhoto = db.prepare(`
  SELECT * FROM photos
  WHERE location_id = ?
  ORDER BY uploaded_at DESC LIMIT 1
`);

// ── Formula fallback engine ──

function clamp(v, min, max) { return Math.min(Math.max(v, min), max); }
function normalize(v, min, max) { return clamp((v - min) / (max - min), 0, 1); }

function determineStatus(score) {
  if (score <= 40) return 'Rendah';
  if (score <= 70) return 'Sedang';
  return 'Tinggi';
}

function generateReasoning(pm25Avg, ndvi, score, status) {
  const pDesc = pm25Avg <= 50 ? 'baik' : pm25Avg <= 100 ? 'sedang' : 'tinggi';
  const nDesc = ndvi >= 0.5 ? 'baik' : ndvi >= 0.2 ? 'cukup' : 'rendah';
  const parts = [
    `PM2.5 rata-rata ${pm25Avg.toFixed(1)} µg/m³ (${pDesc}).`,
    `NDVI ${ndvi.toFixed(2)} (vegetasi ${nDesc}).`,
  ];
  if (status === 'Tinggi') parts.push('Prioritas penghijauan tinggi — butuh intervensi segera.');
  else if (status === 'Sedang') parts.push('Kondisi cukup, penghijauan tambahan akan membantu.');
  else parts.push('Kondisi lingkungan terjaga.');
  return parts.join(' ');
}

function computeFormula(readings, ndvi) {
  const pm25Avg = readings.reduce((s, r) => s + r.pm25, 0) / readings.length;
  const pm25Norm = normalize(pm25Avg, 0, 150);
  const ndviNorm = normalize(ndvi, -1, 1);
  const score = Math.round(((0.6 * pm25Norm + 0.4 * (1 - ndviNorm)) * 100) * 10) / 10;
  const status = determineStatus(score);
  return { pm25Avg, ndvi, score, status, reasoning: generateReasoning(pm25Avg, ndvi, score, status) };
}

// ── Main ──

export async function computeAndSave(locationId) {
  const readings = getRecentReadings.all(locationId);
  if (readings.length === 0) return null;

  const ndviRow = getLatestNdvi.get(locationId);
  const ndvi = ndviRow ? ndviRow.ndvi_value : 0.3;

  let result = null;
  let aiUsed = 0;
  let aiModelVersion = null;
  let scoreSource = 'formula-fallback';
  let visionSource = null;
  const externalContext = latestContextSummary(locationId);

  // ── TRY AI ──
  if (config.aiServerUrl) {
    const features = buildAiFeatures(locationId);
    if (features) {
      // Get plant candidates for AI context
      const recRow = getPlantCandidates.get(locationId);
      const plantCandidates = recRow ? JSON.parse(recRow.plant_list) : [];
      const photoRow = getLatestPhoto.get(locationId);
      let imageBase64 = null;
      if (photoRow?.filename) {
        const photoPath = path.join(uploadsDir, photoRow.filename);
        if (fs.existsSync(photoPath)) {
          imageBase64 = fs.readFileSync(photoPath).toString('base64');
        }
      }

      const aiResult = await callAiPredict(features, locationId, imageBase64, plantCandidates, externalContext);
      if (aiResult) {
        result = {
          pm25Avg: features.pm25_avg,
          ndvi: features.ndvi_value,
          score: aiResult.score,
          status: aiResult.status,
          reasoning: aiResult.reasoning,
        };
        aiUsed = 1;
        aiModelVersion = aiResult.modelVersion || 'ai';
        scoreSource = aiResult.scoreSource || (aiResult.llmUsed ? 'scorer+llm' : 'scorer+template');
        visionSource = aiResult.visionSource || null;
        console.log(`[Scoring] AI result for ${locationId}: ${aiResult.score} (${aiResult.status}) ${aiResult.llmUsed ? '[LLM]' : '[template]'}`);
        
        // Save actual AI recommendations
        if (aiResult.recommendations && aiResult.recommendations.length > 0) {
          const insertRec = db.prepare(`
            INSERT INTO recommendations (id, location_id, plant_list, created_at)
            VALUES (?, ?, ?, ?)
          `);
          insertRec.run(uuid(), locationId, JSON.stringify(aiResult.recommendations), new Date().toISOString());
        }
      }
    }
  }

  // ── FALLBACK ──
  if (!result) {
    result = computeFormula(readings, ndvi);
    console.log(`[Scoring] Formula fallback for ${locationId}: ${result.score} (${result.status})`);
  }

  // ── SAVE ──
  const scoreRecord = {
    id: uuid(),
    location_id: locationId,
    pm25_avg: Math.round(result.pm25Avg * 10) / 10,
    ndvi_value: Math.round(result.ndvi * 100) / 100,
    green_priority_score: result.score,
    status: result.status,
    reasoning: result.reasoning,
    computed_at: new Date().toISOString(),
    ai_model_version: aiModelVersion,
    ai_used: aiUsed,
    score_source: scoreSource,
    vision_source: visionSource,
    external_context_json: JSON.stringify(externalContext),
  };

  insertScore.run(
    scoreRecord.id, scoreRecord.location_id, scoreRecord.pm25_avg,
    scoreRecord.ndvi_value, scoreRecord.green_priority_score,
    scoreRecord.status, scoreRecord.reasoning, scoreRecord.computed_at,
    scoreRecord.ai_model_version, scoreRecord.ai_used,
    scoreRecord.score_source, scoreRecord.vision_source,
    scoreRecord.external_context_json,
  );

  process.nextTick(() => {
    eventBus.emit('score:updated', {
      locationId,
      score: result.score,
      status: result.status,
      pm25Avg: result.pm25Avg,
      aiUsed: !!aiUsed,
      scoreSource,
      visionSource,
    });
  });

  return scoreRecord;
}
