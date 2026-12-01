# PranaTaru Backend Server

`pranataru-server` adalah backend utama PranaTaru. Modul ini menerima data sensor, menyimpan database, memanggil AI server, mengirim update realtime ke frontend, menyediakan API dashboard, dan menjadi penghubung antara hardware, frontend, dan AI.

## Peran dalam Sistem

```text
Frontend Dashboard  ◄──── REST + Socket.IO ────►  Backend Server
Hardware Gateway    ───── readings/heartbeat ──►  Backend Server
Backend Server      ───── internal REST ───────►  AI Server
Backend Server      ───── static files ────────►  images + jurnal PDFs
```

Backend adalah sumber data utama untuk frontend. AI server boleh offline sebagian karena backend tetap menyimpan reading dan dapat memakai fallback formula bila perlu.

## Teknologi

| Komponen | Teknologi |
|---|---|
| Runtime | Node.js ESM |
| HTTP server | Express |
| Realtime | Socket.IO |
| Database | SQLite via `sql.js` WASM |
| Validation | Zod |
| Security middleware | Helmet, CORS, API key auth |
| Scheduler | node-cron |
| Upload | Multer |

## Cara Menjalankan

Direkomendasikan dari root:

```bash
bash pranataru.sh
```

Menjalankan backend saja:

```bash
cd pranataru-server
cp .env.example .env
npm install
npm run setup
npm start
```

Reset seed data awal secara eksplisit:

```bash
npm run setup:fresh
```

Development:

```bash
npm run dev
```

Default URL:

```text
http://localhost:3000/api/v1
```

## Struktur Folder

```text
pranataru-server/
├── src/
│   ├── app.js                         # Express app dan route mount
│   ├── server.js                      # HTTP + Socket.IO bootstrap
│   ├── config/
│   │   └── index.js                   # Environment config
│   ├── controllers/                   # Handler HTTP
│   ├── routes/                        # Express routes
│   ├── services/                      # Business logic
│   │   ├── ingestionService.js        # Simpan reading sensor
│   │   ├── scoringService.js          # Trigger AI/formula scoring
│   │   ├── aiClient.js                # Client ke AI server
│   │   ├── aiFeatureBuilder.js        # Fitur untuk model AI
│   │   ├── locationService.js         # Query lokasi/detail
│   │   ├── recommendationService.js   # Rekomendasi tanaman dari DB/AI
│   │   ├── compassService.js          # Target prioritas terdekat
│   │   ├── iotService.js              # Pairing HP + gateway
│   │   ├── externalDataService.js     # Cache/proxy data eksternal
│   │   └── ...
│   ├── schemas/                       # Zod validation schema
│   ├── middleware/                    # Auth, rate limit, error handler
│   ├── events/                        # EventEmitter internal
│   ├── websocket/                     # Socket.IO setup/broadcast
│   ├── jobs/                          # Cron NDVI
│   └── database/
│       ├── connection.js              # sql.js DB wrapper
│       ├── migrate.js                 # Migration runner
│       ├── seed.js                    # Seed runner
│       ├── migrations/                # SQL migrations
│       └── seeds/                     # Sample data
├── data/
│   └── pranataru.db                  # Runtime SQLite DB
├── uploads/                           # Foto upload
├── scripts/
│   └── demo-sensor.js                 # Simulasi sensor
├── package.json
└── README.md
```

## Workflow Backend

### 1. Sensor Reading Masuk

Endpoint:

```http
POST /api/v1/readings
Header: x-api-key: <device-api-key>
```

Payload minimal:

```json
{
  "pm25": 42.7,
  "lat": -8.6705,
  "lon": 115.2126
}
```

Backend melakukan:

1. Validasi API key device.
2. Rate limit request.
3. Validasi body dengan Zod.
4. Cari/buat lokasi berdasarkan koordinat.
5. Simpan reading.
6. Emit event `reading:created`.
7. Broadcast Socket.IO `new_reading`.

### 2. Scoring Async

`events/subscribers.js` mendengar event `reading:created`, lalu:

1. `scoringService` mengambil data reading terbaru.
2. `aiFeatureBuilder` membangun fitur model.
3. Backend memanggil AI server `/api/v1/predict`.
4. Jika AI gagal, backend memakai fallback formula.
5. Hasil disimpan ke `scores`.
6. Backend broadcast `score_updated`.

### 3. Frontend Membaca Data

Frontend mengambil:

- lokasi dan skor dari `/locations`,
- detail lokasi dari `/locations/:id`,
- summary dari `/dashboard/summary`,
- target prioritas dari `/compass/target`,
- status AI dari `/ai/status`.

### 4. Foto dan Rekomendasi

Saat user upload foto:

