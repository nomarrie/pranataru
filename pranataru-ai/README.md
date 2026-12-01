# NOTE 

DILARANG mengubah service_account.json apapun itu perubahannya 

# PranaTaru Server

`pranataru-ai` adalah service AI berbasis FastAPI. Modul ini menghitung Green Priority Score, mengambil data satelit Google Earth Engine, mengklasifikasi foto lingkungan, memilih tanaman, dan menyusun reasoning/saran aksi dengan LLM lokal.

## Peran dalam Sistem

```text
Backend Express
  │
  ├── POST /api/v1/predict          → scoring + rekomendasi
  ├── POST /api/v1/classify-image   → klasifikasi foto
  ├── GET  /api/v1/assess           → analisis koordinat
  ├── POST /api/v1/assess-batch     → analisis banyak titik
  └── GET  /api/v1/gee/*            → layer dan data satelit

AI Server
  │
  ├── scikit-learn scorer
  ├── vision classifier
  ├── Google Earth Engine
  ├── external data providers
  └── local LLM via llama.cpp
```

## Teknologi

| Komponen | Teknologi |
|---|---|
| API server | FastAPI, Uvicorn |
| Schema | Pydantic |
| Tabular ML | scikit-learn, pandas, numpy, joblib |
| Vision | PyTorch, transformers, PIL |
| Satellite | Google Earth Engine Python API |
| HTTP client | httpx |
| LLM | OpenAI-compatible local endpoint, default llama.cpp |

## Cara Menjalankan

Direkomendasikan dari root:

```bash
bash pranataru.sh
```

Menjalankan AI server saja:

```bash
cd pranataru-ai
python3 -m venv myenv
source myenv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Windows Git Bash/WSL:

```bash
cd pranataru-ai
python -m venv myenv
source myenv/Scripts/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Health check:

```bash
curl http://localhost:8000/api/v1/health
```

## Struktur Folder

```text
pranataru-ai/
├── app/
│   ├── api/
│   │   ├── health.py              # Status model/runtime
│   │   ├── model_info.py          # Metadata champion model
│   │   ├── predict.py             # Endpoint scoring utama
│   │   ├── classify.py            # Klasifikasi foto
│   │   ├── assess.py              # Analisis koordinat dan batch
│   │   ├── plant_advice.py        # Rekomendasi tanaman cepat
│   │   ├── plant_advice_llm.py    # Rekomendasi dengan LLM
│   │   ├── gee.py                 # Google Earth Engine endpoints
│   │   ├── external_data.py       # Public external data API
│   │   └── chatbot.py             # Chatbot lingkungan
│   ├── services/
│   │   ├── predictor.py           # Loader/predictor model tabular
│   │   ├── bootstrap.py           # Bootstrap model jika artifact belum ada
│   │   ├── classifier.py          # Vision classifier + fallback
│   │   ├── gee_service.py         # Earth Engine logic
│   │   ├── orchestrator.py        # LLM/template reasoning
│   │   ├── plant_advisor.py       # Pemilihan tanaman
│   │   ├── area_classifier.py     # Area type heuristic
│   │   ├── scoring_modifier.py    # Modifier berbasis kondisi area
│   │   ├── external_data_service.py
│   │   └── journal_context.py
│   ├── models/
│   │   ├── model.pkl              # Model scorer
│   │   ├── metadata.json          # Metadata model
│   │   └── leaderboard.json       # Perbandingan kandidat model
│   ├── schemas/
│   │   └── models.py              # Pydantic request/response
│   ├── config.py
│   └── main.py
├── data/
│   ├── bali_plants.json           # Katalog tanaman lokal
│   ├── bmkg_pm25_historical.csv   # Data historis PM2.5
│   └── station_ndvi.json          # Data NDVI stasiun/titik
├── training/
│   ├── data_pipeline.py           # Fetch BMKG + GEE + train
│   ├── fetch_bmkg_data.py
│   ├── fetch_gee_ndvi.py
│   ├── generate_data.py
│   ├── train.py
│   ├── train_champion.py
│   └── evaluate.py
├── service-account.json           # Kredensial GEE lokal, tidak di-commit
├── requirements.txt
└── README.md
```

## Model AI

### 1. Green Priority Scorer

Model utama saat ini:

```text
HistGradientBoostingRegressor
```

Fungsi:

- menerima fitur PM2.5, NDVI, waktu, jumlah reading, dan tipe area,
- menghasilkan skor 0-100,
- mengubah skor menjadi status `Rendah`, `Sedang`, atau `Tinggi`.

Fitur input model:

