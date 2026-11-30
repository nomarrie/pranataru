# PranaTaru Frontend

Frontend PranaTaru adalah dashboard web untuk menampilkan hasil monitoring lingkungan, prioritas penghijauan, peta interaktif, rekomendasi tanaman, dan integrasi IoT. Modul ini adalah layar utama yang dilihat juri/user saat demo.

## Peran dalam Sistem

`pranataru-fe` berada di lapisan presentasi. Frontend tidak melakukan scoring utama sendiri; frontend membaca data dari backend dan AI server melalui proxy Vite:

```text
Browser
  │
  ├── /api/*      → Backend Express di port 3000
  ├── /socket.io  → Socket.IO backend
  ├── /ai-api/*   → AI FastAPI di port 8000
  ├── /jurnal/*   → PDF jurnal dari backend
  └── /images/*   → Gambar tanaman dari backend
```

## Teknologi

| Komponen | Teknologi |
|---|---|
| UI framework | React 19 |
| Build tool | Vite 6 |
| Styling | Tailwind CSS 4 |
| Icon | lucide-react |
| Peta | Mapbox GL, Leaflet, Cesium |
| Chart | Recharts |
| Realtime | socket.io-client |
| Markdown/chat response | react-markdown, remark-gfm |

## Cara Menjalankan

Cara paling mudah dari root project:

```bash
bash pranataru.sh
```

Menjalankan frontend saja:

```bash
cd pranataru-fe
npm install
npm run dev
```

Build production:

```bash
npm run build
```

Preview hasil build:

```bash
npm run preview
```

Default URL:

```text
http://localhost:5173
```

## Struktur Folder

```text
pranataru-fe/
├── src/
│   ├── App.jsx                    # Root UI dan routing internal sederhana
│   ├── api.js                     # Helper fetch ke backend/AI
│   ├── main.jsx                   # React mount + Socket.IO client
│   ├── index.css                  # Tailwind/global style
│   ├── assets/                    # Logo dan aset frontend
│   └── components/
│       ├── MapView.jsx            # Peta utama
│       ├── MapboxView.jsx         # Layer Mapbox
│       ├── CesiumView.jsx         # View geospasial/3D
│       ├── LocationList.jsx       # Daftar lokasi
│       ├── DetailPanel.jsx        # Detail skor, sensor, rekomendasi
│       ├── SummaryCards.jsx       # Ringkasan dashboard
│       ├── NdviChart.jsx          # Grafik NDVI
│       ├── AiEvidencePanel.jsx    # Bukti/provenance AI
│       ├── PlantAdvisorCard.jsx   # Rekomendasi tanaman
│       ├── KompasPage.jsx         # Kompas target prioritas
│       ├── KompasBottomSheet.jsx  # Detail mobile untuk kompas
│       ├── ChatbotPage.jsx        # Chatbot lingkungan
│       ├── IotPairingPage.jsx     # Pairing HP dan Raspberry Pi
│       ├── MapControls.jsx        # Kontrol layer/mode peta
│       ├── MapSearchBox.jsx       # Search lokasi
│       ├── Sidebar.jsx            # Navigasi utama
│       ├── TutorialModal.jsx      # Onboarding demo
│       └── ContextualHelp.jsx     # Bantuan per halaman
├── vite.config.js
├── package.json
└── README.md
```

## Halaman dan Workflow UI

### Dashboard Map

Halaman utama untuk juri:

1. Frontend mengambil list lokasi dari `GET /api/v1/locations`.
2. Frontend melakukan batch live assessment ke `/ai-api/v1/assess-batch`.
3. Marker peta menampilkan warna/status prioritas.
4. User klik marker untuk membuka `DetailPanel`.
5. Detail panel menampilkan skor, NDVI, rekomendasi, foto, dan bukti AI.

### Dashboard List

Mode list dipakai untuk membandingkan lokasi:

- nama/kota/provinsi,
- skor prioritas,
- status Rendah/Sedang/Tinggi,
- tipe area,
- data sensor terbaru.

### Detail Lokasi

Detail lokasi menggabungkan beberapa endpoint:

