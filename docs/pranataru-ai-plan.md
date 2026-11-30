# PranaTaru — Implementation Plan

## 3 Komponen

| Komponen | Path | Stack | Status |
|---|---|---|---|
| **BE Server** | `pranataru-server/` | Node.js + Express + SQLite | Existing (43 files) |
| **AI Server** | `pranataru-ai/` | Python + FastAPI + scikit-learn + CLIP | Baru |
| **Frontend** | `pranataru-fe/` | React/Vue | Nanti |

---

## Fase 1: AI Training (Python)

### Files

```
pranataru-ai/
├── requirements.txt
├── .env.example
├── data/
│   └── synthetic_training.csv      # Generated 100K samples
├── training/
│   ├── generate_data.py            # Generate synthetic data
│   ├── train.py                    # Train RF → model.pkl + metadata.pkl
│   └── evaluate.py                 # Metrics, plots, feature_importance
└── app/
    └── models/
        ├── model.pkl               # Trained RF (by train.py)
        └── metadata.pkl            # Metrics + feature_importance
```

### Steps

1. **generate_data.py** — 100K synthetic samples:
   - pm25_avg (5-200), pm25_max, pm25_min, pm25_std
   - ndvi_value (-0.2-0.9), ndvi_trend
   - hour_of_day, day_of_week
   - area_type one-hot
   - reading_count_24h
   - Target: formula-based score + non-linear adjustments + noise

2. **train.py** — Random Forest:
   - Train/Test split 80/20
   - n_estimators=200, max_depth=15
   - Output: model.pkl + metadata.pkl

3. **evaluate.py** — Print metrics:
   - MAE, R², RMSE
   - Feature importance chart data
   - Confusion matrix (bucketed: Rendah/Sedang/Tinggi)

---

## Fase 2: AI Server (Python FastAPI)

### Files

```
pranataru-ai/
├── requirements.txt
├── .env.example
├── app/
│   ├── main.py                     # FastAPI app + lifespan
│   ├── config.py                   # Pydantic Settings
│   ├── api/
│   │   ├── __init__.py
│   │   ├── router.py               # Mount all routes
│   │   ├── predict.py              # POST /api/v1/predict (orchestrator)
│   │   ├── health.py               # GET /api/v1/health
│   │   └── model_info.py           # GET /api/v1/model/info
│   ├── services/
│   │   ├── __init__.py
│   │   ├── predictor.py            # RF model load + predict
│   │   ├── classifier.py           # CLIP image classification
│   │   └── orchestrator.py         # LLM orchestration
│   └── schemas/
│       ├── __init__.py
│       └── models.py               # Pydantic request/response
├── app/models/
│   ├── model.pkl
│   └── metadata.pkl
└── Makefile
```

### API Contract

See PRD §6 — 3 endpoints: /predict, /health, /model/info

### Orchestrator Logic (orchestrator.py)

```
/predict request masuk
  ↓
RF model → score mentah + feature_importance
  ↓
CLIP (if image provided) → area_type + confidence
  ↓
LLM prompt:
  "Kamu adalah asisten AI PranaTaru...
   Data: [sensor, ndvi, rf_score, clip_result, plant_options]
   Tugas: generate score final, rekomendasi, reasoning, saran aksi"
  ↓
LLM return → format → response
  ↓
Fallback: if LLM fails → RF score + template reasoning
```

---

## Fase 3: BE Proxy (Node.js Changes)

### Files Changed (minimal)

| File | Action | Description |
|---|---|---|
| `.env.example` | Modified | + AI_SERVER_URL, AI_TIMEOUT_MS, AI_FALLBACK |
| `src/config/index.js` | Modified | + aiServerUrl, aiTimeoutMs, aiFallbackEnabled |
| `src/services/aiClient.js` | **New** | fetch to AI server + timeout + health check |
| `src/services/aiFeatureBuilder.js` | **New** | build 14 features from DB |
| `src/services/scoringService.js` | Modified | async AI-first with formula fallback |
| `src/database/migrations/002_ai_scoring.sql` | **New** | + ai_model_version, ai_used, llm_version |

### Fallback Chain

```
scoringService.computeAndSave(locationId)
  ↓
buildAiFeatures(locationId)  ── null ──▶ abort
  ↓
callAiPredict(features) ── success ──▶ save AI result
  ↓                                ↓
  fail/timeout                 save AI result
  ↓                                ↓
formula fallback         emit score:updated
```

---

## Fase 4: Frontend (Nanti)

Simple dashboard:
- Leaflet/MapLibre heatmap lokasi + score
- Detail panel: score, NDVI chart (Chart.js), rekomendasi
- Upload foto form
- AI status indicator

---

## File Creation Order

```
Phase 1: AI Training (Python)
  1. requirements.txt
  2. .env.example
  3. training/generate_data.py
  4. training/train.py
  5. training/evaluate.py
  6. RUN: python training/train.py → model.pkl

Phase 2: AI Server (Python FastAPI)
  7. app/config.py
  8. app/schemas/models.py
  9. app/services/predictor.py
  10. app/services/classifier.py
  11. app/services/orchestrator.py
  12. app/api/predict.py
  13. app/api/health.py
  14. app/api/model_info.py
  15. app/api/router.py
  16. app/main.py
  17. Makefile
  18. TEST: uvicorn run + curl /health, /predict

Phase 3: BE Proxy (Node.js)
  19. src/services/aiClient.js
  20. src/services/aiFeatureBuilder.js
  21. src/config/index.js (modify)
  22. src/services/scoringService.js (modify)
  23. src/database/migrations/002_ai_scoring.sql
  24. TEST: npm run setup + start server + test /locations

Phase 4: Frontend (later)
```
