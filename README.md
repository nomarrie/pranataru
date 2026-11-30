# PranaTaru

**PranaTaru** adalah platform pemantauan lingkungan dan rekomendasi penghijauan berbasis *Artificial Intelligence*, citra satelit **Google Earth Engine**, korpus **jurnal ilmiah Indonesia**, dan sensor **IoT lapangan**.

Sistem ini memadukan data partikulat udara (PM1.0, PM2.5, PM10), kondisi tanah dan iklim mikro, citra satelit, klasifikasi foto lahan, model *machine learning* tabular, serta **LLM lokal** untuk menentukan prioritas area penghijauan beserta jenis tanaman yang paling sesuai secara ilmiah.

---

## Cara Menjalankan (Quick Start)

### Prasyarat
- **Windows (disarankan pakai `pranataru.py`):**
  - **Python 3.10–3.12 (64-bit / AMD64)** dari [python.org](https://www.python.org/downloads/) — **bukan** ARM64 dan **bukan** versi Microsoft Store.
  - **Node.js LTS** (v18/v20+).
- **Linux / macOS (disarankan pakai `pranataru.sh` atau `pranataru.py`):**
  - Python 3.10–3.12, Node.js LTS, dan Git.
- **Ruang disk:** estimasi ~7 GB (untuk dependensi dan model LLM lokal).

### Menjalankan Semua Layanan Sekaligus

- **Windows (PowerShell / CMD):**
  ```powershell
  py pranataru.py
  ```
  *(Jika ingin jalan cepat tanpa LLM lokal / memakai template fallback: `$env:PRANATARU_SKIP_LLM="1"; py pranataru.py`)*

- **Linux / macOS:**
  ```bash
  bash pranataru.sh
  ```

Pada pemakaian pertama, skrip starter otomatis akan:
1. Membuat file `.env` dari `.env.example` jika belum tersedia.
2. Membuat *virtual environment* Python (`pranataru-ai/myenv`) dan menginstal `requirements.txt`.
3. Menjalankan `npm install` pada backend (`pranataru-server`) dan frontend (`pranataru-fe`).
4. Menjalankan migrasi database SQLite serta *seed* data awal jika database masih kosong.
5. Menyiapkan model scoring tabular, mengunduh/menjalankan model LLM lokal (`Qwen3.5-9B-Q4_K_M.gguf` via `llama.cpp`), lalu menyalakan seluruh layanan.

### Alamat Layanan

| Layanan | URL |
|---|---|
| Frontend Dashboard | http://localhost:5173 |
| Backend API | http://localhost:3000/api/v1 |
| AI Server API | http://localhost:8000/api/v1 |
| Local LLM Server (`llama.cpp`) | http://localhost:8080/v1/chat/completions |

> **Catatan Performa:** Kecepatan analisis LLM dan pemrosesan gambar bergantung pada spesifikasi perangkat. Jika perangkat terbatas, jalankan dengan `PRANATARU_SKIP_LLM=1` atau hubungi tim melalui bagian [Kontak Teknis](#kontak-teknis) untuk akses demo yang di-hosting.

---

## Struktur Proyek

| Folder / File | Peran | Teknologi |
|---|---|---|
| `pranataru-fe/` | Dashboard web interaktif (peta 2D/3D, identifikasi lahan, kompas, IoT, chatbot) | React, Vite, Tailwind, Mapbox GL, Cesium, Socket.IO |
| `pranataru-server/` | Backend REST API, database SQLite, realtime WebSocket, proxy AI, static file | Node.js, Express, Socket.IO, `sql.js` |
| `pranataru-ai/` | Scoring prioritas, vision classifier, Google Earth Engine, chatbot & LLM | Python, FastAPI, `scikit-learn`, `transformers`, Earth Engine |
| `hardware/` | Gateway sensor lapangan Raspberry Pi + firmware Arduino | Raspberry Pi, PMS7003, Arduino (Soil, BH1750, BME280), TFT ILI9341 |
| `jurnal/` | Korpus **8 PDF jurnal ilmiah** & basis data terstruktur **259 tanaman** (`plants_structured.json`) | PDF + JSON |
| `images/` | Aset gambar tanaman untuk kartu rekomendasi | Static images |
| `data/` | Template dataset & registri sumber data (`source_registry.json`) | CSV + JSON |
| `docs/` | Dokumen arsitektur, skenario demo, sumber data, dan integrasi hardware | Markdown |
| `models/` | Lokasi default model GGUF LLM lokal (di-ignore Git, auto-download) | GGUF |
| `pranataru.py` | Starter lintas platform (*cross-platform*, disarankan untuk Windows) | Python stdlib |
| `pranataru.sh` | Starter all-in-one untuk Linux / macOS | Bash |

---

## Arsitektur Sistem

```text
┌──────────────────────────┐
│ Hardware Gateway (IoT)   │
│ Raspberry Pi + Arduino   │
│ PMS7003 / Soil / Lux /   │
│ BME280 / LCD TFT         │
└────────────┬─────────────┘
             │ POST readings / heartbeat / Socket.IO
             ▼
┌──────────────────────────┐       REST + Socket.IO       ┌──────────────────────────┐
│ Backend Server           │◄────────────────────────────►│ Frontend Dashboard       │
│ Express + SQLite (sql.js)│                              │ React + Mapbox + Cesium  │
└────────────┬─────────────┘                              └──────────────────────────┘
             │ Internal REST
             ▼
┌──────────────────────────┐      OpenAI-compatible       ┌──────────────────────────┐
│ AI Server                │◄────────────────────────────►│ Local LLM (llama.cpp)    │
│ FastAPI + ML + CLIP + GEE│                              │ Qwen3.5-9B-Q4_K_M        │
└──────────────────────────┘                              └──────────────────────────┘
```

---

## Sistem Data & AI

### 1. Data Satelit (Google Earth Engine) & API Publik
- **Copernicus Sentinel-2 (`COPERNICUS/S2_SR_HARMONIZED`) & MODIS (`MOD13Q1`):** indeks kehijauan vegetasi (NDVI).
- **NASA MODIS (`MOD11A2`):** suhu permukaan tanah (LST) dan deteksi *Urban Heat Island*.
- **Copernicus Sentinel-5P (`COPERNICUS/S5P/NRTI/L3_NO2`):** konsentrasi gas polutan NO₂ troposfer.
- **Google Dynamic World (`GOOGLE/DYNAMICWORLD/V1`):** klasifikasi tutupan lahan otomatis.
- **NASA SRTM (`CGIAR/SRTM90_V4`) & JRC Global Surface Water:** elevasi, kemiringan lereng, dan frekuensi air permukaan.
- **NASA FIRMS, Hansen Forest Change, & NOAA VIIRS:** titik panas Karhutla, perubahan tutupan hutan, dan cahaya malam.
- **API Publik Pendukung:** NASA POWER (cuaca/radiasi), Open-Meteo Air Quality, OpenAQ, dan GBIF (taksonomi spesies).

### 2. Basis Data Jurnal Ilmiah (`jurnal/`)
Rekomendasi tanaman disusun dari **259 entri tanaman terstruktur** ([`jurnal/plants_structured.json`](jurnal/plants_structured.json)) yang diekstrak dari literatur ilmiah Indonesia (Universitas Udayana, Jurnal Penelitian Hutan Tanaman 2025, Jurnal Al-Azhar Indonesia 2014, Jurnal Biologi Indonesia 2014, Jurnal Hutan Lestari 2022, serta referensi BRGM/LHK/IPB terkait restorasi gambut dan *green firebreak*), dilengkapi 3 jurnal pendukung ekologi. Seluruh PDF jurnal dapat dibuka langsung dari *dashboard* melalui endpoint `/jurnal/*.pdf`.

### 3. Model AI yang Digunakan

| Komponen | Model / Metode | Fungsi |
|---|---|---|
| Green Priority Scorer | `HistGradientBoostingRegressor` | Menghitung Skor Prioritas Hijau 0–100 (MAE 2,421; RMSE 3,034; R² 0,951 pada evaluasi bootstrap 80.000/20.000 sampel) |
| Vision & Validasi Foto Lahan | CLIP (`openai/clip-vit-base-patch32`), ResNet50, Qwen-VL, heuristic fallback | Memvalidasi foto lahan luar ruangan (menolak objek non-lahan seperti laptop/ruangan/dokumen), lalu mengklasifikasi area, tanah, cahaya, kelembapan, dan permukaan |
| LLM Orchestrator & Chatbot Tara | Qwen3.5-9B Q4_K_M (`llama.cpp`) | Menyusun analisis lahan, alasan ilmiah rekomendasi tanaman dari jurnal, dan tanya jawab lingkungan interaktif |

---

## Fitur Utama

- **Peta Prioritas 2D & 3D:** Peta interaktif Mapbox GL dan globe 3D Cesium dengan layer satelit (NDVI, LST, NO₂, Karhutla, tutupan hutan) serta pembaruan *real-time* via Socket.IO.
- **Identifikasi Lahan (Foto):** Unggah atau ambil foto lahan; CLIP memvalidasi keaslian foto lahan, menganalisis kondisi mikro, lalu LLM merekomendasikan tanaman berbasis jurnal ilmiah.
- **Kompas Prioritas & IoT Pairing:** Pemasangan perangkat Raspberry Pi + Arduino (mode `hybrid` PMS7003 + Soil/BH1750/BME280, `pms7003`, atau `arduino`) dengan *safe shutdown* jarak jauh.
- **Asisten AI Tara:** Chatbot khusus topik lingkungan, tanaman, kualitas udara, Karhutla, dan integrasi data sensor IoT *real-time*.

---

## Konfigurasi Penting

### Google Earth Engine
Simpan file kredensial service account di `pranataru-ai/service-account.json` (otomatis diabaikan oleh `.gitignore`).

### Opsi Starter (Environment Variables)
```bash
# Jalankan tanpa LLM lokal (mode cepat / template fallback)
PRANATARU_SKIP_LLM=1 bash pranataru.sh

# Gunakan file model GGUF di lokasi khusus
PRANATARU_LLM_MODEL_PATH=/path/to/model.gguf bash pranataru.sh

# Reset ulang data sample database
PRANATARU_RESET_DB=1 bash pranataru.sh

# Jalankan migrasi tanpa seed ulang
PRANATARU_SKIP_SEED=1 bash pranataru.sh
```
*(Di Windows PowerShell, gunakan `$env:PRANATARU_SKIP_LLM="1"; py pranataru.py`.)*

---

## Ringkasan Endpoint API

### Backend (`http://localhost:3000/api/v1`)
| Method | Endpoint | Fungsi |
|---|---|---|
| `GET` | `/health` | Health check backend |
| `POST` | `/readings` | Kirim data sensor PM2.5 (`x-api-key`) |
| `GET` | `/locations` | Daftar lokasi dan skor prioritas terbaru |
| `POST` | `/plant-advice` | Analisis foto lahan + validasi CLIP |
| `POST` | `/plant-advice/llm` | Rekomendasi tanaman berbasis jurnal via LLM |
| `GET` | `/dashboard/summary` | Statistik ringkas dashboard |
| `GET` | `/compass/target` | Target prioritas penghijauan terdekat |
| `POST` | `/iot/register` & `/iot/pair` | Registrasi dan pairing Raspberry Pi ↔ Web/HP |

### AI Server (`http://localhost:8000/api/v1`)
| Method | Endpoint | Fungsi |
|---|---|---|
| `GET` | `/health` & `/model/info` | Status layanan dan metadata model |
| `GET` | `/assess` | Analisis lengkap koordinat (GEE + skor + Karhutla) |
| `POST` | `/predict` | Scoring tabular lengkap |
| `POST` | `/classify-image` | Klasifikasi dan validasi foto lahan |
| `POST` | `/plant-advice` & `/plant-advice-llm` | Rekomendasi tanaman cepat dan berbasis LLM |
| `POST` | `/chatbot` | Streaming asisten AI Tara |
| `GET` | `/gee/status` & `/gee/mapid/*` | Status dan tile layer Google Earth Engine |

---

## Dokumentasi Modul

| Dokumen | Isi |
|---|---|
| [`pranataru-fe/README.md`](pranataru-fe/README.md) | Frontend dashboard dan alur UI |
| [`pranataru-server/README.md`](pranataru-server/README.md) | Backend API, database SQLite, WebSocket |
| [`pranataru-ai/README.md`](pranataru-ai/README.md) | Model AI, endpoint FastAPI, GEE, dan LLM |
| [`hardware/README.md`](hardware/README.md) | Wiring sensor, gateway Raspberry Pi, LCD, pairing |
| [`hardware/RUNBOOK.md`](hardware/RUNBOOK.md) | Panduan operasional lapangan Raspberry Pi |
| [`docs/DEMO_SCENARIOS.md`](docs/DEMO_SCENARIOS.md) | Skenario demo presentasi |

---

## Kontak Teknis

Jika mengalami kendala teknis saat instalasi atau memerlukan tautan *hosting* demo, silakan hubungi tim melalui Instagram:

| No | Nama | Instagram |
|---|---|---|
| 1 | I Putu Sumardana | [@gvixen_](https://instagram.com/gvixen_) |
| 2 | Made Raditya Adi Pramana Putra | [@mdraditya_](https://instagram.com/mdraditya_) |
| 3 | Ni Putu Putri Raismayanti | [@putrirsmynti_](https://instagram.com/putrirsmynti_) |