| Data | Endpoint |
|---|---|
| Detail lokasi | `GET /api/v1/locations/:id` |
| Riwayat NDVI | `GET /api/v1/locations/:id/ndvi-history` |
| Rekomendasi tanaman | `GET /api/v1/locations/:id/recommendation` |
| Estimasi CO2 | `GET /api/v1/locations/:id/co2-estimation` |
| Foto lokasi | `GET /api/v1/locations/:id/photos` |
| Upload foto | `POST /api/v1/locations/:id/photos` |
| Konteks eksternal | `GET /api/v1/external/context?location_id=...` |

### Upload Foto dan Vision AI

User dapat upload foto area. Backend meneruskan foto ke AI server untuk:

- deteksi tipe area,
- deteksi kondisi tanah,
- deteksi cahaya,
- deteksi kelembaban,
- deteksi tipe permukaan.

Hasilnya disimpan di tabel `photos` dan dapat mempengaruhi rekomendasi tanaman.

### Kompas

Kompas mencari target prioritas terdekat dari posisi user:

```http
GET /api/v1/compass/target?lat=<lat>&lon=<lon>
```

Frontend menggunakan heading/lokasi browser untuk membantu user menuju titik prioritas.

### Chatbot

Chatbot adalah antarmuka tanya jawab lingkungan. Frontend mengirim pertanyaan dan konteks ke AI server/backend, lalu menampilkan jawaban markdown.

### IoT Pairing

Halaman IoT Pairing dipakai untuk menghubungkan HP dengan Raspberry Pi gateway:

1. Raspberry Pi register dan menerima pairing code.
2. User memasukkan code di frontend.
3. Backend membuat session token.
4. Sensor/GPS/env dapat disinkronkan realtime via Socket.IO.

## Realtime Event

Frontend listen event Socket.IO:

| Event | Sumber | Efek di UI |
|---|---|---|
| `new_reading` | Backend setelah sensor mengirim data | Refresh lokasi dan summary |
| `score_updated` | Backend setelah AI scoring selesai | Tampilkan toast dan refresh data |

## Proxy Development

`vite.config.js` mengatur proxy:

| Path frontend | Target |
|---|---|
| `/api` | `http://localhost:3000` |
| `/socket.io` | `http://localhost:3000` |
| `/ai-api` | `http://localhost:8000` dengan rewrite ke `/api` |
| `/jurnal` | `http://localhost:3000` |
| `/images` | `http://localhost:3000` |

Untuk ngrok, host `*.ngrok-free.app` sudah diizinkan lewat `server.allowedHosts`.

## Environment

Saat ini frontend memakai proxy relatif, jadi tidak wajib `.env` khusus untuk development lokal. Jika deployment dipisah, konfigurasi base URL dapat ditambahkan di layer Vite/env.

## Peran Saat Demo Lomba

Urutan demo yang disarankan:

1. Buka Dashboard Map.
2. Tunjukkan marker prioritas dan heatmap/layer.
3. Klik lokasi dengan status tinggi/sedang.
4. Jelaskan detail skor: PM2.5, NDVI, reasoning, dan rekomendasi tanaman.
5. Upload foto area untuk memperlihatkan vision classifier.
6. Buka Ai Evidence Panel untuk menunjukkan transparansi sumber/model.
7. Buka Kompas untuk menunjukkan alur aksi lapangan.
8. Buka IoT Pairing jika hardware dibawa.

## Troubleshooting

| Masalah | Penyebab umum | Solusi |
|---|---|---|
| Dashboard kosong | Backend belum jalan | Jalankan `bash pranataru.sh` dari root |
| AI batch gagal | AI server belum siap | Cek `http://localhost:8000/api/v1/health` |
| Socket.IO tidak update | Backend mati/proxy salah | Cek backend port 3000 |
| Ngrok blocked host | Host belum diizinkan | `vite.config.js` sudah allow `.ngrok-free.app` |
| Upload foto gagal | Backend/AI timeout | Cek log `/tmp/pranataru-be.log` dan `/tmp/pranataru-ai.log` |

## Catatan Produksi

- Jangan taruh secret di frontend.
- Semua API sensitif tetap lewat backend.
- Untuk public deployment, pastikan CORS backend dan reverse proxy disesuaikan.
- Build saat ini dapat menghasilkan chunk besar karena Mapbox/Cesium; untuk produksi final bisa ditingkatkan dengan code splitting.
