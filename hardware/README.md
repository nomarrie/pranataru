# PranaTaru Hardware Gateway

`hardware/` adalah modul sensor lapangan PranaTaru. Modul ini dirancang untuk Raspberry Pi 4 yang membaca sensor PM2.5, menampilkan data ke LCD TFT, menyimpan data lokal, lalu mengirim data ke backend PranaTaru.

Modul hardware bukan syarat wajib untuk menjalankan dashboard, tetapi menjadi pembuktian bahwa sistem dapat menerima data lapangan nyata.

## Peran dalam Sistem

```text
Sensor PMS7003 / Arduino
        │
        ▼
Raspberry Pi Gateway
        │
        ├── LCD TFT lokal
        ├── CSV + SQLite lokal
        ├── retry outbox saat offline
        └── POST /api/v1/readings ke backend
```

## Fitur Hardware

- Membaca PM1.0, PM2.5, PM10 dari PMS7003.
- Mode Arduino USB untuk soil moisture, BH1750/GY-302, dan BME280.
- LCD TFT ILI9341 multi-page.
- Buffer lokal CSV dan SQLite.
- Retry otomatis jika backend belum online.
- Heartbeat gateway ke backend.
- IoT pairing dengan HP/dashboard.
- Safe shutdown dari web setelah perangkat dipasangkan.
- Mode mock untuk demo tanpa sensor fisik.

## File Penting

```text
hardware/
├── pranataru_gateway.py                 # Gateway utama Raspberry Pi
├── main.cpp                              # Firmware Arduino soil/light/weather
├── config.example.env                    # Contoh config gateway
├── requirements.txt                      # Dependency Python gateway
├── install_pi.sh                         # Installer service Raspberry Pi
├── test_pms7003_parser.py                # Test parser PMS7003
├── test_arduino_parser.py                # Test parser Arduino JSON
├── RUNBOOK.md                            # Panduan operasional lapangan
├── systemd/
│   └── pranataru-gateway.service
├── sudoers/
│   └── pranataru-shutdown               # Izin terbatas untuk poweroff
├── data/
│   └── readings.csv                      # Data lokal demo/runtime
└── logs/
    └── gateway.log                       # Log runtime gateway
```

## Hardware yang Didukung

| Komponen | Fungsi |
|---|---|
| Raspberry Pi 4 | Gateway utama |
| PMS7003 | Sensor particulate matter PM1/PM2.5/PM10 |
| TFT ILI9341 SPI | LCD lokal |
| Arduino via USB | Pembaca sensor analog/I2C tambahan |
| Soil moisture sensor | Kelembaban tanah |
| BH1750 / GY-302 | Intensitas cahaya |
| BME280 | Suhu, humidity, tekanan |
| Saklar daya utama | Memutus baterai setelah safe shutdown selesai |
| Powerbank 5V 3A | Power portable |

## Wiring PMS7003 ke Raspberry Pi 4

| PMS7003 | Raspberry Pi |
|---|---|
| VCC | 5V |
| GND | GND |
| TX | pin 10 / GPIO15 / RXD0 |
| RX | pin 8 / GPIO14 / TXD0 |

Catatan:

- Pastikan UART hardware aktif.
- PMS7003 membutuhkan suplai stabil.
- `SET` dan `RESET` PMS7003 tidak dipakai.

## Wiring TFT ILI9341 SPI

| TFT | Raspberry Pi |
|---|---|
| VCC | 5V atau 3.3V sesuai modul |
| GND | GND |
| SCK / CLK | pin 23 / GPIO11 |
| MOSI / SDI | pin 19 / GPIO10 |
| MISO / SDO | pin 21 / GPIO9 |
| CS | pin 24 / GPIO8 |
| DC / RS | pin 18 / GPIO24 |
| RST / RESET | pin 22 / GPIO25 |
| LED / BL | 3.3V atau 5V sesuai modul |

Touchscreen dan microSD TFT tidak dipakai.

## Wiring Arduino Mode

Arduino membaca soil/light/weather, lalu mengirim serial line `JSON:{...}` ke Raspberry Pi.

| Komponen | Koneksi |
|---|---|
| Arduino USB | Raspberry Pi USB-A |
| Soil analog AO | Arduino A0 |
| Soil VCC/GND | Arduino 5V/GND atau sesuai modul |
| BH1750 VCC/GND | Arduino 3.3V atau 5V sesuai modul |
| BH1750 SDA | Arduino SDA |
| BH1750 SCL | Arduino SCL |
| BME280 VCC/GND | Arduino 3.3V atau sesuai modul |
| BME280 SDA | Arduino SDA |
| BME280 SCL | Arduino SCL |

