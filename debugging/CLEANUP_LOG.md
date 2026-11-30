# Cleanup Log

Tanggal cleanup: 2026-07-09

## Dihapus dari runtime/source tree

- `pranataru-fe/src/components/AiStatus.jsx`
- `pranataru-fe/src/components/AlertsPanel.jsx`
- `pranataru-fe/src/components/CompassPanel.jsx`
- `pranataru-fe/src/components/Google3DView.jsx`
- `pranataru-ai/app/services/interpolation.py`
- `gambar tanaman-20260708T162748Z-3-001.zip`
- generated `pranataru-fe/dist/`
- generated `__pycache__/` di source tree

Alasan:

- Tidak terjangkau dari entrypoint runtime saat audit.
- Redundant dengan implementasi aktif.
- Generated/cache/archive mentah, bukan source production.

## Dipindahkan ke `debugging/`

- `test_llm.py` -> `debugging/scripts/llm/test_llm.py`
- `test_payload.py` -> `debugging/scripts/api/test_payload.py`
- `update_scores.py` -> `debugging/scripts/api/update_scores.py`
- `prepare_plants.py` -> `debugging/scripts/data-prep/prepare_plants.py`
- `inject_images.py` -> `debugging/scripts/data-prep/inject_images.py`
- `pranataru-ai/testcon.py` -> `debugging/scripts/gee/testcon.py`
- `pranataru-ai/data/grepplant.py` -> `debugging/scripts/data-prep/grepplant.py`
- `diff_src.txt` -> `debugging/artifacts/diff_src.txt`
- `diff_pkg.txt` -> `debugging/artifacts/diff_pkg.txt`

Alasan:

- Masih berguna untuk reproduksi/debug/data preparation.
- Tidak relevan sebagai runtime source.
- Root repo dan folder service jadi lebih rapi.

## Dependency dibersihkan

Dihapus dari `pranataru-fe/package.json` dan `package-lock.json` karena tidak
ada import di `pranataru-fe/src`:

- `react-icons`
- `react-map-gl`
- `react-leaflet`
- `react-router-dom`

## Tetap dipertahankan

- `pranataru-ai/service-account.json`
  Tetap ada karena local GEE baru dikonfigurasi untuk memakai file ini.
  Untuk share/production, file ini harus di-untrack dari git dan key sebaiknya
  dirotasi.

- `pranataru-server/data/pranataru.db`
  Tetap ada karena masih dipakai default backend lokal. Untuk production,
  sebaiknya DB dibuat dari migrations/seeds atau memakai DB eksternal.

