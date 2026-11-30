# Debugging Code Inventory

## Frontend console/debug lines

High-priority cleanup:

| File | Line | Temuan | Rekomendasi |
| --- | ---: | --- | --- |
| `pranataru-fe/src/components/PlantAdvisorCard.jsx` | 60 | `console.log("KODE BARU BERHASIL DIMUAT OLEH BROWSER!")` | Dihapus pada cleanup 2026-07-09. |
| `pranataru-fe/src/App.jsx` | 59 | `console.error("Live batch failed", e)` | Ganti ke logger/dev-only atau tampilkan error state. |
| `pranataru-fe/src/api.js` | 123 | `console.error("SSE parse error", e)` | Dev-only logger, jangan noisy di production. |
| `pranataru-fe/src/components/MapView.jsx` | 75, 220, 353, 452 | Console error untuk GEE/rekomendasi/batch. | Konsol boleh untuk dev, production sebaiknya centralized logger atau silent fallback UI. |
| `pranataru-fe/src/components/MapboxView.jsx` | 153, 247 | Console error/warn. | Gate behind dev flag. |
| `pranataru-fe/src/components/CesiumView.jsx` | 58, 182 | Console warn/error untuk 3D assets/GEE heatmap. | Gate behind dev flag; tampilkan state ke UI. |
| `pranataru-fe/src/components/KompasPage.jsx` | 362, 377 | Console warn/error orientation/assess. | Gate behind dev flag. |
| `pranataru-fe/src/components/AlertsPanel.jsx` | 15 | `console.error(e)` mentah. | Ganti toast/error handling. |

## Backend console/debug lines

| File | Line | Temuan | Rekomendasi |
| --- | ---: | --- | --- |
| `pranataru-server/src/server.js` | 24 | Banner startup via `console.log`. | Boleh untuk dev; production pakai structured logger. |
| `pranataru-server/src/server.js` | 38, 40, 44 | Shutdown logs. | Boleh, tapi structured logger lebih baik. |
| `pranataru-server/src/websocket/index.js` | 14, 135, 139 | Connect/disconnect/init logs. | Gate verbose logs, karena ramai saat banyak client. |
| `pranataru-server/src/services/scoringService.js` | 138, 155 | Score result/fallback logs per compute. | Pindah ke debug-level logger. |
| `pranataru-server/src/services/ndviFetchService.js` | 27, 41 | GEE fetch logs. | Debug-level, jangan `console.log` per lokasi di production. |
| `pranataru-server/src/jobs/ndviScheduler.js` | 17, 20, 22, 26, 33 | Cron lifecycle logs. | Structured logger; keep error/warn. |
| `pranataru-server/src/events/subscribers.js` | 17, 27, 36, 40 | Event subscriber logs. | Keep errors, make init debug/info. |
| `pranataru-server/src/database/connection.js` | 22, 23, 98 | DB error logs, includes SQL text. | In production avoid printing raw SQL if it may include sensitive values. |
| `pranataru-server/src/middleware/errorHandler.js` | 31 | Logs full error object. | Production should hide stack/PII; preserve request id. |
| `pranataru-server/scripts/demo-sensor.js` | multiple | Demo simulator logs. | Move out of production runtime tree. |

## AI Python print/logger lines

High-priority cleanup in runtime:

| File | Temuan | Rekomendasi |
| --- | --- | --- |
| `pranataru-ai/app/main.py` | Startup banner and model details via `print`. | Replace with `logging` and respect `AI_LOG_LEVEL`. |
| `pranataru-ai/app/services/predictor.py` | Model load messages via `print`. | Use logger info/warn. |
| `pranataru-ai/app/services/classifier.py` | Vision provider load/fallback messages via `print`. | Use logger with levels. |
| `pranataru-ai/app/services/orchestrator.py` | LLM/Ollama/OpenAI-compatible errors via `print`. | Use logger warning/error. |
| `pranataru-ai/app/api/chatbot.py` | Stream/image errors via `print`. | Use logger; return safe stream event. |
| `pranataru-ai/app/api/assess.py` | Stream errors via `print`. | Use logger. |
| `pranataru-ai/app/services/journal_context.py` | JSON load error via `print`. | Use logger warning. |
| `pranataru-ai/app/services/bootstrap.py` | Setup messages via `print`. | Use logger; avoid auto bootstrap in production unless explicit. |
| `pranataru-ai/app/services/scoring_modifier.py` | Missing modifier warning via `print`. | Use logger warning. |

`pranataru-ai/app/services/gee_service.py` already uses `logging`; keep, but
review error volume around repeated GEE failures.

Training scripts may keep `print` because they are CLI tools, but they should
not be part of production runtime logs.

## Hardware logs

Hardware code intentionally prints sensor/JSON lines:

- `hardware/main.cpp`: `Serial.print` is part of device protocol and human
  diagnostics. Do not remove blindly.
- `hardware/pranataru_gateway.py`: pairing code, LCD fallback, mock mode, and
  web access logs are operational. Gate verbose console display with config,
  but keep critical pairing output.

## Broad catch/pass patterns to review

High-value cleanup targets:

- `pranataru-ai/app/services/area_classifier.py`: bare `except: pass`.
- `pranataru-ai/app/services/orchestrator.py`: several `except Exception: pass`.
- `pranataru-ai/app/services/classifier.py`: multiple broad exception paths.
- `pranataru-ai/app/api/chatbot.py` and `app/api/assess.py`: stream parsing
  errors can be swallowed.
- `pranataru-fe/src/components/IotPairingPage.jsx`,
  `ChatbotPage.jsx`, `KompasPage.jsx`: empty catches should at least update
  UI state or debug logger.
- `pranataru-server/src/routes/photoRoutes.js`: `catch {}` around unlink is
  acceptable, but should be isolated helper if repeated.

## Demo/mock/fallback markers

These are not all bugs. They are useful demo safety nets, but production should
make them explicit:

- `pranataru-server/scripts/demo-sensor.js`
- `pranataru-server/src/services/recommendationService.js`: "dummy
  bali_plants.json" comment.
- `pranataru-server/src/services/plantCatalogService.js`: source
  `bali_plants_demo_catalog`.
- `pranataru-ai/training/generate_data.py`: synthetic training data.
- `pranataru-ai/app/services/bootstrap.py`: bootstrap development model.
- `pranataru-ai/app/services/classifier.py`: heuristic fallback.
- `pranataru-ai/app/services/orchestrator.py`: template fallback.
- `hardware/pranataru_gateway.py`: mock sensor and demo coordinates.
- UI copy in `DetailPanel.jsx` and `AiEvidencePanel.jsx` already discloses demo
  or fallback behavior; keep disclosure honest.
