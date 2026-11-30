# PranaTaru Hardware Integration

PranaTaru siap menerima data sensor PM2.5 dari ESP32, Raspberry Pi, atau gateway lain lewat HTTP.

## Endpoint Sensor

`POST /api/v1/readings`

Header:

```http
x-api-key: pranataru-denpasar
content-type: application/json
```

Body:

```json
{
  "pm25": 42.7,
  "lat": -8.6705,
  "lon": 115.2126,
  "temperature": 29.4,
  "humidity": 76,
  "recorded_at": "2026-06-29T09:00:00.000Z"
}
```

`recorded_at` opsional. Kalau `recorded_at` kosong, backend memakai waktu server.

Payload production pilot dari PMS7003 boleh mengirim field tambahan. Field tambahan ini opsional dan backward-compatible:

```json
{
  "pm25": 42.7,
  "pm1": 20.1,
  "pm10": 64.2,
  "pm1_cf1": 19.8,
  "pm25_cf1": 41.9,
  "pm10_cf1": 63.8,
  "particles_03um": 6400,
  "particles_05um": 3100,
  "particles_10um": 1180,
  "particles_25um": 380,
  "particles_50um": 84,
  "particles_100um": 14,
  "lat": -8.6705,
  "lon": 115.2126,
  "gateway_version": "1.1.0-prod-pilot",
  "sensor_source": "pms7003",
  "quality_flag": "pilot",
  "recorded_at": "2026-06-29T09:00:00.000Z"
}
```

`quality_flag` sebaiknya `pilot` sampai sensor dikalibrasi terhadap alat referensi.

## Device Heartbeat

Gateway dapat mengirim heartbeat agar dashboard tahu status alat dan buffer offline:

`POST /api/v1/devices/heartbeat`

Header sama dengan endpoint sensor.

Body:

```json
{
  "gateway_version": "1.1.0-prod-pilot",
  "sensor_status": "ok",
  "backend_status": "ok",
  "buffer_count": 0,
  "uptime_seconds": 3600,
  "local_ip": "192.168.0.128",
  "label": "PranaTaru Mobile Unit",
  "reported_at": "2026-06-29T09:00:00.000Z",
  "metadata": {
    "mode": "sensor-only",
    "quality_flag": "pilot"
  }
}
```

## API Key Demo

Seed database saat ini menyediakan banyak device. Contoh yang enak untuk demo:

| Kota | API Key |
|---|---|
| Jakarta Pusat | `pranataru-jakarta-pusat` |
| Denpasar | `pranataru-denpasar` |
| Yogyakarta | `pranataru-yogyakarta` |
| Jayapura | `pranataru-jayapura` |

Status device bisa dicek lewat:

```bash
curl http://localhost:3000/api/v1/devices
```

Device dianggap online kalau punya reading dalam 10 menit terakhir.

## Kalibrasi Minimal

Mulai dari rumus sederhana di firmware/gateway:

```text
pm25_calibrated = pm25_raw * scale + offset
```

Rekomendasi awal:

- `scale = 1.0`
- `offset = 0.0`
- Simpan nilai raw di log lokal saat kalibrasi manual.
- Bandingkan sensor dengan referensi terdekat selama 24-48 jam sebelum mengklaim akurasi lapangan.

## Reliability

- Kirim reading tiap 30-60 detik untuk demo.
- Kalau internet/WiFi putus, buffer reading lokal dan retry. Gateway Python production pilot memakai SQLite lokal untuk outbox.
- Jangan kirim data terlalu cepat; backend punya rate limit per device.
- Untuk demo lomba, siapkan simulator `npm run demo:sensor` sebagai fallback kalau hardware bermasalah.

## Sample Clients

- ESP32 Arduino: `hardware/esp32_pm25_post/esp32_pm25_post.ino`
- Raspberry Pi/Python gateway: `hardware/raspi_pm25_sender.py`