| Fitur | Makna |
|---|---|
| `pm25_avg` | Rata-rata PM2.5 |
| `pm25_max` | PM2.5 maksimum |
| `pm25_min` | PM2.5 minimum |
| `pm25_std` | Variasi PM2.5 |
| `ndvi_value` | Indeks vegetasi |
| `ndvi_trend` | Arah perubahan NDVI |
| `hour_of_day` | Jam pengukuran |
| `day_of_week` | Hari pengukuran |
| `reading_count_24h` | Jumlah reading 24 jam |
| `area_type_urban` | One-hot area kota |
| `area_type_pantai` | One-hot area pantai |
| `area_type_desa` | One-hot area desa |
| `area_type_hotel` | One-hot area hotel |
| `area_type_hutan` | One-hot area hutan |

Metrik model saat ini:

| Metric | Nilai |
|---|---|
| MAE | 2.421 |
| RMSE | 3.034 |
| R2 | 0.951 |
| Status accuracy | 0.978 |
| High-priority recall | 0.314 |

Kandidat model yang dibandingkan:

| Rank | Model | Catatan |
|---|---|---|
| 1 | `HistGradientBoostingRegressor` | Champion saat ini |
| 2 | `ExtraTreesRegressor` | Alternatif ensemble |
| 3 | `RandomForestRegressor` | Baseline ensemble |

Catatan: model dilatih/evaluasi pada synthetic bootstrap data dengan skema fitur yang siap menerima BMKG/GEE. Untuk penggunaan produksi, data sensor lapangan perlu terus dikumpulkan.

### 2. Vision Classifier

Vision dipakai saat user upload foto lokasi. Output:

- `area_type`: `kota`, `pantai`, `desa`, `hutan`, atau `unknown`,
- confidence,
- kondisi tanah,
- kondisi cahaya,
- kelembaban,
- tipe permukaan.

Provider yang didukung:

| Provider | Fungsi | Fallback |
|---|---|---|
| `resnet` | ResNet50 lokal jika weight tersedia | heuristic |
| `clip` | Zero-shot image classification via transformers | heuristic |
| `siglip` | Zero-shot alternative | heuristic |
| `qwen_vl` | Vision language model via Ollama-compatible API | heuristic |
| `heuristic` | Analisis warna dominan | selalu tersedia |

Fallback disediakan agar layanan tetap berjalan saat model vision besar belum tersedia.

### 3. LLM Orchestrator

Default:

```text
Qwen3.5-9B Q4_K_M via llama.cpp
```

Endpoint default:

```text
http://localhost:8080/v1/chat/completions
```

Tugas LLM:

- menjelaskan mengapa skor diberikan,
- memilih tanaman paling relevan dari kandidat,
- menulis saran aksi singkat,
- menyusun estimasi serapan CO2 dalam bahasa natural.

Jika LLM tidak tersedia, `orchestrator.py` memakai template fallback sehingga API tetap memberi output.

### 4. Google Earth Engine

Earth Engine memberi konteks satelit:

| Data | Dataset/Metode |
|---|---|
| NDVI titik | Sentinel-2 Harmonized |
| NDVI tile | MODIS MOD13Q1 |
| LST | MODIS MOD11A2 |
| NO2 | Sentinel-5P |
| Slope/elevation | SRTM |
| Surface water | JRC Global Surface Water |
| Night lights | VIIRS |
| Time machine forest/NO2 | Layer historis perubahan tutupan hutan dan NO2 |

Service account:

```text
pranataru-ai/service-account.json
```

Variabel:

```env
GOOGLE_APPLICATION_CREDENTIALS=./service-account.json
AI_GEE_PROJECT=pranataru
```

Jika GEE tidak tersedia, server tetap berjalan dengan fallback/cached context.

## Endpoint

Base URL:

```text
http://localhost:8000/api/v1
```

### Runtime dan Model

| Method | Endpoint | Fungsi |
|---|---|---|
| `GET` | `/health` | Status AI server, scorer, vision, LLM, GEE |
| `GET` | `/model/info` | Metadata champion model dan leaderboard |

### Scoring dan Analisis

| Method | Endpoint | Fungsi |
|---|---|---|
| `POST` | `/predict` | Pipeline scoring lengkap dari backend |
| `GET` | `/assess?lat=&lon=` | Analisis satu koordinat |
| `POST` | `/assess-batch` | Analisis banyak koordinat |
| `POST` | `/analyze_llm` | Streaming reasoning LLM |

### Vision dan Tanaman

| Method | Endpoint | Fungsi |
|---|---|---|
| `POST` | `/classify-image` | Klasifikasi foto base64 |
| `POST` | `/plant-advice` | Rekomendasi tanaman cepat |
| `POST` | `/plant-advice-llm` | Rekomendasi tanaman dengan LLM |

