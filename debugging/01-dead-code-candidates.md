# Dead Code Candidates

## Ringkasan

Status setelah cleanup 2026-07-09: kandidat high-confidence di bawah sudah
dibersihkan dari runtime tree. File dev yang masih berguna dipindahkan ke
`debugging/scripts/`; file runtime yatim dan archive redundant dihapus.

Kategori utama:

- Frontend punya 4 komponen yang tidak terjangkau dari `main.jsx`.
- Backend runtime dari `server.js` tidak menunjukkan file yatim di `src`.
- AI runtime punya 1 service yang tampak yatim, sedangkan folder `training/`
  adalah tooling offline, bukan runtime FastAPI.
- Root repo berisi beberapa script eksperimen/test yang sebaiknya dipindah
  ke folder dev/debug atau dihapus setelah dikonfirmasi.
- Beberapa dependency frontend tampak tidak dipakai.

## Frontend orphan candidates

Confidence: high untuk "tidak di-import dari entrypoint saat ini".

| File | Bukti | Rekomendasi |
| --- | --- | --- |
| `pranataru-fe/src/components/AiStatus.jsx` | Tidak terjangkau dari `src/main.jsx`. Fungsinya overlap dengan `AiEvidencePanel.jsx`. | Dihapus. |
| `pranataru-fe/src/components/AlertsPanel.jsx` | Tidak terjangkau dari `src/main.jsx`. | Dihapus. |
| `pranataru-fe/src/components/CompassPanel.jsx` | Tidak terjangkau dari `src/main.jsx`. Fitur compass sekarang memakai `KompasPage.jsx` dan `KompasBottomSheet.jsx`. | Dihapus. |
| `pranataru-fe/src/components/Google3DView.jsx` | Tidak terjangkau dari `src/main.jsx`. 3D aktif tampak memakai `CesiumView.jsx` dan `MapboxView.jsx`. | Dihapus. |

## Frontend unused dependency candidates

Confidence: medium, berdasarkan pencarian import di `pranataru-fe/src`.

| Dependency | Bukti | Rekomendasi |
| --- | --- | --- |
| `react-icons` | Tidak ditemukan import di `src`. | Dihapus dari package manifest/lockfile. |
| `react-map-gl` | Tidak ditemukan import di `src`; Mapbox memakai `mapbox-gl`. | Dihapus dari package manifest/lockfile. |
| `react-leaflet` | Tidak ditemukan import di `src`; Leaflet dipakai langsung via `leaflet`. | Dihapus dari package manifest/lockfile. |
| `react-router-dom` | Tidak ditemukan import di `src`; navigasi memakai state lokal. | Dihapus dari package manifest/lockfile. |

Catatan build: `npm run build` berhasil, tetapi bundle utama sekitar `2,977 kB`
minified. `Cesium`, `Mapbox`, dan fitur 3D sebaiknya di-lazy-load sebelum
production.

## Backend orphan candidates

Confidence: medium-high.

Reachability dari:

- `pranataru-server/src/server.js`
- `pranataru-server/src/database/migrate.js`
- `pranataru-server/src/database/seed.js`

Tidak menemukan orphan candidate di `pranataru-server/src`.

Backend masih punya script dev:

| File | Status | Rekomendasi |
| --- | --- | --- |
| `pranataru-server/scripts/demo-sensor.js` | Demo/dev utility, bukan runtime production. | Pindahkan ke `debugging/scripts/` atau `scripts/demo/`, dan jangan ikut container production. |
| `pranataru-server/src/database/generate_seed.py` | Generator seed manual. | Pindahkan ke tooling/data-prep atau dokumentasikan sebagai dev-only. |

## AI runtime orphan candidates

Confidence: medium.

| File | Bukti | Rekomendasi |
| --- | --- | --- |
| `pranataru-ai/app/services/interpolation.py` | Tidak terjangkau dari `app/main.py`. Backend sudah punya `idwService.js`; AI `assess.py` memakai GEE + scoring modifier. | Dihapus. |

## AI offline tooling, bukan runtime production

Folder `pranataru-ai/training/` tidak terjangkau dari FastAPI runtime, tetapi
masih valid sebagai tooling offline:

- `training/data_pipeline.py`
- `training/evaluate.py`
- `training/fetch_bmkg_data.py`
- `training/fetch_gee_ndvi.py`
- `training/generate_data.py`
- `training/train.py`
- `training/train_champion.py`

Rekomendasi: jangan hapus otomatis. Untuk production image, exclude folder ini
atau buat image terpisah `training`.

## Root-level debug/dev candidates

Confidence: high sebagai "bukan runtime service".

| File | Rekomendasi |
| --- | --- |
| `test_llm.py` | Dipindahkan ke `debugging/scripts/llm/test_llm.py`. |
| `test_payload.py` | Dipindahkan ke `debugging/scripts/api/test_payload.py`. |
| `update_scores.py` | Dipindahkan ke `debugging/scripts/api/update_scores.py`. |
| `prepare_plants.py` | Dipindahkan ke `debugging/scripts/data-prep/prepare_plants.py`. |
| `inject_images.py` | Dipindahkan ke `debugging/scripts/data-prep/inject_images.py`. |
| `diff_src.txt` | Dipindahkan ke `debugging/artifacts/diff_src.txt`. |
| `diff_pkg.txt` | Dipindahkan ke `debugging/artifacts/diff_pkg.txt`. |
| `pranataru-ai/testcon.py` | Dipindahkan ke `debugging/scripts/gee/testcon.py`. |
| `pranataru-ai/data/grepplant.py` | Dipindahkan ke `debugging/scripts/data-prep/grepplant.py`. |

## Generated/local artifacts

Ini bukan dead code, tapi tidak cocok untuk source repo production:

- `pranataru-fe/dist/`
- `node_modules/`
- `pranataru-ai/myenv/`
- `pranataru-ai/.venv/`
- `__pycache__/`
- `vendor/`
- `gambar tanaman-20260708T162748Z-3-001.zip`
- `hardware/data/gateway.db`
- `pranataru-server/data/pranataru.db` jika ingin DB dibuat dari migration/seed.
