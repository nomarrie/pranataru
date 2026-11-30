# Production Cleanup Plan

Status 2026-07-09: Phase 1 sebagian besar selesai. File debug/dev sudah
diarsipkan ke `debugging/`, dead code high-confidence sudah dihapus, dependency
frontend yang tidak dipakai sudah dibersihkan.

## Phase 1 - No-risk hygiene

1. Remove obvious scratch files:
   - `diff_src.txt`
   - `diff_pkg.txt`
   - generated `__pycache__/`
   - generated `pranataru-fe/dist/`

2. Move dev/test scripts out of root:
   - `test_llm.py`
   - `test_payload.py`
   - `update_scores.py`
   - `pranataru-ai/testcon.py`

   Suggested destination:

   ```text
   debugging/scripts/
     api/test_payload.py
     gee/testcon.py
     llm/test_llm.py
     data/update_scores.py
   ```

3. Remove the obvious frontend debug marker:
   - `pranataru-fe/src/components/PlantAdvisorCard.jsx:60`

4. Keep current runtime behavior unchanged.

Status: selesai, kecuali cleanup secret/git-index yang perlu keputusan
operasional sebelum commit/share.

## Phase 2 - Production logging

1. Introduce a small logger abstraction:
   - frontend: `src/logger.js` with `debug/info/warn/error` gated by
     `import.meta.env.DEV` or `VITE_LOG_LEVEL`
   - backend: structured logger or minimal wrapper around console gated by
     `NODE_ENV` / `LOG_LEVEL`
   - AI: standard Python `logging`, configured from `AI_LOG_LEVEL`

2. Replace runtime `print` and verbose `console.log`.

3. Keep important errors, but avoid raw SQL, raw stack traces, and secrets in
   production output.

## Phase 3 - Confirm and remove dead code

Review with team, then either delete or archive:

- `pranataru-fe/src/components/AiStatus.jsx`
- `pranataru-fe/src/components/AlertsPanel.jsx`
- `pranataru-fe/src/components/CompassPanel.jsx`
- `pranataru-fe/src/components/Google3DView.jsx`
- `pranataru-ai/app/services/interpolation.py`

Recommended rule: if not used by a current route/screen/demo and no ticket
exists for it, remove it. Git history is the archive.

## Phase 4 - Dependency and bundle cleanup

1. Remove unused frontend dependencies after confirming:
   - `react-icons`
   - `react-map-gl`
   - `react-leaflet`
   - `react-router-dom`

2. Run:

   ```bash
   cd pranataru-fe
   npm install
   npm run build
   ```

3. Code-split heavy map/3D modules:
   - lazy import `CesiumView`
   - lazy import `MapboxView`
   - lazy import 3D-only components

Current build passes, but main JS bundle is about `2,977 kB` minified.

## Phase 5 - Runtime image split

Separate production runtime from local demo/training:

```text
production runtime:
  pranataru-fe/src
  pranataru-server/src
  pranataru-ai/app
  migration files
  required static data

offline/dev:
  pranataru-ai/training
  root data-prep scripts
  demo sensor simulator
  hardware mock/test tools
  docs/demo scripts
```

## Phase 6 - Verification checklist

After cleanup:

- `npm run build` in `pranataru-fe`
- `node --check pranataru-server/src/server.js`
- `python -m compileall pranataru-ai/app`
- health checks:
  - frontend opens
  - backend `/api/v1/health`
  - AI `/api/v1/health`
  - upload photo path
  - map assess path
  - plant advisor path
  - IoT reading path if hardware remains in scope