Firmware:

```text
hardware/main.cpp
```

Payload Arduino yang dibaca gateway:

| Field | Makna |
|---|---|
| `soil_raw` | Nilai analog mentah |
| `soil_moisture_percent` | Persen kelembaban tanah |
| `soil_status` | Status tanah |
| `light_lux` | Intensitas cahaya |
| `temperature_c` | Suhu |
| `humidity_percent` | Kelembaban udara |
| `pressure_hpa` | Tekanan |

## Safe Shutdown

Setelah HP dipasangkan, gunakan tombol **Disconnect & Shutdown** pada panel IoT. Backend memvalidasi session, mengirim command berumur pendek, dan baru memutus pairing setelah Raspberry Pi mengirim ACK. Jika Pi tidak merespons, pairing dipertahankan dan shutdown dibatalkan.

Urutan shutdown:

1. Tekan **Disconnect & Shutdown** di web.
2. Konfirmasi shutdown dan tunggu pesan bahwa perintah diterima Pi.
3. Tunggu layar dan lampu ACT mati.
4. Matikan saklar utama baterai.

Urutan boot:

1. Nyalakan saklar utama baterai.
2. Tunggu gateway dan kode pairing muncul.

Jika web/backend tidak dapat dijangkau, masuk melalui SSH dan jalankan `sudo shutdown -h now`. Jangan memutus daya saat OS masih berjalan.

## Setup Raspberry Pi

Aktifkan SPI dan UART:

```bash
sudo raspi-config
```

Pilih:

- `Interface Options` → aktifkan SPI.
- Serial port hardware aktif.
- Login shell via serial pilih `No`.
- Serial hardware pilih `Yes`.

Install dependency:

```bash
python3 -m pip install -r hardware/requirements.txt --break-system-packages
```

Salin config:

```bash
cp hardware/config.example.env hardware/.env.local
```

Isi minimal:

```env
PRANATARU_API_BASE=http://IP-LAPTOP-ATAU-SERVER:3000/api/v1
PRANATARU_API_KEY=pranataru-denpasar
PRANATARU_LOCATION_LABEL=PranaTaru Mobile Unit
PRANATARU_LAT=-8.6705
PRANATARU_LON=115.2126
PRANATARU_READ_INTERVAL=1
PRANATARU_SEND_INTERVAL=30
PRANATARU_DB_PATH=hardware/data/gateway.db
PRANATARU_LOG_PATH=hardware/logs/gateway.log
```

Untuk Arduino mode:

```env
PRANATARU_SENSOR_MODE=arduino
PRANATARU_SERIAL_PORT=auto
PRANATARU_SERIAL_BAUDRATE=9600
PRANATARU_DISABLE_GPS_WEB=1
```

## Menjalankan Gateway

Demo tanpa sensor dan tanpa LCD:

```bash
python3 hardware/pranataru_gateway.py --mock --no-lcd
```

Raspberry Pi fisik PMS7003:

```bash
python3 hardware/pranataru_gateway.py --config hardware/.env.local
```

Raspberry Pi + Arduino USB:

```bash
python3 hardware/pranataru_gateway.py --config hardware/.env.local --sensor-mode arduino --serial-port auto
```

Serial auto mencoba:

```text
/dev/ttyACM0
/dev/ttyUSB0
/dev/ttyACM1
/dev/ttyUSB1
```

## Auto-start dengan systemd

Install service gateway:

```bash
bash hardware/install_pi.sh
sudo systemctl enable --now pranataru-gateway@$(whoami).service
```

Lihat log:

```bash
journalctl -u pranataru-gateway@$(whoami).service -f
```

Installer juga memasang aturan sudoers yang hanya mengizinkan service gateway menjalankan `/usr/sbin/shutdown -h now`. Gateway tetap berjalan sebagai user biasa.

## Data yang Dikirim ke Backend

Endpoint backend:

```http
POST /api/v1/readings
Header: x-api-key: <PRANATARU_API_KEY>
```

Payload utama:

| Field | Makna |
|---|---|
| `pm25` | PM2.5 utama untuk scoring |
| `lat` | Latitude |
| `lon` | Longitude |
| `recorded_at` | Waktu pengukuran |
| `pm1` | PM1.0 |
| `pm10` | PM10 |
| `particles_03um` sampai `particles_100um` | Hitungan partikel |
| `raw_payload_json` | Data mentah sensor |
| `gateway_version` | Versi gateway |
| `sensor_source` | `pms7003`, `arduino`, atau mock |
| `quality_flag` | Status kualitas data |