1. Frontend mengirim file ke `/locations/:id/photos`.
2. Backend menyimpan file upload.
3. Backend mengirim base64 ke AI `/classify-image`.
4. Hasil vision disimpan di `photos`.
5. Tipe area/rekomendasi dapat diperbarui.

### 5. IoT Pairing

Backend mendukung pairing antara Raspberry Pi dan HP:

1. Gateway register dengan API key.
2. Backend membuat pairing code.
3. HP submit pairing code.
4. Backend membuat session token.
5. HP dan gateway bertukar sensor/GPS/env via REST dan Socket.IO.

## Database

DB default:

```text
pranataru-server/data/pranataru.db
```

Backend memakai `sql.js`, jadi SQLite berjalan lewat WASM dan tidak memerlukan native dependency. DB dibuat otomatis oleh migration.

### Tabel Utama

| Tabel | Fungsi |
|---|---|
| `_migrations` | Mencatat migration yang sudah diterapkan |
| `devices` | Device sensor dan API key |
| `locations` | Koordinat, tipe area, kota/provinsi |
| `readings` | Data PM dan telemetry hardware |
| `ndvi_logs` | Riwayat NDVI |
| `scores` | Green Priority Score dan provenance AI |
| `recommendations` | Rekomendasi tanaman per lokasi |
| `photos` | Foto dan hasil vision classifier |
| `external_observations` | Cache data eksternal |
| `device_heartbeats` | Status hardware gateway |

### Migration

```bash
npm run migrate
```

Migration penting:

| File | Isi |
|---|---|
| `001_initial_schema.sql` | Tabel dasar device, lokasi, reading, NDVI, score, recommendation |
| `002_ai_scoring.sql` | Kolom versi AI |
| `003_photos.sql` | Tabel foto |
| `004_location_metadata.sql` | Kota/provinsi |
| `005_ai_provenance_responsible_ai.sql` | Provenance AI dan invalidation reading |
| `006_external_observations.sql` | Cache data eksternal |
| `007_hardware_pms_heartbeat.sql` | Telemetry hardware dan heartbeat |
| `008_drop_alerts.sql` | Menghapus tabel alert lama yang sudah tidak dipakai |

### Seed

```bash
npm run seed
```

Seed akan mereset data awal database. Untuk startup normal, gunakan `bash pranataru.sh` karena script hanya menjalankan seed saat DB kosong.

## API Endpoints

Base URL:

```text
http://localhost:3000/api/v1
```

### Health

| Method | Endpoint | Fungsi |
|---|---|---|
| `GET` | `/health` | Health check backend |

### Readings

| Method | Endpoint | Auth | Fungsi |
|---|---|---|---|
| `POST` | `/readings` | `x-api-key` | Kirim reading sensor |
| `PATCH` | `/readings/:id/invalid` | - | Tandai reading tidak valid |

### Locations

| Method | Endpoint | Fungsi |
|---|---|---|
| `GET` | `/locations` | List lokasi dan skor terbaru |
| `GET` | `/locations/:id` | Detail lokasi |
| `GET` | `/locations/:id/ndvi-history` | Riwayat NDVI |
| `GET` | `/locations/:id/recommendation` | Rekomendasi tanaman |
| `GET` | `/locations/:id/co2-estimation` | Estimasi serapan CO2 |
| `POST` | `/locations/:id/classify` | Klasifikasi area dari data lokasi |
| `PATCH` | `/locations/:id/area-type` | Override tipe area |
| `POST` | `/locations/:id/photos` | Upload foto |
| `GET` | `/locations/:id/photos` | List foto lokasi |

### Dashboard, Export, Compass

| Method | Endpoint | Fungsi |
|---|---|---|
| `GET` | `/dashboard/summary` | Statistik dashboard |
| `GET` | `/export?format=csv` | Export CSV |
| `GET` | `/export?format=json` | Export JSON |
| `GET` | `/compass/target?lat=&lon=` | Target prioritas terdekat |

### AI Proxy/Status

| Method | Endpoint | Fungsi |
|---|---|---|
| `GET` | `/ai/status` | Status AI server dan model |
| `GET` | `/assess?lat=&lon=` | Proxy assessment koordinat ke AI |
| `POST` | `/plant-advice` | Rekomendasi tanaman via AI |
| `POST` | `/plant-advice/llm` | Rekomendasi tanaman dengan LLM |

### Devices dan IoT

