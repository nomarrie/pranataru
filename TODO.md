# PranaTaru - Demo Readiness TODO

Last audited: 2026-06-29 
Target: LKS EKKA 2026 submission, aligned with `prd.md`

## Current Summary

PranaTaru is now past the basic setup phase. The three-tier app runs end-to-end, the scoring pipeline has a champion tabular trainer with RF/ExtraTrees/HistGradientBoosting candidates, Qwen3.5-9B Q4_K_M is loaded locally through llama.cpp, CLIP vision is active, and `pranataru.sh` now performs real readiness checks for LLM, AI, backend, and frontend before printing "ALL RUNNING".

Current estimated code readiness against PRD: 94%.
Current demo confidence is lower until the full browser rehearsal is done.

The biggest remaining gap is not "can the app run?" anymore. It is "does the demo clearly prove multimodal AI + responsible AI + environmental impact?"

Latest smoke test:
- `bash pranataru.sh` reached "ALL RUNNING" on 2026-06-28.
- LLM health: `{"status":"ok"}` from llama.cpp on port 8080.
- AI health: tabular scorer loaded, Qwen/llama.cpp loaded, CLIP loaded, GEE source = `cached_demo_fallback`.
- Backend health and `/api/v1/ai/status` returned success.
- Rehearsal update: sensor simulator, alert trigger, Compass target, map assess, photo upload, Plant Advisor, manual override/classify, alert resolve, invalid reading, export JSON/CSV, and host-network frontend HTML were smoke-tested.
- Runtime tuning update: llama.cpp now starts with `--parallel 1 --batch-size 128 --ubatch-size 64`; local LLM retry was reduced so realtime scoring falls back inside AI as `scorer+template` instead of backend `formula-fallback` when Qwen is slow.
- Accuracy update: `training/train_champion.py` now benchmarks three scikit-learn tabular models and saves the best one as `model.pkl`; real-field calibration data is still the biggest accuracy gap.
- Hardware update: `/api/v1/devices` now exposes device status/last reading, with ESP32 and Raspberry Pi sample senders documented in `docs/HARDWARE_INTEGRATION.md`.

## Code Review Notes - 2026-06-28

Scope reviewed:
- Local LLM starter and dependency setup.
- CLIP image classifier + heuristic fallback.
- Photo upload -> area classification -> score recompute.
- DB wrapper stability fix.
- Upload validation and startup preservation controls.
- Qwen/llama.cpp runtime stability for 6-8GB VRAM demo.
- Map layer source labels and responsible AI UI copy.
- Demo docs and TODO status.

Findings:
- [x] MEDIUM: `pranataru-server/src/database/connection.js` still swallows SQL prepare failures by returning empty results / zero changes. Fixed: SQL prepare failures now log the error and SQL text so future mistakes are visible.
- [x] MEDIUM: `pranataru-server/src/routes/photoRoutes.js` accepts any uploaded file up to 10MB and writes it before image validation. Fixed: upload now filters JPG/PNG/WEBP, checks image magic bytes, sanitizes filenames, and removes failed uploads.
- [x] MEDIUM: `pranataru.sh` always runs seed on startup, so demo-created uploads/scores/alerts are reset every `bash pranataru.sh`. Fixed: `PRANATARU_SKIP_SEED=1 bash pranataru.sh` runs migrations but preserves existing demo data.
- [x] LOW: Satellite labels are honest enough for demo (`GEE/cached`), but they are static. Fixed: AI health now exposes `gee_source`, AI startup initializes/checks GEE, and map controls label satellite layers as `GEE live` or `cached fallback` dynamically.
- [ ] LOW: `pranataru-ai/app/services/classifier.py` reports `qwen_vl` as lazy-loaded if provider is changed later. Current provider is `clip`, so this is not a current runtime issue. Next fix only if returning to Qwen-VL.
- [x] LOW: `pranataru-fe/src/api.js` assumes every failed response is JSON. Fixed: `fetchJson()` and upload parsing now tolerate non-JSON/empty error responses.
- [x] MEDIUM: Realtime sensor scoring could fall through to backend `formula-fallback` when Qwen was slow under multiple reading updates. Fixed: llama.cpp runs single-slot for laptop VRAM and AI server now returns `scorer+template` after one local LLM attempt.
- [x] MEDIUM: Compass ignored active PM2.5 alerts if latest score was still `Sedang`. Fixed: active unresolved alerts are treated as urgent Compass targets.
- [x] LOW: `pranataru.sh` could keep waiting after a child service died. Fixed: starter now exits/cleans up when one managed service exits.