Mode Arduino secara default tidak mengirim soil/lux/weather ke `/readings` jika tidak ada PM2.5. Untuk demo scoring tetap bisa berjalan dengan fallback PM:

```env
PRANATARU_ARDUINO_BACKEND_PM25=12
```

Gunakan fallback ini hanya untuk demo, bukan klaim pengukuran PM lapangan.

## LCD Pages

LCD berganti halaman otomatis berdasarkan `PRANATARU_LCD_PAGE_SECONDS`.

| Page | Isi |
|---|---|
| `Air Live` | PM2.5 besar, status udara, PM1.0, PM10, waktu update |
| `Particles` | Partikel 0.3, 0.5, 1.0, 2.5, 5.0, 10 um |
| `Garden / Soil Light` | Soil moisture, raw A0, status tanah, lux |
| `Trend` | Grafik mini PM atau soil/lux/weather |
| `Priority` | PM, score, NDVI, area |
| `Sync` | Status backend, last sent, buffer offline |

Indikator header:

| Warna | Arti |
|---|---|
| Hijau | Sensor live |
| Kuning | Sensor live tetapi backend belum sinkron |
| Merah | Belum ada reading |

## Offline Buffer

Gateway menyimpan:

| File | Fungsi |
|---|---|
| `hardware/data/readings.csv` | Log CSV lokal |
| `hardware/data/gateway.db` | SQLite lokal untuk sample, retry outbox, event |
| `hardware/logs/gateway.log` | Log runtime |

Jika backend offline, gateway menahan data di outbox dan retry saat koneksi kembali.

## IoT Pairing Realtime

Pairing memakai REST dan Socket.IO:

1. Gateway register ke backend.
2. Backend memberi pairing code.
3. User membuka dashboard dan memasukkan code.
4. Backend menghubungkan HP dan gateway.
5. HP dapat mengirim GPS/env.
6. Gateway dapat mengirim sensor realtime.

Satu Raspberry Pi hanya punya satu HP controller aktif. Jika ingin ganti HP, lakukan unpair dari dashboard.

## Testing

Test parser PMS7003:

```bash
python3 hardware/test_pms7003_parser.py
```

Test parser Arduino:

```bash
python3 hardware/test_arduino_parser.py
```

Test backend dengan mode mock:

```bash
python3 hardware/pranataru_gateway.py --mock --no-lcd --config hardware/.env.local
```

## Alur Demo Lomba dengan Hardware

1. Jalankan backend/frontend/AI dari laptop:

```bash
bash pranataru.sh
```

2. Pastikan laptop dan Raspberry Pi satu jaringan.
3. Set `PRANATARU_API_BASE` ke IP laptop.
4. Jalankan gateway di Pi.
5. Buka dashboard.
6. Tunjukkan reading sensor masuk realtime.
7. Tunjukkan skor berubah setelah backend memanggil AI.
8. Buka IoT pairing untuk memperlihatkan integrasi HP-Pi.
9. Cabut jaringan sebentar untuk menunjukkan buffer/retry, jika aman untuk demo.

## Troubleshooting

| Masalah | Penyebab umum | Solusi |
|---|---|---|
| Tidak ada data PMS | UART belum aktif atau wiring TX/RX terbalik | Cek `raspi-config`, kabel TX/RX |
| LCD blank | SPI belum aktif atau pin salah | Aktifkan SPI dan cek wiring |
| Backend tidak menerima data | IP/API key salah | Cek `PRANATARU_API_BASE` dan `PRANATARU_API_KEY` |
| Serial Arduino tidak ditemukan | Port beda | Cek `/dev/ttyACM*` dan `/dev/ttyUSB*` |
| Tombol shutdown gagal | Pi/backend offline atau izin sudoers belum terpasang | Cek log gateway dan jalankan ulang `hardware/install_pi.sh` |
| SQLite corrupt | Power dicabut paksa | Gunakan safe shutdown |

## Catatan Produksi

- Gunakan powerbank 5V minimal 3A.
- Jangan cabut daya saat gateway menulis DB.
- Simpan API key di `.env.local`, bukan di source code.
- Kalibrasi sensor diperlukan jika dipakai untuk klaim pengukuran resmi.
- Gunakan casing/airflow yang baik agar pembacaan PM tidak terganggu panas perangkat.

Runbook operasional lebih detail ada di:

```text
hardware/RUNBOOK.md
```