| Method | Endpoint | Auth | Fungsi |
|---|---|---|---|
| `GET` | `/devices` | - | List device |
| `POST` | `/devices/heartbeat` | `x-api-key` | Heartbeat device |
| `POST` | `/iot/register` | `x-api-key` | Register gateway dan pairing code |
| `GET` | `/iot/pair/status` | - | Cek pairing code |
| `POST` | `/iot/pair` | - | Pair HP ke gateway |
| `DELETE` | `/iot/pair` | session token | Unpair |
| `POST` | `/iot/env` | session token | HP kirim GPS/env |
| `GET` | `/iot/mobile-env` | `x-api-key` | Gateway ambil GPS/env HP |
| `POST` | `/iot/sensor` | `x-api-key` | Gateway kirim sensor realtime |
| `GET` | `/iot/sensor` | session token | HP ambil sensor realtime |

### External Data

| Method | Endpoint | Fungsi |
|---|---|---|
| `GET` | `/external/status` | Status provider eksternal |
| `GET` | `/external/weather?lat=&lon=` | Cuaca/konteks weather |
| `GET` | `/external/air-quality?lat=&lon=` | Kualitas udara eksternal |
| `GET` | `/external/species/match?q=` | Match spesies |
| `GET` | `/external/context?location_id=` | Gabungan konteks eksternal lokasi |

## WebSocket Events

Backend menyediakan Socket.IO di path default `/socket.io`.

| Event | Arah | Fungsi |
|---|---|---|
| `new_reading` | Server ke frontend | Reading sensor baru masuk |
| `score_updated` | Server ke frontend | Scoring selesai |
| `iot:sensor` | Gateway/Server/HP | Update sensor realtime |
| `iot:env` | HP/Server/Gateway | Update GPS/env dari HP |
| `iot:paired` | Server ke client | Pairing berhasil |

## Formula Fallback Green Priority Score

Jika AI server tidak tersedia, backend masih dapat menghitung skor sederhana:

```text
pm25_norm = clamp(pm25_avg / 150, 0, 1)
ndvi_norm = clamp((ndvi + 1) / 2, 0, 1)
score = (0.6 * pm25_norm + 0.4 * (1 - ndvi_norm)) * 100
```

Status:

| Skor | Status |
|---|---|
| 0-40 | Rendah |
| 41-70 | Sedang |
| 71-100 | Tinggi |

## Static Files

Backend menyajikan file lokal:

| URL | Folder |
|---|---|
| `/jurnal/*` | `jurnal/` |
| `/images/tanaman/*` | `images/tanaman/` |

Ini dipakai frontend untuk menampilkan jurnal PDF dan gambar tanaman.

## Environment

File:

```text
pranataru-server/.env
```

Variabel penting:

| Variable | Default | Fungsi |
|---|---|---|
| `PORT` | `3000` | Port backend |
| `NODE_ENV` | `development` | Mode runtime |
| `DB_PATH` | `./data/pranataru.db` | Path DB |
| `CORS_ORIGIN` | `http://localhost:5173` | Origin frontend |
| `API_KEY_HEADER` | `x-api-key` | Header auth device |
| `NDVI_CRON_SCHEDULE` | `0 0 * * 0` | Jadwal cron NDVI |
| `COMPASS_MAX_RADIUS_KM` | `20` | Radius target kompas |
| `NOMINATIM_USER_AGENT` | `PranaTaruAI/1.0` | User agent reverse geocoding |
| `AI_SERVER_URL` | `http://localhost:8000` | URL AI server |
| `AI_TIMEOUT_MS` | `30000` | Timeout call AI |
| `AI_FALLBACK_ENABLED` | `true` | Izinkan fallback formula |
| `AI_GEE_PROJECT` | `pranataru` | Project GEE |

## Contoh Request

### Kirim Reading Sensor

```bash
curl -X POST http://localhost:3000/api/v1/readings \
  -H "content-type: application/json" \
  -H "x-api-key: pranataru-denpasar" \
  -d '{"pm25":42.7,"lat":-8.6705,"lon":115.2126}'
```

### Lihat Lokasi

```bash
curl http://localhost:3000/api/v1/locations
```

### Status AI dari Backend

```bash
curl http://localhost:3000/api/v1/ai/status
```

### Simulasi Sensor

```bash
node scripts/demo-sensor.js urban_spike --delay-ms=100
```

Scenario:

| Scenario | Fungsi |
|---|---|
| `urban_spike` | PM tinggi kota |
| `pantai_demo` | Area pantai |
| `desa_demo` | Area desa/agroforestry |
| `hotel_demo` | Simulasi override area hotel/resort |
| `hutan_demo` | Baseline hijau/hutan |

## Catatan Produksi

- `alerts` lama sudah dihapus karena tidak lagi digunakan oleh workflow UI/runtime.
- DB runtime tidak sebaiknya di-commit.
- Seed berisi data contoh untuk pengembangan, bukan data final produksi.
- API key device di seed hanya untuk testing.
- Untuk deploy publik, tempatkan backend di balik reverse proxy dan batasi CORS.
- Jangan expose AI server langsung ke publik jika tidak perlu; biarkan backend menjadi gateway.
