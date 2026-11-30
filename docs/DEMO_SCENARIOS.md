# PranaTaru Demo Scenarios

Use this flow to present the app in 3-5 minutes.

## Prerequisites

Start all services:

```bash
bash pranataru.sh
```

Expected status:

```text
LLM: running:started (llama_cpp @ :8080)
Dashboard: http://localhost:5173
```

Health checks:

```bash
curl -s http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8000/api/v1/health
curl -s http://127.0.0.1:3000/api/v1/ai/status
```

Satellite mode:

```text
Primary claim: GEE-backed satellite integration with cached/demo fallback.
Do not claim every layer is live unless GEE auth succeeds during the demo.
```

## Storyline

### 1. Open Dashboard

Show:
- map priority markers and Green Priority Heatmap
- summary cards
- AI status badge
- export button
- alert indicator if present

Message:
PranaTaru combines sensor PM2.5, satellite vegetation context, Random Forest scoring, local Qwen reasoning, and photo-based area analysis.

### 2. Realtime PM2.5 Sensor Update

Run:

```bash
cd pranataru-server
npm run demo:sensor -- urban_spike
```

Expected:
- new readings are accepted through `POST /api/v1/readings`
- score recomputes
- dashboard refreshes through WebSocket/auto refresh
- high PM2.5 can trigger alert

Loop mode for a longer demo:

```bash
cd pranataru-server
npm run demo:sensor -- urban_spike --loop --delay-ms=3000
```

### 3. Inspect A Location

Click an urgent marker.

Show:
- Green Priority Score
- natural-language reasoning
- `score_source`
- `vision_source`
- PM2.5 and NDVI cards
- plant recommendations
- CO2 estimate
- Responsible AI disclaimer

### 4. Human-in-the-loop

Show:
- manual area type override
- invalid latest reading button

Message:
PranaTaru is decision support, not an automatic final decision. Operators can correct area type and mark bad sensor readings invalid.

### 5. Photo Upload / Vision

Upload a representative environment photo from the location panel.

Expected:
- photo stored
- area type result shown
- score recomputed
- `vision_source` shown honestly

Important:
If `vision_source=heuristic`, explain that this is the fallback path. For stronger demo claims, enable CLIP/SigLIP/Qwen-VL before calling it full AI vision.

### 6. Click Any Point Assessment

Click any point on the map.

Expected:
- assessment card appears
- score is calculated for arbitrary lat/lon
- recommendation shown

### 7. Map Layers

Open map controls.

Show:
- NDVI
- LST
- NO2
- forest time-machine
- slope/nightlights/water

Important:
Layer labels in the UI show their source family. If GEE is not authenticated, say the demo uses cached/demo fallback behavior. Do not claim live satellite tiles unless GEE auth is working.

Current wording to use:
"PranaTaru is wired to Google Earth Engine datasets. For demo reliability, the UI labels layers as live-GEE when auth works and cached/demo fallback when auth is unavailable."

### 8. Compass

Open Compass panel.

Show:
- nearest urgent zone
- direction/distance

### 9. Alerts and Export

Show:
- alert list
- resolve alert
- export CSV

## Scenario Commands

```bash
cd pranataru-server

npm run demo:sensor -- urban_spike
npm run demo:sensor -- pantai_demo
npm run demo:sensor -- desa_demo
npm run demo:sensor -- hotel_demo
npm run demo:sensor -- hutan_demo
```

## Scenario Meanings

| Scenario | Purpose |
|---|---|
| `urban_spike` | Shows high PM2.5, urgent score, alert trigger. |
| `pantai_demo` | Shows coastal context and coastal plant recommendation. |
| `desa_demo` | Shows moderate rural/agroforestry case. |
| `hotel_demo` | Shows manual area override into hotel/tourism use case. |
| `hutan_demo` | Shows low-priority green baseline. |

## Final Demo Claims

Safe to claim now:
- three-tier app
- realtime PM2.5 ingestion
- RF-based Green Priority Score
- local Qwen LLM orchestrator
- photo upload with local CLIP vision and heuristic fallback
- Green Priority Heatmap generated from location scores
- human-in-the-loop validation
- alerting, compass, export
- satellite/GEE integration with cached/demo fallback labels

Do not overclaim yet:
- "live GEE satellite" unless GEE auth works during demo
- "production carbon accounting" for CO2 estimates