No current blocker found for the main demo path already tested: startup, scorer/Qwen/CLIP health, upload photo, area update, and score recompute.

## Feature Readiness Matrix

Status legend:
- READY: usable for demo with only smoke testing/polish.
- PARTIAL: implemented but not yet strong enough for judging/demo claims.
- MISSING: not implemented or not wired end-to-end.
- DEFER: nice-to-have, not required for submission.

| Feature | Status | Evidence / Current State | Needed Next |
|---|---|---|---|
| Monitoring PM2.5 real-time dari sensor | READY | `POST /api/v1/readings`, API key auth, rate limit, DB insert, score recompute, WebSocket events, `/api/v1/devices` status, sample hardware clients, and demo sensor simulator exist. | Plug real hardware and verify readings appear within 10 minutes as online. |
| Cek NDVI/vegetasi via Google Earth Engine | PARTIAL | AI GEE service and FE GEE layers exist. AI startup/health now checks GEE availability and FE labels satellite layers as `GEE live` or `cached fallback`. NDVI history seeded/fallback works. | Optional: authenticate live GEE before final demo if internet/credentials are reliable. |
| Green Priority Score | READY | Champion tabular trainer exists; runtime model artifact loads through the same scorer wrapper. Qwen local LLM and template fallback exist; score provenance exists. | Run `make train`/champion training with final dataset, then browser-check score cards update visually. |
| Klik titik peta buat asesmen instan | PARTIAL | FE map click calls `/api/v1/assess`; BE proxies to AI with fallback; result card now shows score, PM2.5, NDVI/raw-adjusted NDVI, model/source provenance, modifiers, nearby stations, and Bali-catalog plant recommendations. | Manual browser test multiple points and tune empty/error states. |
| Heatmap peta prioritas hijau | READY | FE map now includes a real `Green Priority Heatmap` canvas overlay generated from `green_priority_score`, plus the original priority markers. | Browser-check visual intensity after final data/scenario tuning. |
| Upload foto -> deteksi tipe area otomatis | READY | Upload route, photo table, AI classify call, area update, score recompute exist. Previous smoke test returned `201`, `vision_source=clip`, `area_type_result=hutan`; new runs should report `score_source=scorer+...`. | Run the same path once from the browser with a real photo before recording. |
| Plant Advisor dari foto + database tanaman Bali | READY | Plant Advisor photo flow uses `pranataru-ai/data/bali_plants.json` with 36 Bali-suitable plants. Location recommendation, map assess fallback, and AI assess now use the Bali catalog with category, CO2, tips, space, and provenance fields. | Browser-check real photo flow and tune top candidates if needed. |
| Estimasi serapan CO2 | READY | `/co2-estimation`, FE card, plant CO2 values, methodology text exist. | Add clearer assumptions: number of trees, survival rate, not official carbon accounting. |
| Kompas ke zona paling urgent | READY | Compass route and FE panel exist. API smoke now points to active PM2.5 alert as urgent target with distance/bearing. | Browser-check geolocation/user coordinate flow and empty-state copy. |
| Layer peta satelit tambahan: suhu, NO2, deforestasi, dll | PARTIAL | FE controls include LST, NO2, forest time-machine, slope, nightlights, water; AI GEE service has endpoints; controls now derive live/cached source labels from AI health. | Optional: authenticate live GEE. Keep fallback label if not. |
| Alert otomatis area kritis + resolve | READY | Alert service, list, resolve route, FE alert panel, WebSocket alert event exist. `urban_spike` trigger and resolve API smoke passed. | Browser-check resolve click. |
| Export data | READY | `/api/v1/export`, CSV link in header, JSON support in service. JSON and CSV smoke tests passed. | Optional: include scores/provenance in export if needed for judging. |
| Real-time update via WebSocket | READY | Socket.IO initialized; FE listens to `score_updated`, `new_reading`, `alert_triggered`; `npm run demo:sensor` can trigger it. | Use simulator during demo. |
| Validasi manual data sensor | READY | `PATCH /api/v1/readings/:id/invalid`, FE button, scoring ignores invalid readings. API smoke invalidated latest reading with reason. | Browser-check invalid button/copy. |
| Responsible AI disclosure | READY | Disclaimer, provenance badges, HITL override, AI evidence panel, score disclaimer, Plant Advisor disclaimer, and CO2 caveat exist. | Optional: polish wording after final rehearsal. |
| Model evidence / model info | READY | AI `/model-info` route exists; health exposes model type; FE evidence panel shows model/runtime/feature evidence. | After champion training, confirm leaderboard and model type are visible in status payload. |
| Demo script and seeded scenarios | PARTIAL | `docs/DEMO_SCENARIOS.md` and `pranataru-server/scripts/demo-sensor.js` exist. Starter port cleanup/readiness is hardened and final start pass reached `ALL RUNNING`. | Add sample photos and optional one-click UI demo controls if time remains. |
| Hardware integration readiness | PARTIAL | HTTP ingest, API keys, device status endpoint, ESP32 sketch, Raspberry Pi sender, and hardware docs exist. | Actual PMS/SDS/Sensirion sensor read function and calibration still need real hardware testing. |

