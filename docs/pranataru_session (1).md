# PranaTaru - Session Summary

## Gambaran Proyek

PranaTaru adalah alat monitoring lingkungan berbasis Raspberry Pi 4. Alat ini membaca kualitas udara dari sensor partikulat, menampilkan ringkasan kondisi udara di layar TFT, dan menggunakan lokasi dari GPS HP sebagai data posisi.

Tujuan utamanya adalah membuat perangkat portabel yang bisa menunjukkan:

- kualitas udara sekitar;
- nilai PM1.0, PM2.5, dan PM10;
- ringkasan status udara;
- lokasi pengukuran dari GPS HP;
- data log untuk analisis lanjutan.

## Komponen Yang Dipakai

| Komponen | Fungsi |
|---|---|
| Raspberry Pi 4 | Komputer utama untuk membaca sensor, menjalankan program, dan mengontrol display |
| PMS7003 | Sensor kualitas udara/partikel debu |
| TFT ILI9341 SPI | Layar untuk menampilkan dashboard PranaTaru |
| HP/Smartphone GPS | Sumber lokasi pengukuran |
| Kabel jumper | Koneksi antar modul |
| Power supply Raspberry Pi | Daya utama perangkat |

Komponen yang tidak dipakai pada setup final saat ini:

- modul GPS eksternal NEO-6M;
- touchscreen pada TFT;
- slot microSD pada modul TFT, jika ada.

## Koneksi Hardware

### PMS7003 ke Raspberry Pi 4

| PMS7003 | Raspberry Pi 4 |
|---|---|
| VCC | 5V |
| GND | GND |
| TX | pin 10 / GPIO15 / RXD0 |
| RX | pin 8 / GPIO14 / TXD0 |

PMS7003 dibaca melalui UART0:

```text
/dev/ttyAMA0
```

Pin PMS7003 yang boleh dikosongkan:

| Pin PMS7003 | Status | Catatan |
|---|---|---|
| SET | kosong | hanya untuk sleep/wake sensor |
| RESET | kosong | hanya untuk reset sensor lewat GPIO |
| NC | kosong | no connection |

### TFT ILI9341 ke Raspberry Pi 4

| TFT ILI9341 | Raspberry Pi 4 |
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

Display memakai SPI0 CE0.

Pin TFT/touch yang sengaja dikosongkan:

| Pin Modul TFT | Status | Catatan |
|---|---|---|
| T_CLK | kosong | pin touchscreen, tidak dipakai |
| T_CS | kosong | pin touchscreen, tidak dipakai |
| T_DIN | kosong | pin touchscreen, tidak dipakai |
| T_DO | kosong | pin touchscreen, tidak dipakai |
| T_IRQ | kosong | pin touchscreen interrupt, tidak dipakai |
| SD_CS | kosong | pin microSD, tidak dipakai |
| SD_MOSI | kosong | pin microSD, tidak dipakai |
| SD_MISO | kosong | pin microSD, tidak dipakai |
| SD_SCK | kosong | pin microSD, tidak dipakai |
| NC | kosong | no connection |

## Ringkasan Pin Final

Setup final tanpa GPS modul dan tanpa touchscreen:

| Fungsi | Raspberry Pi 4 |
|---|---|
| PMS7003 TXD | pin 10 / GPIO15 / RXD0 |
| PMS7003 RXD | pin 8 / GPIO14 / TXD0 |
| TFT SCK / CLK | pin 23 / GPIO11 / SCLK |
| TFT MOSI / SDI / DIN | pin 19 / GPIO10 / MOSI |
| TFT MISO / SDO | pin 21 / GPIO9 / MISO, boleh kosong kalau layar tetap normal |
| TFT CS | pin 24 / GPIO8 / CE0 |
| TFT DC / RS | pin 18 / GPIO24 |
| TFT RST / RESET | pin 22 / GPIO25 |
| TFT LED / BL | 3.3V atau 5V sesuai modul |
| Power modul | 5V atau 3.3V sesuai kebutuhan modul |
| Ground modul | GND Raspberry Pi |

Catatan penting:

- semua GND modul harus tersambung ke GND Raspberry Pi;
- jangan mengisi pin kosong tanpa kebutuhan jelas;
- touchscreen tidak dipakai karena test awal belum stabil;
- lokasi akan memakai GPS dari HP, bukan modul GPS eksternal.

## Software Yang Dipakai

Program utama berjalan di Raspberry Pi dengan Python.

Library utama:

```bash
pyserial
luma.lcd
pillow
```

Install:

```bash
pip install pyserial luma.lcd pillow --break-system-packages
```

Jalankan program:

```bash
python3 pranataru.py
```

## Tampilan Dashboard

Layar TFT menampilkan ringkasan seperti:

- nama sistem: PranaTaru;
- jam update;
- status kualitas udara;
- PM1.0;
- PM2.5;
- PM10;
- jumlah partikel;
- status lokasi dari GPS HP.

Kategori kualitas udara sementara memakai PM2.5:

| PM2.5 | Status |
|---:|---|
| 0-15 | Baik |
| 16-35 | Sedang |
| 36-55 | Tidak Sehat |
| >55 | Buruk |

## Status Saat Ini

Yang sudah berjalan:

- Raspberry Pi 4 aktif;
- PMS7003 terbaca;
- data PM2.5 muncul di terminal;
- TFT ILI9341 bisa dipakai untuk dashboard;
- UART0 untuk PMS7003 sudah berfungsi;
- sistem diarahkan untuk memakai GPS dari HP sebagai sumber lokasi.
- setup final tidak memakai touchscreen.

Yang perlu dilanjutkan:

- menentukan cara input lokasi dari HP;
- menghubungkan data GPS HP ke program;
- menampilkan latitude dan longitude dari HP di TFT;
- menyimpan data kualitas udara dan lokasi ke CSV;
- merapikan tampilan dashboard agar lebih mudah dibaca.

## Opsi GPS Dari HP

Ada beberapa cara untuk memakai GPS HP:

| Opsi | Cara Kerja | Catatan |
|---|---|---|
| Input manual | Latitude dan longitude diketik ke program | Paling mudah untuk demo awal |
| Web dashboard lokal | HP buka halaman web lalu kirim lokasi ke Raspberry Pi | Bagus untuk demo interaktif |
| Hotspot HP | Raspberry Pi dan HP satu jaringan, lokasi dikirim lewat browser | Cocok kalau tidak ada Wi-Fi |
| Aplikasi tambahan | HP mengirim GPS lewat app/server kecil | Lebih fleksibel, tapi setup lebih banyak |

Rekomendasi tahap berikutnya: buat web lokal sederhana di Raspberry Pi. HP membuka halaman itu, browser HP meminta izin lokasi, lalu mengirim koordinat ke Raspberry Pi.

## Target Versi Berikutnya

Versi berikutnya dari PranaTaru:

1. Raspberry Pi membaca PMS7003.
2. HP mengirim lokasi GPS ke Raspberry Pi.
3. Raspberry Pi menampilkan kualitas udara dan lokasi di TFT.
4. Data tersimpan otomatis ke CSV.
5. Output bisa dipakai untuk laporan, demo, atau dataset awal.

## Catatan Singkat

Untuk setup saat ini, fokus utama adalah membuat sistem stabil dengan:

- PMS7003 sebagai sensor udara;
- TFT sebagai tampilan lokal;
- GPS HP sebagai lokasi;
- Raspberry Pi 4 sebagai pusat sistem.