### Earth Engine

| Method | Endpoint | Fungsi |
|---|---|---|
| `GET` | `/gee/status` | Status koneksi GEE |
| `GET` | `/gee/ndvi?lat=&lon=` | NDVI satu titik |
| `GET` | `/gee/mapid` | Tile NDVI |
| `GET` | `/gee/mapid/lst` | Tile LST |
| `GET` | `/gee/mapid/no2` | Tile NO2 |
| `GET` | `/gee/mapid/priority_heatmap` | Tile prioritas gabungan |
| `GET` | `/gee/mapid/slope` | Tile slope/elevation |
| `GET` | `/gee/mapid/nightlights` | Tile night lights |
| `GET` | `/gee/mapid/water` | Tile water occurrence |
| `GET` | `/gee/time-machine/forest` | Layer historis forest |
| `GET` | `/gee/time-machine/no2` | Layer historis NO2 |

### External Data

| Method | Endpoint | Fungsi |
|---|---|---|
| `GET` | `/external/status` | Status provider eksternal |
| `GET` | `/external/weather/nasa-power` | Cuaca NASA POWER |
| `GET` | `/external/air-quality/open-meteo` | Kualitas udara Open-Meteo |
| `GET` | `/external/air-quality/openaq/locations` | Lokasi OpenAQ |
| `GET` | `/external/species/gbif/match` | Match spesies GBIF |
| `GET` | `/external/species/gbif/occurrences` | Occurrence GBIF |

## Contoh Request

### Health

```bash
curl http://localhost:8000/api/v1/health
```

### Predict

```bash
curl -X POST http://localhost:8000/api/v1/predict \
  -H "content-type: application/json" \
  -d '{
    "location_id": "sample-location",
    "features": {
      "pm25_avg": 72.5,
      "pm25_max": 92.0,
      "pm25_min": 51.0,
      "pm25_std": 8.1,
      "ndvi_value": 0.22,
      "ndvi_trend": -0.03,
      "hour_of_day": 14,
      "day_of_week": 3,
      "reading_count_24h": 16,
      "area_type_urban": 1,
      "area_type_pantai": 0,
      "area_type_desa": 0,
      "area_type_hotel": 0,
      "area_type_hutan": 0
    }
  }'
```

### Assess Koordinat

```bash
curl "http://localhost:8000/api/v1/assess?lat=-8.6705&lon=115.2126"
```

## Konfigurasi

File `.env` berada di `pranataru-ai/.env`.

| Variable | Default | Fungsi |
|---|---|---|
| `AI_HOST` | `0.0.0.0` | Host AI server |
| `AI_PORT` | `8000` | Port AI server |
| `AI_MODEL_PATH` | `app/models/model.pkl` | Path model scorer |
| `AI_LLM_PROVIDER` | `llama_cpp` | Provider LLM |
| `AI_LLM_API_URL` | `http://localhost:8080/v1/chat/completions` | Endpoint LLM |
| `AI_LLM_MODEL` | `qwen3.5-9b-q4_k_m` | Nama model LLM |
| `AI_VISION_PROVIDER` | `resnet` | Provider vision |
| `AI_VISION_MODEL` | `openai/clip-vit-base-patch32` | Nama model vision |
| `GOOGLE_APPLICATION_CREDENTIALS` | `./service-account.json` | Kredensial GEE |
| `AI_GEE_PROJECT` | kosong/`pranataru` | Project Google Cloud |

## Training dan Evaluasi

Pipeline training:

```bash
cd pranataru-ai
source myenv/bin/activate
python training/data_pipeline.py
```

Training champion manual:

```bash
python training/train_champion.py
```

Evaluasi:

```bash
python training/evaluate.py
```

Output training disimpan di:

```text
app/models/model.pkl
app/models/metadata.json
app/models/leaderboard.json
```

## Mekanisme Fallback

Jika komponen eksternal atau model berat tidak tersedia, layanan tetap beroperasi menggunakan fallback berikut:

| Komponen tidak tersedia | Perilaku |
|---|---|
| GEE offline/kredensial tidak valid | Memakai fallback/cached context |
| LLM lokal tidak aktif | Memakai template reasoning |
| Vision model besar tidak tersedia | Memakai heuristic RGB |
| Model scorer belum ada | Melakukan bootstrap artifact lokal |
| Data eksternal gagal diakses | Endpoint mengembalikan respons error terstruktur |

## Catatan Keamanan

- Jangan commit `service-account.json`.
- Jangan commit `.env`.
- Jika memakai API key eksternal seperti OpenAQ, simpan hanya di environment.
- Untuk deploy publik, letakkan AI server di jaringan privat dan akseskan melalui backend/reverse proxy.