## Validity of Current Feature Recap

Your recap is valid as the product feature set. The important nuance:

- Some features are fully wired but still need smoke tests and demo polish.
- Some features exist but should not be over-claimed yet, especially GEE live layers and AI vision.
- The app now has a real Green Priority Heatmap overlay, while markers remain useful for exact location selection.
- "Database tanaman Bali" exists as plant recommendation tables, but it is not yet a strong Bali-specific catalog with citations/sources.

## Recommended Sprint Plan

### Sprint 1 - Multimodal AI Credibility

Goal: Make the "3 AI models" claim visibly true.

Tasks:
- [x] Add CLIP/SigLIP provider for image classification.
- [x] Keep heuristic fallback, but show `vision_source` clearly in UI.
- [x] Test upload photo -> area type changes -> score recompute -> Qwen reasoning mentions area/photo context.
- [x] Add 5 sample demo photos or documented photo prompts for urban, pantai, desa, hotel, hutan.
- [x] Add `/api/v1/ai/status` display for scorer, vision, LLM, fallback.
- [x] Show upload-photo source feedback in the UI toast, including heuristic fallback.

Acceptance:
- Uploading a photo produces non-heuristic `vision_source` when model dependencies are available.
- If vision model is unavailable, upload still succeeds with heuristic fallback.
- FE shows the source honestly.

### Sprint 2 - Demo Scenario Builder

Goal: Make the app easy to present in 3-5 minutes.

Tasks:
- [x] Add curated demo scenarios:
  - Urban high PM2.5, low NDVI, high priority.
  - Pantai/coastal area with suitable coastal plants.
  - Desa moderate PM2.5, medium NDVI.
  - Hotel/tourism area with aesthetic plant recommendation.
  - Hutan/green area with low priority.
- [x] Add a sensor simulator script or documented curl command for `POST /readings`.
- [x] Add demo trigger for high alert and resolve flow.
- [x] Save expected demo notes.
- [x] Harden `pranataru.sh` startup with port cleanup and HTTP readiness checks.

Acceptance:
- One command or one documented flow can trigger real-time map/sidebar update.
- Demo can show score change, alert, recommendation, and WebSocket toast.

### Sprint 3 - GEE and Map Layer Honesty

Goal: Make satellite features stable even without live GEE auth.

Tasks:
- [x] Choose live GEE auth or cached demo mode. Current mode: cached/demo fallback unless GEE auth is configured.
- [ ] If live later: document `earthengine authenticate` and service account path.
- [x] If cached: label layers as "cached/demo fallback" and avoid claiming live satellite fetch.
- [x] Add source labels for NDVI, LST, NO2, forest, slope, nightlights, water.
- [x] Add true heatmap layer.
- [x] Derive live/cached map source labels from AI health `gee_source`.

Acceptance:
- Turning on each map layer does not break the demo.
- UI clearly tells whether data is live GEE, cached, or fallback.

### Sprint 4 - Responsible AI and Evidence Panel

Goal: Score judging points for Responsible AI and AI methodology.

Tasks:
- [x] Add "AI Evidence" panel in FE:
  - Scorer model version and R2/MAE if available.
  - Top feature importances.
  - LLM model/provider.
  - Vision provider/source.
  - Fallback status.
- [x] Show invalid reading reason/history.
- [ ] Show manual area override provenance.
- [x] Add disclaimer near Plant Advisor and CO2 estimate.

Acceptance:
- A judge can see how the result was produced without reading code.
- The app does not imply AI output is final policy/field decision.

### Sprint 5 - Final Hardening

Goal: Avoid demo failure.

Tasks:
- [x] Run `npm run build` for frontend.
- [x] Run Node syntax checks for edited backend files.
- [x] Run `python -m compileall pranataru-ai/app`.
- [x] Test `bash pranataru.sh` from clean-ish state.
- [ ] Test fallback with llama-server off.
- [ ] Test alert, export, compass, and map click.
- [x] Test upload, classify, and recompute.
- [ ] Record demo video flow.

Acceptance:
- Dashboard opens at `http://localhost:5173`.
- Backend status reports `online=true`.
- AI health reports scorer + LLM loaded.
- No critical console/server errors during demo path.

## Priority Order

1. Real vision provider or honest vision fallback UI.
2. Demo scenarios + sensor simulator.
3. GEE live/cached decision and map layer source labels.
4. AI evidence panel.
5. Final build/test/video pass.

## Next Execution Plan

### Next 1 - AI Evidence Panel

Goal: make the AI pipeline obvious to judges without opening code.

Tasks:
- [x] Add FE panel/section showing scorer model, Qwen model/provider, vision source, fallback status.
- [x] Show score/vision/sensor provenance per selected location: `score_source`, `vision_source`, latest sensor status.
- [x] Pull model/runtime data from `/api/v1/ai/status` and location score payload.
- [x] Add short Responsible AI copy near score, Plant Advisor, and CO2 estimate.

Acceptance:
- Judge can answer "AI-nya yang mana?" from the UI alone.
- UI clearly says when result is scorer+Qwen, scorer+template, heuristic vision, or formula fallback.

### Next 2 - Vision Credibility

Goal: reduce the biggest multimodal gap.

Tasks:
- [x] Implement local CLIP/SigLIP provider in AI server as `AI_VISION_PROVIDER=clip` or `siglip`.
- [x] Keep `heuristic` as fallback when model/deps are missing.
- [x] Add 5 sample demo photos or generated prompt list for `urban`, `pantai`, `desa`, `hotel`, `hutan`.
- [x] Run upload photo -> classify -> update area type -> recompute score.

Acceptance:
- AI health reports non-heuristic `vision_source` when model is available.
- Demo can honestly claim local image classifier is active.

### Next 3 - GEE / Satellite Honesty

Goal: avoid overclaiming satellite data.

Tasks:
- [x] Choose one mode: live GEE auth or cached demo fallback. Current mode: cached demo fallback.
- [ ] If live later, document `earthengine authenticate` setup.
- [x] If cached, label map layers as cached/demo fallback.
- [x] Add source labels for NDVI, LST, NO2, forest, slope, nightlights, and water.
- [x] Decide whether to add true heatmap or rename claim to priority markers. Current implementation: true Green Priority Heatmap plus priority markers.
- [x] Expose `gee_source` from AI health and show `GEE live` / `cached fallback` in map controls.

Acceptance:
- Turning on layers does not break demo.
- UI source labels match the actual data path.

### Next 4 - Demo Rehearsal

Goal: make the final presentation boringly reliable.

Tasks:
- [ ] Run full manual path: dashboard, AI status, sensor simulator, alert, location detail, photo upload, map click, compass, export.
- [ ] Save screenshots or short demo recording.
- [ ] Write final judging script: problem, AI pipeline, responsible AI, environmental impact, limitations.

Acceptance:
- 3-5 minute flow works without terminal debugging.
- Limitations are framed honestly but confidently.

### Next 5 - Review Fixes and Test Coverage

Goal: reduce the remaining demo/runtime risks found in code review.

Tasks:
- [x] Add DB wrapper logging or dev-mode throw for SQL prepare errors.
- [x] Add upload file validation and cleanup failed upload files.
- [x] Add `PRANATARU_SKIP_SEED=1` so demo state can be preserved when needed.
- [x] Improve `fetchJson()` error handling for non-JSON responses.
- [ ] Add targeted smoke tests/scripts for upload -> classify -> recompute, fallback LLM, alert resolve, export, compass, and map assess.

Acceptance:
- Future SQL mistakes are visible in logs/tests.
- Invalid upload files do not leave orphan files.
- Team can choose clean-seed startup or preserve-demo-state startup.
- Manual demo checklist can be rerun quickly.

### Next 6 - PRD Strengthening

Goal: make the PRD and pitch match what the system truly does.

Tasks:
- [x] Update heatmap implementation status: true Green Priority Heatmap layer is now available.
- [x] Mark satellite as "GEE-backed with cached/demo fallback" unless live auth is used in the recorded demo.
- [x] Add model evidence section: scorer metrics are bootstrap/synthetic-data metrics, Qwen is local inference, CLIP is zero-shot local image classification.
- [x] Add limitations section: not official carbon accounting, not final planting decision, field validation required.
- [x] Add final demo script with exact order: status -> sensor spike -> alert -> location detail -> photo upload -> recommendation -> export.

Acceptance:
- PRD, UI, README, and demo script do not overclaim.
- Judges can understand the AI pipeline without reading code.

### Next 7 - Accuracy and Hardware Readiness

Goal: move from demo-credible to more accurate and hardware-ready.

Tasks:
- [x] Add champion tabular trainer that compares RF, ExtraTrees, and HistGradientBoosting.
- [x] Keep runtime scorer API stable so backend/FE do not care which tabular model wins.
- [x] Add `/api/v1/devices` status endpoint for hardware readiness.
- [x] Add ESP32 and Raspberry Pi sample sender code.
- [x] Document calibration, API keys, online status, and hardware fallback simulator.
- [ ] Collect real paired data: PM2.5 sensor readings, location, area type, NDVI/GEE features, timestamp.
- [ ] Train champion scorer on real+synthetic mix and compare metrics by city/area type.
- [ ] Add a small evaluator report for high-priority recall, MAE, and bucket accuracy.

Acceptance:
- Hardware can send live readings without code changes in backend.
- The model artifact is selected by measured validation metrics, not by assumption.
- We can explain clearly why the active scorer is chosen.

### Next 8 - Production Data Source Integration

Goal: connect credible online sources while keeping provenance honest.

Tasks:
- [x] Add AI external data config for NASA POWER, OpenAQ, Open-Meteo, and GBIF.
- [x] Add `/api/v1/external/status`.
- [x] Add NASA POWER weather fetch endpoint.
- [x] Add Open-Meteo modelled air quality endpoint.
- [x] Add OpenAQ monitoring-location endpoint.
- [x] Add GBIF species match and occurrence endpoints.
- [x] Document source purpose, caveats, and data shapes in `docs/PRODUCTION_DATA_SOURCES.md`.
- [x] Add backend proxy routes if the frontend needs these endpoints directly.
- [x] Add external observation cache table.
- [x] Add score-level `external_context_json` provenance.
- [x] Add manual data collection templates.
- [ ] Feed selected external numeric features into the trained scoring model after retraining.

Acceptance:
- Each external result exposes `source`, `source_url`, request parameters, and cache status.
- No secret API keys are returned in status or payloads.
- Modelled/proxy data is labeled honestly, not as ground truth.

## Commands / Checks

Current health checks:

```bash
curl -s http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8000/api/v1/health
curl -s http://127.0.0.1:3000/api/v1/ai/status
```

Build/test checks:

```bash
bash -n pranataru.sh
python3 -m compileall pranataru-ai/app
cd pranataru-fe && npm run build
```

Manual demo checks:

```bash
# Example shape only. Use an API key from README / seeded devices.
curl -X POST http://localhost:3000/api/v1/readings \
  -H "Content-Type: application/json" \
  -H "x-api-key: pranataru-urban-002" \
  -d '{"pm25":125,"lat":-6.2,"lon":106.8}'
```

## Out of Scope Unless Time Remains

- Full production auth for dashboard users.
- Full admin CRUD for devices and plant catalog.
- Fine-tuning Qwen or vision models.
- Production observability stack.
- Perfect satellite/live remote sensing reliability.
