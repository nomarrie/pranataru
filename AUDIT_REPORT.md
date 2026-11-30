# Laporan Audit Teknis & Analisis Bug Proyek
**Tanggal Audit:** 7 November 2026
**Cakupan Audit:** Seluruh Ekosistem Proyek PranaTaru (`pranataru-fe`, `pranataru-server`, `pranataru-ai`, `hardware`, dan skrip orkestrasi root `pranataru.py` / `pranataru.sh`)
**Skor Kesehatan Sistem:** 54 / 100

## 1. Ringkasan Eksekutif
Arsitektur sistem **PranaTaru** dirancang sebagai platform kecerdasan spasial dan IoT terdistribusi dengan empat komponen utama: aplikasi frontend berbasis React + Vite + Leaflet/Cesium (`pranataru-fe`), backend REST & WebSocket server berbasis Express + `sql.js` (`pranataru-server`), layanan analitik AI/ML & penginderaan jauh Google Earth Engine berbasis FastAPI + PyTorch/CLIP + Random Forest (`pranataru-ai`), serta daemon perangkat keras tepi (*edge gateway*) berbasis Python untuk Raspberry Pi & sensor kualitas udara/mikroklimat (`hardware`). Secara konseptual, pemisahan domain dan mekanisme *graceful degradation* (seperti fallback dari LLM ke template dan penyimpanan lokal SQLite pada gateway) sudah menunjukkan fondasi desain yang baik.

Namun, hasil audit menyeluruh dari ujung ke ujung (*end-to-end*) mengungkap adanya **ketidaksinkronan kontrak data antar-layanan (schema drift)**, **fitur-fitur utama yang terputus di lapisan UI maupun sistem operasi (dead/broken features)**, **celah keamanan kritis pada autentikasi perangkat IoT**, serta **cacat manajemen siklus hidup proses asynchronous dan basis data**. Pola kelemahan utama meliputi:
1. Perubahan skema respons API AI dan penyimpanan sesi `localStorage` yang tidak diikuti oleh pembaruan pada komponen UI konsumen (`PlantAdvisorCard.jsx`, `ChatbotPage.jsx`, `DetailPanel.jsx`).
2. Penggunaan SQLite in-memory (`sql.js`) dengan mekanisme ekspor berkala (`sqlDb.export()`) yang secara diam-diam mematikan `PRAGMA foreign_keys = ON` setiap 5 detik dan menulis ke disk secara non-atomik.
3. Pemblokiran *event loop* utama (`asyncio` di FastAPI dan badai re-render/request di React) akibat eksekusi sinkron model ML berat dan ketergantungan `useEffect` pada sensor orientasi kompas berfrekuensi tinggi.
4. Kebocoran kredensial rahasia (`api_key` seluruh perangkat IoT) secara *plaintext* pada endpoint publik tanpa autentikasi.

Risiko terbesar jika tidak segera diperbaiki adalah **crash aplikasi di sisi pengguna saat membuka detail tanaman atau memanggil API prediksi**, **pengambilalihan perangkat IoT (device spoofing) akibat bocornya API key**, **kerusakan integritas data (data corruption) pada database SQLite saat proses restart/crash**, serta **ban IP/kuota API akibat badai ribuan request per menit dari halaman Kompas**.

| Tingkat Keparahan (Severity) | Jumlah Temuan | Fokus Area Utama |
| :--- | :---: | :--- |
| 🔴 Critical (Sistem lumpuh / Kebocoran data / Fitur utama mati) | 6 | Integritas DB `sql.js`, Crash UI `PlantAdvisorCard`, Crash Endpoint `/api/v1/predict`, Kebocoran Secret `api_key` IoT, Request Storm `KompasPage` |
| 🟠 High (Fitur gagal pada kondisi tertentu / Bug logika mayor) | 9 | Dead UI `DetailPanel`, Kegagalan Test Suite & Timer Leak `iotService`, Blocking Asyncio FastAPI, Infinite Loading SSE, Sudoers Shutdown Pi, GEE Asset/Fallback |
| 🟡 Medium (Edge case tidak tertangani / Degradasi performa) | 6 | Filter Data Invalid di IDW, Cache Stale Rekomendasi, Upload File Tanpa Validasi Magic Bytes, Unhandled Promise Event Bus, Argparse Gateway |
| 🔵 Low (Code smell / Dead code / Inkonsistensi minor) | 3 | Dead State & Komponen Tidak Terpakai di UI, Tutorial Modal Tanpa Persistensi, Potensi CSV Formula Injection pada Ekspor Data |

---

## 2. Daftar Fitur Tidak Berfungsi / Belum Utuh (Broken & Incomplete Features)
*(Bagian khusus untuk fitur yang tampak ada di permukaan namun gagal berjalan secara fungsional)*

### [BF-01] Crash Fatal Saat Membuka Modal Detail Tanaman di `PlantAdvisorCard`
- **Status:** Mati Total (Runtime Crash / Blank Screen)
- **Lokasi Kode:** `pranataru-fe/src/components/PlantAdvisorCard.jsx` (Baris 2, 169–275, 452–455; Komponen: `PlantAdvisorCard`)
- **Analisis Kegagalan:**
  Setiap kartu rekomendasi tanaman memiliki handler `onClick={() => setSelectedPlant(plant)}` (baris 454) dan petunjuk visual `"Klik untuk detail & jurnal →"` (baris 572). Namun ketika pengguna mengklik kartu tanaman mana pun, aplikasi React langsung mengalami *unhandled runtime crash* (`ReferenceError`) karena tiga penyebab sekaligus:
  1. Pada baris 243, modal memanggil fungsi `getSourcesForPlant(selectedPlant.nama)`, namun fungsi `getSourcesForPlant` **tidak pernah didefinisikan atau di-import** di mana pun dalam proyek.
  2. Pada baris 236, modal merender komponen ikon `<Lightbulb size={14} />`, namun `Lightbulb` **tidak di-import** dari `'lucide-react'` pada baris 2.
  3. Modal membaca properti skema lama yang sudah tidak dikirim oleh endpoint `/api/v1/plant-advice/llm` (`pranataru-ai/app/services/plant_advisor.py` baris 152–164 & `confidence_scorer.py` baris 317–324):
     - `(selectedPlant.match_score * 100).toFixed(0)%` (baris 213) menghasilkan `"NaN%"` karena field dari backend adalah `confidence_pct` / `confidence_score`.
     - `selectedPlant.spaceM2` (baris 217) menghasilkan `"undefined m²"`.
     - `selectedPlant.co2PerYear` (baris 221) menghasilkan `"undefined kg"` karena field dari backend adalah `co2KgPerTahun`.
     - `selectedPlant.manfaat` (baris 226) dan `selectedPlant.tips` (baris 234) tidak pernah tampil karena backend mengirimkan `alasan` dan `lingkungan_sesuai`.
- **Rekomendasi Penyelesaian:**
```jsx
// pranataru-fe/src/components/PlantAdvisorCard.jsx
// 1. Tambahkan Lightbulb pada import lucide-react (Baris 2):
import { Leaf, X, Scan, Camera, BookOpen, ExternalLink, MapPin, Sun, Droplets, Mountain, Lightbulb } from 'lucide-react';

// 2. Tambahkan helper getSourcesForPlant setelah getPdfUrl (sekitar Baris 164):
  const getSourcesForPlant = (plant) => {
    if (!plant) return [];
    const matched = (result?.journal_sources || []).filter(
      (src) => Array.isArray(src.plants_matched) && src.plants_matched.includes(plant.nama)
    );
    if (matched.length > 0) return matched;
    if (plant.pdf) {
      return [{ jurnal: plant.jurnal || plant.pdf, pdf: plant.pdf }];
    }
    return [];
  };

// 3. Perbaiki isi Modal Body (Baris 209-271) agar sinkron dengan skema API:
              {/* Stats */}
              <div className="grid grid-cols-3 gap-2 mb-5">
                <div className="bg-panel rounded-lg p-2.5 text-center border border-line-alt">
                  <div className="text-[10px] text-fg-3 mb-0.5">Kecocokan</div>
                  <div className="text-sm font-black text-accent-fg">
                    {selectedPlant.confidence_pct != null
                      ? `${selectedPlant.confidence_pct}%`
                      : selectedPlant.match_score != null
                        ? `${(selectedPlant.match_score * 100).toFixed(0)}%`
                        : '-'}
                  </div>
                </div>
                <div className="bg-panel rounded-lg p-2.5 text-center border border-line-alt">
                  <div className="text-[10px] text-fg-3 mb-0.5">Peringkat</div>
                  <div className="text-xs font-semibold text-fg-1">
                    {selectedPlant.rank ? `#${selectedPlant.rank}` : (selectedPlant.spaceM2 ? `${selectedPlant.spaceM2} m²` : '-')}
                  </div>
                </div>
                <div className="bg-panel rounded-lg p-2.5 text-center border border-line-alt">
                  <div className="text-[10px] text-fg-3 mb-0.5">CO₂/thn</div>
                  <div className="text-xs font-semibold text-fg-1">
                    {selectedPlant.co2KgPerTahun ?? selectedPlant.co2PerYear ?? 0} kg
                  </div>
                </div>
              </div>

              {/* Alasan / Manfaat */}
              {(selectedPlant.alasan || selectedPlant.manfaat) && (
                <div className="mb-4">
                  <div className="text-[10px] font-semibold text-fg-3 uppercase tracking-wider mb-2">
                    {selectedPlant.alasan ? 'Alasan Rekomendasi AI' : 'Manfaat'}
                  </div>
                  <p className="text-[12px] text-fg-2 leading-relaxed">
                    {formatStaticText(selectedPlant.alasan || selectedPlant.manfaat)}
                  </p>
                </div>
              )}

              {/* Lingkungan Sesuai / Tips */}
              {(selectedPlant.lingkungan_sesuai || selectedPlant.tips) && (
                <div className="bg-panel text-fg-2 text-[11px] p-3 rounded-lg font-medium flex items-start gap-2 border border-line-alt mb-5">
                  <Lightbulb size={14} className="shrink-0 mt-0.5 text-orange-fg" />
                  <span className="leading-relaxed">{selectedPlant.lingkungan_sesuai || selectedPlant.tips}</span>
                </div>
              )}

              {/* Journal Sources */}
              {(() => {
                const plantSources = getSourcesForPlant(selectedPlant);
                if (plantSources.length === 0) return null;
                return (
                  <div>
                    <div className="flex items-center gap-2 text-[10px] font-semibold text-fg-3 uppercase tracking-wider mb-3">
                      <BookOpen size={12} />
                      Referensi Jurnal Ilmiah
                    </div>
                    <div className="flex flex-col gap-2">
                      {plantSources.map((src, i) => (
                        <a
                          key={i}
                          href={getPdfUrl(src.pdf)}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="flex items-center justify-between gap-3 bg-panel hover:bg-elevated-alt border border-line-alt hover:border-accent rounded-lg px-3 py-2.5 transition-all duration-200 group"
                          onClick={e => e.stopPropagation()}
                        >
                          <div className="flex items-start gap-2 min-w-0">
                            <BookOpen size={13} className="text-accent-fg shrink-0 mt-0.5" />
                            <span className="text-[11px] text-fg-2 leading-snug group-hover:text-fg transition-colors">{src.jurnal}</span>
                          </div>
                          <ExternalLink size={12} className="text-fg-3 group-hover:text-accent-fg shrink-0 transition-colors" />
                        </a>
                      ))}
                    </div>
                  </div>
                );
              })()}
```

---

### [BF-02] Seluruh Fitur `DetailPanel` (beserta `AiEvidencePanel`, `NdviChart`, Override Area, Invalidasi Sensor, & Upload Foto) Tidak Dapat Diakses
- **Status:** Mati Total (Dead UI / Unreachable Component Tree)
- **Lokasi Kode:** `pranataru-fe/src/App.jsx` (Baris 84, 141–167) & `pranataru-fe/src/components/MapView.jsx` (Baris 104, 418–429)
- **Analisis Kegagalan:**
  Di `App.jsx` baris 163–167, komponen `<DetailPanel>` hanya dirender apabila variabel `selected` (`locations.find(l => l.id === selectedId)`) bernilai *truthy*. Namun:
  1. Di `MapView.jsx`, prop `onSelect` diterima pada baris 104 (`export default function MapView({ locations, selectedId, onSelect, autoAssessTarget })`), tetapi **tidak pernah dipanggil satu kali pun** di seluruh kode `MapView.jsx` (marker klik di baris 418–429 hanya memanggil `runFullAssess`).
  2. Di `App.jsx` baris 152–159, handler `onSelect` pada `<LocationList>` justru secara eksplisit memanggil `setSelectedId(null)`.
  Akibatnya, state `selectedId` **selalu bernilai `null`** sepanjang siklus hidup aplikasi. Seluruh fitur yang dibangun di dalam `DetailPanel.jsx` (dan sub-komponennya `AiEvidencePanel.jsx` serta `NdviChart.jsx`) mati total dan tidak pernah bisa diakses pengguna, termasuk:
  - Grafik tren NDVI (`NdviChart`) & tombol *"Fetch NDVI Terbaru dari Sentinel-2"* (`fetchLocationNdvi`)
  - Override manual tipe area (`overrideAreaType`)
  - Upload & klasifikasi foto lokasi (`uploadLocationPhoto`)
  - Riwayat bacaan sensor & tombol invalidasi bacaan (`invalidateReading`)
  - Panel bukti keputusan AI (`AiEvidencePanel`)
- **Rekomendasi Penyelesaian:**
```jsx
// 1. pranataru-fe/src/App.jsx (Baris 149-160):
// Pertahankan selectedId saat pengguna memilih lokasi dari LocationList agar DetailPanel terbuka:
              <LocationList
                locations={locations}
                selectedId={selectedId}
                onSelect={(id) => {
                  const loc = locations.find(l => l.id === id);
                  setSelectedId(id);
                  if (loc && loc.lat && loc.lon) {
                    setAutoAssessTarget({ lat: loc.lat, lng: loc.lon, timestamp: Date.now() });
                    setView('map');
                  }
                }}
              />

// 2. pranataru-fe/src/components/MapView.jsx (Baris 418-429):
// Panggil onSelect?.(loc.id) saat marker lokasi diklik:
      marker.on('click', (e) => {
        L.DomEvent.stopPropagation(e);
        onSelect?.(loc.id);
        const cLat = parseFloat(loc.lat);
        const cLng = parseFloat(loc.lon);
        map.flyTo([cLat, cLng], Math.max(map.getZoom(), 15), { duration: 0.8 });
        runFullAssess(cLat, cLng, {
          name: loc.kota,
          subtitle: loc.provinsi ? `${loc.kota}, ${loc.provinsi}` : `${cLat.toFixed(5)}, ${cLng.toFixed(5)}`,
          zoom: 15,
        });
      });
```

---

### [BF-03] Integrasi Konteks Sensor IoT Real-Time pada Chatbot (`Tara`) Gagal Total
- **Status:** Gagal Integrasi
- **Lokasi Kode:** `pranataru-fe/src/components/ChatbotPage.jsx` (Baris 68–83; Fungsi: `handleSend`)
- **Analisis Kegagalan:**
  `ChatbotPage.jsx` dirancang untuk menyuntikkan konteks data sensor IoT real-time ke dalam prompt pengguna apabila perangkat telah di-pairing. Namun fitur ini tidak pernah bekerja karena 3 kesalahan beruntun:
  1. **Salah Kunci `localStorage`:** Baris 71 membaca `localStorage.getItem('iot_session')`, padahal `KompasPage.jsx` (baris 195, 204) dan `IotPairingPage.jsx` (baris 98) menyimpan sesi di bawah kunci `'pranataru_iot_session'`.
  2. **Salah Format Header Token:** Nilai yang tersimpan di `'pranataru_iot_session'` adalah string JSON (`{"sessionToken":"tok_...","deviceId":"...","pairedAt":...}`), bukan token mentah. Mengirim string JSON utuh sebagai header `X-Session-Token` akan ditolak dengan HTTP `401 SESSION_EXPIRED` oleh `iotService.getSession(token)`.
  3. **Pengabaian Sensor Mode Arduino (Mikroklimat):** Baris 77 mengecek `if (json.data.pm2_5 != null)`. Jika perangkat menggunakan mode sensor Arduino (`temperature_c`, `humidity_pct`, `soil_moisture_pct`, `light_lux`) tanpa sensor PM2.5 (`pm2_5: null`), konteks sensor diabaikan sepenuhnya.
- **Rekomendasi Penyelesaian:**
```jsx
// pranataru-fe/src/components/ChatbotPage.jsx (Baris 68-83)
    // Fetch IoT sensor data if paired
    let iotContext = '';
    try {
      const rawSession = localStorage.getItem('pranataru_iot_session');
      const parsedSession = rawSession ? JSON.parse(rawSession) : null;
      const token = parsedSession?.sessionToken || rawSession;
      if (token) {
        const res = await fetch('/api/v1/iot/sensor', {
          headers: { 'X-Session-Token': token }
        });
        const json = await res.json();
        if (json.success && json.data) {
          const d = json.data;
          const metrics = [];
          if (d.pm1_0 != null) metrics.push(`PM1.0=${d.pm1_0}µg/m³`);
          if (d.pm2_5 != null) metrics.push(`PM2.5=${d.pm2_5}µg/m³`);
          if (d.pm10 != null) metrics.push(`PM10=${d.pm10}µg/m³`);
          if (d.temperature_c != null) metrics.push(`Suhu=${d.temperature_c}°C`);
          if (d.humidity_pct != null) metrics.push(`Kelembapan Udara=${d.humidity_pct}%`);
          if (d.soil_moisture_pct != null) metrics.push(`Kelembapan Tanah=${d.soil_moisture_pct}% (${d.soil_status || '-'})`);
          if (d.light_lux != null) metrics.push(`Cahaya=${d.light_lux} lux (${d.light_status || '-'})`);
          if (metrics.length > 0) {
            iotContext = `[Context Data IoT Hardware Lokal Real-Time: ${metrics.join(', ')}, Status: ${d.status || 'Aktif'}. Gunakan data ini untuk menjawab pertanyaan relevan.]\n\n`;
          }
        }
      }
    } catch (e) {
      // ignore if fail
    }
```

---

### [BF-04] Fitur Remote Shutdown Raspberry Pi Selalu Gagal Akibat `install_pi.sh` Tidak Menginstal Sudoers & Hardcode Path di Systemd
- **Status:** Mati Total pada Instalasi Standar
- **Lokasi Kode:** `hardware/install_pi.sh` (Baris 1–25), `hardware/sudoers/pranataru-shutdown` (Baris 1–2), `hardware/systemd/pranataru-gateway.service` (Baris 9–12), & `hardware/pranataru_gateway.py` (Baris 1789–1799, 1870–1884)
- **Analisis Kegagalan:**
  Pada `pranataru_gateway.py`, fungsi `execute_system_shutdown()` (baris 1870) mewajibkan `system_shutdown_ready()` bernilai `True`, yaitu mengecek apakah file `/etc/sudoers.d/pranataru-shutdown` ada di sistem (baris 1791–1795).
  Meskipun file template `hardware/sudoers/pranataru-shutdown` menyatakan `# Replaced with the installation user by hardware/install_pi.sh`, skrip `hardware/install_pi.sh` **sama sekali tidak memiliki perintah untuk menyalin atau mengganti `__PRANATARU_USER__`** ke `/etc/sudoers.d/pranataru-shutdown`. Selain itu, `hardware/systemd/pranataru-gateway.service` melakukan hardcode `User=pi` dan `/home/pi/pranataru/hardware` yang gagal jika diinstal oleh pengguna selain `pi` atau di direktori berbeda.
- **Rekomendasi Penyelesaian:**
```bash
#!/usr/bin/env bash
# hardware/install_pi.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_USER="${SUDO_USER:-$(whoami)}"

sudo apt update
sudo apt install -y python3-venv python3-pip gpiod libgpiod2

cd "$SCRIPT_DIR"
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

if [ ! -f "$SCRIPT_DIR/config.env" ]; then
  cp "$SCRIPT_DIR/config.env.example" "$SCRIPT_DIR/config.env"
fi

# Pasang aturan sudoers untuk fitur remote shutdown
SUDOERS_TMP="$(mktemp)"
sed "s/__PRANATARU_USER__/${INSTALL_USER}/g" "$SCRIPT_DIR/sudoers/pranataru-shutdown" > "$SUDOERS_TMP"
chmod 0440 "$SUDOERS_TMP"
sudo visudo -cf "$SUDOERS_TMP"
sudo mv "$SUDOERS_TMP" /etc/sudoers.d/pranataru-shutdown
sudo chown root:root /etc/sudoers.d/pranataru-shutdown

# Sesuaikan user dan path pada unit systemd sebelum instalasi
SERVICE_TMP="$(mktemp)"
sed -e "s|^User=.*|User=${INSTALL_USER}|" \
    -e "s|/home/pi/pranataru/hardware|${SCRIPT_DIR}|g" \
    "$SCRIPT_DIR/systemd/pranataru-gateway.service" > "$SERVICE_TMP"
sudo mv "$SERVICE_TMP" /etc/systemd/system/pranataru-gateway.service
sudo chmod 0644 /etc/systemd/system/pranataru-gateway.service

sudo usermod -a -G dialout,gpio "$INSTALL_USER"
sudo systemctl daemon-reload
sudo systemctl enable pranataru-gateway.service

echo "Install complete. Edit $SCRIPT_DIR/config.env, reboot if serial permissions were just added, then start the service."
```

---

### [BF-05] Klasifikasi Gambar ResNet50 Gagal Muat Akibat Hardcoded Path Mesin Developer Lain (`/home/lero/...`) & `torchvision` Absen
- **Status:** Mati Total (Selalu Jatuh ke Fallback Heuristic)
- **Lokasi Kode:** `pranataru-ai/app/config.py` (Baris 41), `pranataru-ai/app/services/classifier.py` (Baris 133–157, 479–488), & `pranataru-ai/requirements.txt`
- **Analisis Kegagalan:**
  Konfigurasi default `vision_provider` di `app/config.py` baris 41 adalah `"resnet"`. Namun saat `_load_resnet_classifier()` dipanggil di `classifier.py` baris 133–157:
  1. Baris 139 melakukan hardcode path absolut milik komputer developer lama: `model_path = "/home/lero/Downloads/kompas-main/pranataru-ai/resnet-no-pretrained.pth"`.
  2. Baris 136 mengimpor `from torchvision import models, transforms`, padahal `torchvision` **tidak terdaftar** di `pranataru-ai/requirements.txt`.
  3. Fungsi `get_status()` (baris 479–488) melaporkan `"source": "resnet"` hanya berdasarkan string `settings.vision_provider == "resnet"`, meskipun pemuatan ResNet gagal dan sistem sebenarnya menggunakan `heuristic`.
- **Rekomendasi Penyelesaian:**
```python
# pranataru-ai/app/services/classifier.py (Baris 133-160 & 479-488)
from pathlib import Path

def _load_resnet_classifier():
    """Load custom ResNet50 model for land cover classification."""
    global _resnet_model, _resnet_transform
    try:
        import torch
        from torchvision import models, transforms

        base_dir = Path(__file__).resolve().parents[2]
        model_path = Path(getattr(settings, "resnet_model_path", "") or (base_dir / "resnet-no-pretrained.pth"))
        if not model_path.is_file():
            logger.warning(f"ResNet50 checkpoint not found at {model_path}, falling back to CLIP/heuristic")
            return False

        logger.info(f"Loading ResNet50 model from {model_path}...")
        model = models.resnet50(weights=None)
        model.fc = torch.nn.Linear(model.fc.in_features, len(EURO_SAT_CLASSES))
        model.load_state_dict(torch.load(str(model_path), map_location="cpu", weights_only=True))
        model.eval()
        _resnet_model = model

        _resnet_transform = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ])
        logger.info("ResNet50 model loaded successfully ✓")
        return True
    except Exception as e:
        logger.warning(f"Failed to load ResNet50 model: {e}")
        return False

def get_status() -> dict:
    """Return actual active classifier status."""
    if _resnet_model is not None:
        source = "resnet"
    elif _clip_model is not None:
        source = "clip"
    else:
        source = "heuristic"
    return {
        "model_loaded": _clip_model is not None or _resnet_model is not None,
        "model_name": settings.clip_model_name if source == "clip" else source,
        "configured_provider": settings.vision_provider,
        "source": source,
    }
```

---

### [BF-06] Analisis Foto di `ChatbotPage` Ditolak oleh Filter Keyword & Tombol "Tanyakan Ulang" (`RefreshCw`) Kehilangan Gambar
- **Status:** Berfungsi Sebagian (Gagal pada Skenario Utama Upload Gambar)
- **Lokasi Kode:** `pranataru-ai/app/api/chatbot.py` (Baris 145–151; Fungsi: `chatbot_endpoint`) & `pranataru-fe/src/components/ChatbotPage.jsx` (Baris 53–66, 359–370; Fungsi: `handleSend`)
- **Analisis Kegagalan:**
  1. Di `pranataru-ai/app/api/chatbot.py` baris 145–151, endpoint mengecek `if not _is_environment_question(latest_user_text):` **sebelum** memeriksa apakah pengguna menyertakan foto (`latest_user_image`). Jika pengguna mengunggah foto lahan/daun lalu mengetik `"Apa ini?"`, `"Tolong analisis"`, atau hanya mengirim foto tanpa teks (`""`), `_is_environment_question` mengembalikan `False` dan chatbot langsung menolak menjawab meskipun pengguna mengirim gambar lingkungan.
  2. Di `pranataru-fe/src/components/ChatbotPage.jsx` baris 361–367, tombol **"Tanyakan Ulang"** (`RefreshCw`) memanggil `handleSend(lastUserMsg.content)` tanpa meneruskan `lastUserMsg.image_base64`, sehingga saat retry dilakukan, gambar yang sebelumnya diunggah hilang sepenuhnya.
- **Rekomendasi Penyelesaian:**
```python
# 1. pranataru-ai/app/api/chatbot.py (Baris 141-152)
    latest_user_image = None
    for msg in reversed(req.messages):
        if msg.role == "user":
            latest_user_text = msg.content
            latest_user_image = msg.image_base64
            break

    # Izinkan pertanyaan jika menyertakan gambar atau lolos filter topik lingkungan
    if not latest_user_image and not _is_environment_question(latest_user_text):
        async def _reject_stream():
            yield f"data: {json.dumps({'token': OUT_OF_SCOPE_REPLY})}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(_reject_stream(), media_type="text/event-stream")
```
```jsx
// 2. pranataru-fe/src/components/ChatbotPage.jsx (Baris 53-61 & 360-367)
  const handleSend = async (text, retryImageBase64 = null) => {
    if ((!text.trim() && !imagePreview && !retryImageBase64) || isLoading) return;

    let base64Image = retryImageBase64;
    if (!base64Image && imagePreview) {
      base64Image = imagePreview.split(',')[1];
    }
// ... dan pada tombol Tanyakan Ulang (Baris 361-367):
                      onClick={() => {
                        const lastUserMsg = [...messages].reverse().find(m => m.role === 'user');
                        if (lastUserMsg) {
                          setMessages(prev => prev.filter(m => m.id !== msg.id && m !== lastUserMsg));
                          handleSend(lastUserMsg.content, lastUserMsg.image_base64 || null);
                        }
                      }}
```

---

### [BF-07] Tidak Ada Tombol Keluar di `CesiumView.jsx` Saat `AssessResultCard` Ditutup, Menjebak Pengguna di Mode 3D
- **Status:** Berfungsi Sebagian (UI Trap)
- **Lokasi Kode:** `pranataru-fe/src/components/CesiumView.jsx` (Baris 15, 236–254) & `pranataru-fe/src/components/MapView.jsx` (Baris 849–860)
- **Analisis Kegagalan:**
  `CesiumView` menerima prop `onClose={() => setIs3DMode(false)}` dari `MapView.jsx` (baris 853), tetapi di dalam `CesiumView.jsx` prop `onClose` **tidak pernah dirender menjadi tombol UI**. Satu-satunya tombol untuk kembali ke peta 2D berada di dalam `AssessResultCard`. Apabila pengguna menutup `AssessResultCard` (klik tombol `X`), atau jika `assessResult` gagal dimuat, pengguna terjebak secara permanen di dalam tampilan globe 3D tanpa tombol kembali.
- **Rekomendasi Penyelesaian:**
```jsx
// pranataru-fe/src/components/CesiumView.jsx (Tambahkan tombol floating di atas kontrol 3D, sekitar Baris 236)
      {onClose && (
        <button
          onClick={onClose}
          className="absolute top-4 left-4 z-50 px-3.5 py-2 rounded-lg font-mono text-xs font-bold shadow-lg border bg-canvas/90 text-fg border-line backdrop-blur-md hover:bg-elevated transition-all cursor-pointer flex items-center gap-2"
        >
          ← Kembali ke Peta 2D
        </button>
      )}
```

---

### [BF-08] Event `ndvi:fetched` Tidak Memiliki Subscriber & Override Klasifikasi Area Tidak Menghitung Ulang Skor Lokasi
- **Status:** Berfungsi Sebagian (Alur Bisnis Terputus)
- **Lokasi Kode:** `pranataru-server/src/services/ndviFetchService.js` (Baris 42–54), `pranataru-server/src/events/subscribers.js` (Baris 5–30), & `pranataru-server/src/controllers/locationController.js` (Baris 79–89)
- **Analisis Kegagalan:**
  1. Saat `fetchAndUpdateNdvi(locationId)` selesai menyimpan NDVI baru dari Sentinel-2, fungsi tersebut memancarkan `eventBus.emit('ndvi:fetched', { locationId, ndvi: result.ndvi_mean, source: 'sentinel2' })` (baris 49–53) dan mencetak `location.name` (yang bernilai `undefined` karena kolom tabel `locations` adalah `kota`). Namun di `subscribers.js`, tidak ada listener untuk `'ndvi:fetched'`, sehingga skor prioritas lokasi (`scores`) dan rekomendasi tanaman **tidak pernah dihitung ulang** setelah NDVI baru diambil.
  2. Demikian pula di `locationController.js` fungsi `classifyLocation` (baris 79–89), perubahan `area_type` (baik manual maupun via AI) hanya mengubah kolom `area_type` di tabel `locations` tanpa memanggil `scoringService.computeAndSave(req.params.id)`.
- **Rekomendasi Penyelesaian:**
```javascript
// 1. pranataru-server/src/events/subscribers.js (Tambahkan subscriber ndvi:fetched setelah Baris 18)
  eventBus.on('ndvi:fetched', async ({ locationId }) => {
    try {
      await scoringService.computeAndSave(locationId);
    } catch (err) {
      console.error(`[Event] Score recompute after NDVI fetch failed for ${locationId}:`, err.message);
    }
  });

// 2. pranataru-server/src/controllers/locationController.js (Baris 79-89)
export async function classifyLocation(req, res, next) {
  try {
    const loc = locationService.findById(req.params.id);
    if (!loc) throw new AppError('NOT_FOUND', 'Location not found', 404);

    const areaType = req.body.area_type || await classificationService.classifyLocation(req.params.id, req.file?.buffer);
    locationService.updateAreaType(req.params.id, areaType);
    const score = await scoringService.computeAndSave(req.params.id);
    res.json({ success: true, data: { location_id: req.params.id, area_type: areaType, score } });
  } catch (err) { next(err); }
}
```

---

### [BF-09] Layer Peta GEE Time Machine Deforestasi & VIIRS Nightlights Gagal (Asset ID Salah & Filter Tanggal Kosong)
- **Status:** Mati Total (HTTP 500 dari Endpoint GEE Tile)
- **Lokasi Kode:** `pranataru-ai/app/services/gee_service.py` (Baris 684, 808–815) & `pranataru-ai/app/api/gee.py` (Baris 321–509)
- **Analisis Kegagalan:**
  1. Pada `_get_tm_forest_mapid_sync` (`gee_service.py` baris 809), kode memanggil `ee.Image("UMD/hansen/global_forest_change_2023_v1_1")`. Asset katalog publik Google Earth Engine yang valid untuk rilis 2023 adalah `UMD/hansen/global_forest_change_2023_v1_11` (sedangkan `v1_1` adalah rilis tahun 2013). Pemanggilan asset yang tidak ada ini melempar `ee.EEException`.
  2. Pada `_get_nightlights_map_id_sync` (`gee_service.py` baris 684), koleksi bulanan `NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG` difilter hanya untuk 60 hari terakhir (`now - 60 days`). Karena NOAA mempublikasikan komposit bulanan VIIRS dengan jeda 1–3 bulan, hasil filter `.filterDate(start, end)` sering kosong dan `.mean().select("avg_rad")` gagal dengan `EEException: Image.select: Band pattern 'avg_rad' did not match any bands`.
  3. Di `app/api/gee.py` (baris 321–509), seluruh endpoint tile hanya menangkap `except GeeComputeError`, sehingga `ee.EEException` bocor sebagai Unhandled HTTP 500.
- **Rekomendasi Penyelesaian:**
```python
# pranataru-ai/app/services/gee_service.py
# 1. Perbaiki _get_nightlights_map_id_sync (Baris 680-687):
def _get_nightlights_map_id_sync(lat: float, lon: float, radius_m: int) -> dict:
    point = ee.Geometry.Point([lon, lat])
    region = point.buffer(radius_m)
    end_date = datetime.now(timezone.utc)
    start_date = end_date - timedelta(days=365)  # Gunakan jendela 1 tahun agar komposit bulanan selalu tersedia

    viirs = (
        ee.ImageCollection("NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG")
        .filterBounds(region)
        .filterDate(start_date.strftime("%Y-%m-%d"), end_date.strftime("%Y-%m-%d"))
        .select("avg_rad")
        .mean()
        .clip(region)
    )

# 2. Perbaiki _get_tm_forest_mapid_sync (Baris 808-812):
def _get_tm_forest_mapid_sync(lat: float, lon: float, radius_m: int, year: int) -> dict:
    region = ee.Geometry.Point([lon, lat]).buffer(radius_m)
    gfc = ee.Image("UMD/hansen/global_forest_change_2023_v1_11").clip(region)
```

---

## 3. Analisis Mendalam Temuan Bug & Celah Sistem
*(Diurutkan dari tingkat keparahan Critical hingga Low)*

### [BUG-01] `sqlDb.export()` Mereset `PRAGMA foreign_keys = ON` Menjadi `OFF`, Penulisan File DB Non-Atomik, dan Kegagalan Nested Transaction — [🔴 CRITICAL]
- **Lokasi:** `pranataru-server/src/database/connection.js` (Baris 55–134)
- **Deskripsi Masalah:**
  1. Pada `sql.js` (SQLite WebAssembly), pemanggilan `sqlDb.export()` (baris 94) secara internal melakukan serialisasi database yang me-reset koneksi state pragma sehingga `PRAGMA foreign_keys` kembali menjadi `0` (`OFF`). Karena `save()` dipanggil setiap 5 detik oleh `setInterval(save, 5000)` (baris 102), maka 5 detik setelah server menyala, seluruh constraint foreign key dan `ON DELETE CASCADE` mati secara permanen.
  2. `fs.writeFileSync(dbFile, Buffer.from(data))` (baris 95) menimpa file `pranataru.db` secara langsung tanpa *atomic write* (`temp file` + `fs.renameSync`). Jika proses dimatikan (`SIGKILL`/listrik mati) saat `writeFileSync` berlangsung, file database akan terpotong (*corrupted*).
  3. `Statement.run()` (baris 61–62) hanya memanggil `this._onMutate()` jika `getRowsModified() > 0`. Pernyataan DDL atau operasi yang tidak mengubah jumlah baris tidak menandai `dirty = true`.
  4. `Database.transaction(fn)` (baris 118–130) mengeksekusi `sqlDb.exec('BEGIN')` tanpa memeriksa apakah transaksi sudah aktif, sehingga pemanggilan transaksi bersarang (*nested transaction*) akan gagal dengan error `cannot start a transaction within a transaction`.
- **Skenario Reproduksi (Trigger):**
  1. Jalankan server, lakukan satu mutasi data, tunggu 5 detik hingga fungsi `save()` mengekspor database (`sqlDb.export()`).
  2. Jalankan query `PRAGMA foreign_keys;` — nilainya berubah dari `1` menjadi `0`.
  3. Masukkan data ke tabel `readings` dengan `location_id` fiktif yang tidak ada di tabel `locations` — data yatim (*orphan row*) berhasil masuk tanpa error foreign key.
- **Analisis Akar Masalah (Root Cause):**
  Implementasi `sqlite3_serialize` pada `sql.js` menutup/membuka ulang konteks transaksi internal yang menghapus pengaturan koneksi per-sesi seperti `PRAGMA foreign_keys = ON`. Selain itu, penulisan file langsung ke path target (`dbFile`) tidak memiliki jaminan atomisitas sistem berkas POSIX.
- **Solusi & Perbaikan Kode (Remediation):**
  *Kode Saat Ini (Bermasalah):*
  ```javascript
  // pranataru-server/src/database/connection.js (Baris 91-131)
  function save() {
    if (!dirty) return;
    try {
      const data = sqlDb.export();
      fs.writeFileSync(dbFile, Buffer.from(data));
      dirty = false;
    } catch (err) {
      console.error('[DB] save error:', err.message);
    }
  }
  // ...
    transaction(fn) {
      return (...args) => {
        sqlDb.exec('BEGIN');
        try {
          const result = fn(...args);
          sqlDb.exec('COMMIT');
          markDirty();
          return result;
        } catch (err) {
          try { sqlDb.exec('ROLLBACK'); } catch {}
          throw err;
        }
      };
    }
  ```
  *Kode Perbaikan (Solusi):*
  ```javascript
  // pranataru-server/src/database/connection.js (Baris 90-135)
  let txDepth = 0;

  function save() {
    if (!dirty || txDepth > 0) return;
    try {
      const data = sqlDb.export();
      // Pulihkan PRAGMA foreign_keys yang di-reset oleh sqlDb.export()
      sqlDb.exec('PRAGMA foreign_keys = ON');
      const tmpFile = `${dbFile}.tmp.${process.pid}`;
      fs.writeFileSync(tmpFile, Buffer.from(data));
      fs.renameSync(tmpFile, dbFile);
      dirty = false;
    } catch (err) {
      console.error('[DB] save error:', err.message);
    }
  }

  // ...
    transaction(fn) {
      return (...args) => {
        const sp = `sp_${txDepth}`;
        sqlDb.exec(txDepth === 0 ? 'BEGIN' : `SAVEPOINT ${sp}`);
        txDepth++;
        try {
          const result = fn(...args);
          txDepth--;
          sqlDb.exec(txDepth === 0 ? 'COMMIT' : `RELEASE SAVEPOINT ${sp}`);
          markDirty();
          return result;
        } catch (err) {
          txDepth = Math.max(0, txDepth - 1);
          try {
            sqlDb.exec(txDepth === 0 ? 'ROLLBACK' : `ROLLBACK TO SAVEPOINT ${sp}`);
          } catch {}
          throw err;
        }
      };
    }
  ```
- **Cara Verifikasi (Testing):**
  Jalankan `sqlDb.export()` diikuti `db.prepare('PRAGMA foreign_keys').get()` dan pastikan nilainya tetap `{ foreign_keys: 1 }`. Uji pemanggilan `db.transaction` di dalam `db.transaction` dan pastikan keduanya berhasil di-commit.

---

### [BUG-02] Endpoint `POST /api/v1/predict` Crash (`TypeError` & `AttributeError`) pada `confidence_scorer.py` dan `orchestrator.py` — [🔴 CRITICAL]
- **Lokasi:** `pranataru-ai/app/services/confidence_scorer.py` (Baris 49–60, 231–243) & `pranataru-ai/app/services/orchestrator.py` (Baris 62–70, 130–142, 190–196)
- **Deskripsi Masalah:**
  Pemanggilan endpoint `POST /api/v1/predict` (yang digunakan oleh backend `scoringService.computeAndSave` saat menghitung skor lokasi) memicu crash Python `TypeError: sequence item 2: expected str instance, list found` dan `AttributeError: 'float' object has no attribute 'get'`:
  1. Di `orchestrator.py` baris 138, setiap kandidat tanaman dari `bali_plants.json` menyertakan `"area": plant.get("area", [])` yang bertipe **`list[str]`** (contoh: `["kota", "desa"]`).
  2. Ketika `rank_and_sort_plants` memanggil `compute_confidence` di `confidence_scorer.py` baris 232–242, kode melakukan `" ".join(filter(None, [..., plant.get("area", ""), ...]))`. Karena `plant.get("area")` mengembalikan `list`, `" ".join(...)` langsung melempar `TypeError: sequence item 2: expected str instance, list found`!
  3. Di `_generate_template_reasoning` (`orchestrator.py` baris 193–195), kode memanggil `features.get("slope", {}).get("elevation", 0)`. Padahal pada `PredictRequest` (`app/models/schemas.py`), `features` hanya memiliki `pm25_avg`, `ndvi_value`, dll. (atau angka float), bukan nested dict GEE. Jika `slope`/`water`/`lst` bertipe float atau `None`, `.get()` melempar `AttributeError`.
  4. Di `confidence_scorer.py` baris 50–60, dictionary `_MOISTURE_KEYWORDS` mendefinisikan key `"kering"` dua kali (baris 51 dan baris 56), sehingga daftar keyword lengkap `["kering", "xerofit", "tahan kering", "kemarau"]` pada baris 51 tertimpa oleh `["kering", "tahan kering"]` pada baris 56.
- **Skenario Reproduksi (Trigger):**
  1. Kirim request `POST /api/v1/predict` ke `pranataru-ai` dengan payload:
     `{"location_id":"loc-001","features":{"pm25_avg":45,"pm25_max_24h":60,"pm10_avg":70,"ndvi_value":0.25,"ndvi_trend":-0.05,"readings_count":10},"area_type":"kota"}`
  2. Bila LLM offline/timeout atau menggunakan fallback template, server langsung crash dengan `TypeError: sequence item 2: expected str instance, list found`.
- **Analisis Akar Masalah (Root Cause):**
  Fungsi `compute_confidence` mengasumsikan semua field pada dictionary `plant` bertipe `str`, sementara skema `bali_plants.json` menyimpan field `"area"` sebagai `list[str]`.
- **Solusi & Perbaikan Kode (Remediation):**
  *Kode Saat Ini (Bermasalah):*
  ```python
  # pranataru-ai/app/services/confidence_scorer.py (Baris 231-243)
      plant_env = " ".join(filter(None, [
          plant.get("lingkungan", ""),
          plant.get("lingkungan_sesuai", ""),
          plant.get("area", ""),   # bali_plants field
          plant.get("area_type", ""),
          plant.get("manfaat", ""),
          plant.get("penjelasan", ""),
          plant.get("alasan", ""),
          str(plant.get("kategori", "")),
          str(plant.get("category", "")),
      ]))
  ```
  *Kode Perbaikan (Solusi):*
  ```python
  # pranataru-ai/app/services/confidence_scorer.py (Baris 231-245)
      def _to_str(val) -> str:
          if isinstance(val, (list, tuple, set)):
              return " ".join(str(x) for x in val if x)
          return str(val) if val else ""

      plant_env = " ".join(filter(None, [
          _to_str(plant.get("lingkungan")),
          _to_str(plant.get("lingkungan_sesuai")),
          _to_str(plant.get("area")),
          _to_str(plant.get("area_type")),
          _to_str(plant.get("manfaat")),
          _to_str(plant.get("penjelasan")),
          _to_str(plant.get("alasan")),
          _to_str(plant.get("kategori")),
          _to_str(plant.get("category")),
      ]))
  ```
  Dan pada `pranataru-ai/app/services/orchestrator.py` (Baris 190–196):
  ```python
      slope_val = features.get("slope")
      water_val = features.get("water")
      lst_val = features.get("lst")
      plants = _get_plant_candidates(
          area_type,
          status,
          elevation=slope_val.get("elevation", 0) if isinstance(slope_val, dict) else float(features.get("elevation", 0) or 0),
          water=water_val.get("occurrence", 0) if isinstance(water_val, dict) else 0.0,
          lst=lst_val.get("value", 27) if isinstance(lst_val, dict) else 27.0,
      )
  ```
- **Cara Verifikasi (Testing):**
  Jalankan `python -c "from app.services.orchestrator import _generate_template_reasoning; print(_generate_template_reasoning({'score': 75, 'status': 'Tinggi'}, 'kota', {'pm25_avg': 55, 'ndvi_value': 0.2}))"` di direktori `pranataru-ai` dan pastikan menghasilkan daftar rekomendasi tanpa exception.

---

### [BUG-03] Kebocoran Plaintext Seluruh Secret `api_key` Perangkat IoT Tanpa Autentikasi pada `GET /api/v1/devices` — [🔴 CRITICAL]
- **Lokasi:** `pranataru-server/src/services/deviceService.js` (Baris 15–33, 74–78) & `pranataru-server/src/routes/deviceRoutes.js` (Baris 9)
- **Deskripsi Masalah:**
  Endpoint `GET /api/v1/devices` bersifat publik (tanpa autentikasi) dan memanggil `deviceService.listWithStatus()`. Query SQL `listWithStatus` memilih kolom `d.api_key` (baris 19) dan mengembalikannya secara mentah di dalam JSON respons (baris 77: `api_key: device.api_key`). Padahal `X-API-Key` adalah satu-satunya kredensial autentikasi yang digunakan oleh `deviceAuth.js` untuk mengizinkan perangkat keras mengirim data sensor (`POST /api/v1/readings`, `POST /api/v1/iot/sensor`), mempublikasikan kode pairing (`POST /api/v1/iot/pair-code`), dan mengakui perintah shutdown (`POST /api/v1/devices/shutdown/ack`).
- **Skenario Reproduksi (Trigger):**
  1. Panggil `curl http://localhost:3000/api/v1/devices` tanpa header autentikasi apa pun.
  2. Server mengembalikan seluruh daftar perangkat beserta `"api_key": "pranataru-pi-001"` secara terbuka.
  3. Penyerang dapat langsung menggunakan `api_key` tersebut untuk memalsukan data polusi/sensor atau membajak sesi pairing IoT.
- **Analisis Akar Masalah (Root Cause):**
  Fungsi `listWithStatus()` menyertakan kolom rahasia `d.api_key` dalam proyeksi `SELECT` dan objek serialisasi publik.
- **Solusi & Perbaikan Kode (Remediation):**
  *Kode Saat Ini (Bermasalah):*
  ```javascript
  // pranataru-server/src/services/deviceService.js (Baris 74-78)
      return {
        id: device.id,
        name: device.name,
        api_key: device.api_key,
        reading_count: Number(device.reading_count || 0),
  ```
  *Kode Perbaikan (Solusi):*
  ```javascript
  // pranataru-server/src/services/deviceService.js (Baris 74-78)
      return {
        id: device.id,
        name: device.name,
        api_key_masked: device.api_key
          ? `${device.api_key.slice(0, 4)}****${device.api_key.slice(-3)}`
          : null,
        reading_count: Number(device.reading_count || 0),
  ```
- **Cara Verifikasi (Testing):**
  Panggil `GET /api/v1/devices` dan pastikan field `api_key` tidak lagi muncul dalam respons JSON.

---

### [BUG-04] Badai Request (Request/Socket Flooding) Puluhan Kali per Detik Saat Kompas Berputar di `KompasPage.jsx` — [🔴 CRITICAL]
- **Lokasi:** `pranataru-fe/src/components/KompasPage.jsx` (Baris 221–315)
- **Deskripsi Masalah:**
  Pada `KompasPage.jsx`, hook `useEffect` yang mengelola koneksi WebSocket IoT, pengiriman data lingkungan (`sendEnv`), dan polling sensor (`pollSensor`) mencantumkan `heading` di dalam dependency array-nya: `}, [iotSession, userPos, assessData, heading]);` (baris 315).
  Nilai `heading` diperbarui oleh event sensor magnetometer `deviceorientation` / `deviceorientationabsolute` (baris 355: `setHeading(Math.round(deg))`) yang memicu event **20 hingga 60 kali per detik** saat ponsel bergerak.
  Akibatnya, setiap perubahan 1 derajat pada kompas:
  1. Menghancurkan dan mendaftarkan ulang listener `socket.on('connect' | 'iot:sensor' | ...)`.
  2. Memanggil `joinSocket()` (`socket.emit('iot:phone:join')`) berulang-ulang.
  3. **Memanggil `sendEnv()` dan `pollSensor()` secara langsung pada baris 303–304** sebelum `setInterval` sempat berjalan!
  Selain itu, komentar di baris 255 tertulis `// Send GPS + assess data to server every 5 seconds`, namun baris 305 justru memasang `setInterval(sendEnv, 1000)` (1 detik).
- **Skenario Reproduksi (Trigger):**
  1. Buka halaman **Kompas** di perangkat mobile yang sudah di-pairing dengan IoT.
  2. Putar ponsel perlahan selama 5 detik.
  3. Buka tab Network / WebSocket di DevTools: terlihat ratusan paket `iot:phone:join`, `iot:env`, dan `GET /api/v1/iot/sensor` membanjiri server hingga memicu HTTP `429 Too Many Requests` dari rate limiter (100 req/menit).
- **Analisis Akar Masalah (Root Cause):**
  State `userPos`, `assessData`, dan `heading` yang berubah cepat dimasukkan langsung ke dalam dependency array `useEffect` yang juga bertugas melakukan inisialisasi socket dan pemanggilan awal `sendEnv()` / `pollSensor()`.
- **Solusi & Perbaikan Kode (Remediation):**
  *Kode Saat Ini (Bermasalah):*
  ```jsx
  // pranataru-fe/src/components/KompasPage.jsx (Baris 256-263 & 303-315)
      const sendEnv = async () => {
        if (!userPos) return;
        const snap = assessData;
        const body = {
          lat: userPos.lat, lon: userPos.lng,
          accuracy: userPos.accuracy ?? null,
          heading: heading ?? null,
  // ...
      sendEnv();
      pollSensor();
      const envId    = setInterval(sendEnv, 1000);
      const sensorId = setInterval(pollSensor, 5000);
      return () => {
  // ...
      };
    }, [iotSession, userPos, assessData, heading]);
  ```
  *Kode Perbaikan (Solusi):*
  ```jsx
  // pranataru-fe/src/components/KompasPage.jsx
  // Simpan snapshot terbaru di ref agar useEffect tidak teardown setiap derajat kompas berubah:
    const latestEnvRef = useRef({ userPos: null, assessData: null, heading: null });
    useEffect(() => {
      latestEnvRef.current = { userPos, assessData, heading };
    }, [userPos, assessData, heading]);

    useEffect(() => {
      if (!iotSession) return;
      const { sessionToken } = iotSession;
      const sessionHeader = { 'X-Session-Token': sessionToken };
      let wsReady = false;
      // ... (joinSocket & handlers tetap sama) ...

      const sendEnv = async () => {
        const { userPos: pos, assessData: snap, heading: hdg } = latestEnvRef.current;
        if (!pos) return;
        const body = {
          lat: pos.lat, lon: pos.lng,
          accuracy: pos.accuracy ?? null,
          heading: hdg ?? null,
          ...(snap ? {
            ndvi: snap.ndvi_adjusted ?? snap.ndvi?.value ?? null,
            lst:  snap.lst?.value ?? null,
            no2:  snap.no2?.value ?? null,
            pm25_gee: snap.pm25?.value ?? null,
            score: snap.green_priority_score ?? null,
            status: snap.status ?? null,
            area_type: snap.location?.area_type ?? null,
          } : {}),
        };
        // ... (kirim via socket atau fetch) ...
      };

      sendEnv();
      pollSensor();
      const envId    = setInterval(sendEnv, 5000);
      const sensorId = setInterval(pollSensor, 5000);
      return () => {
        clearInterval(envId);
        clearInterval(sensorId);
        socket.off('connect', joinSocket);
        socket.off('iot:sensor', handleSensor);
        socket.off('iot:unpaired', handleUnpaired);
        socket.off('iot:error', handleIotError);
      };
    }, [iotSession]);
  ```
- **Cara Verifikasi (Testing):**
  Simulasikan perubahan orientasi kompas di Chrome DevTools -> Sensors -> Orientation dan pastikan `iot:phone:join` hanya dikirim 1 kali serta `iot:env` hanya dikirim setiap 5 detik.

---

### [BUG-05] Kegagalan Test Suite Backend (`npm test`) dan Kebocoran Timer akibat `timer.unref()` pada `waitForShutdownAck` — [🟠 HIGH]
- **Lokasi:** `pranataru-server/src/services/iotService.js` (Baris 250–282; Fungsi: `acknowledgeShutdownCommand`, `waitForShutdownAck`)
- **Deskripsi Masalah:**
  Saat menjalankan `npm test` di `pranataru-server`, 2 dari 3 unit test pada `test/iotShutdown.test.js` gagal dengan error:
  `Error: Promise resolution is still pending but the event loop has already resolved`.
  Selain itu, ketika `acknowledgeShutdownCommand` atau `cancelShutdownCommand` menyelesaikan (`resolve`) promise lebih awal, `timer` yang dibuat oleh `setTimeout` di dalam `waitForShutdownAck` **tidak pernah dibersihkan (`clearTimeout`)**, sehingga timer tetap menggantung di memori hingga `timeoutMs` habis.
- **Skenario Reproduksi (Trigger):**
  1. Masuk ke direktori `pranataru-server` dan jalankan `npm test`.
  2. Test `POST /api/v1/iot/shutdown fails when the Pi does not confirm in time` dan `DELETE /api/v1/iot/pair powers down the Pi when its shutdown is confirmed` gagal karena `timer.unref?.()` (baris 280) mengizinkan event loop Node.js keluar sebelum timer `setTimeout` dieksekusi.
- **Analisis Akar Masalah (Root Cause):**
  Pemanggilan `timer.unref?.()` pada baris 280 memberi tahu runtime Node.js bahwa timer tersebut tidak boleh menahan event loop tetap hidup. Ketika tidak ada I/O aktif lain di dalam test runner `node --test`, proses menganggap event loop sudah selesai sementara `await waitForShutdownAck(...)` masih *pending*.
- **Solusi & Perbaikan Kode (Remediation):**
  *Kode Saat Ini (Bermasalah):*
  ```javascript
  // pranataru-server/src/services/iotService.js (Baris 269-281)
    return new Promise(resolve => {
      const waiters = shutdownWaiters.get(commandId) || new Set();
      waiters.add(resolve);
      shutdownWaiters.set(commandId, waiters);

      const timer = setTimeout(() => {
        const current = shutdownWaiters.get(commandId);
        current?.delete(resolve);
        if (current?.size === 0) shutdownWaiters.delete(commandId);
        resolve(null);
      }, timeoutMs);
      timer.unref?.();
    });
  ```
  *Kode Perbaikan (Solusi):*
  ```javascript
  // pranataru-server/src/services/iotService.js (Baris 269-282)
    return new Promise(resolve => {
      let timer = null;
      const wrappedResolve = (value) => {
        if (timer) clearTimeout(timer);
        const current = shutdownWaiters.get(commandId);
        current?.delete(wrappedResolve);
        if (current?.size === 0) shutdownWaiters.delete(commandId);
        resolve(value);
      };

      const waiters = shutdownWaiters.get(commandId) || new Set();
      waiters.add(wrappedResolve);
      shutdownWaiters.set(commandId, waiters);

      timer = setTimeout(() => {
        wrappedResolve(null);
      }, timeoutMs);
    });
  ```
- **Cara Verifikasi (Testing):**
  Jalankan `npm test` di dalam direktori `pranataru-server` dan pastikan seluruh 3 test pada `test/iotShutdown.test.js` lulus (`pass 3, fail 0`).

---

### [BUG-06] Polling 10 Detik di `App.jsx` Mereset Semua Skor Lokasi Menjadi `null`, Merusak Marker Peta, dan Memicu Fetch Ulang Tile GEE — [🟠 HIGH]
- **Lokasi:** `pranataru-fe/src/App.jsx` (Baris 35–71) & `pranataru-fe/src/components/MapView.jsx` (Baris 204–256, 398–457)
- **Deskripsi Masalah:**
  Fungsi `refreshData()` di `App.jsx` dipanggil setiap **10 detik** oleh `setInterval(refreshData, 10000)` (baris 69). Di dalam `refreshData()`:
  1. Baris 38–39 secara paksa mengubah seluruh skor lokasi menjadi `null`:
     `const loadingLocs = locs.map(l => ({ ...l, green_priority_score: null, is_live: false })); setLocations(loadingLocs);`
  2. Kemudian baris 43 memanggil `POST /ai-api/v1/assess-batch` ke layanan AI. Karena endpoint `/api/v1/assess-batch` tidak didefinisikan di `pranataru-ai`, request tersebut selalu gagal (`404 Not Found`), sehingga blok `if (json.success && json.data)` tidak pernah tereksekusi!
  3. Akibatnya:
     - Seluruh lokasi di aplikasi **kehilangan `green_priority_score` dari database secara permanen** (selalu `null` dan berstatus `"Menunggu Data Live..."`).
     - Di `MapView.jsx` baris 398–457, setiap 10 detik semua marker Leaflet dihapus (`markersRef.current.forEach(m => map.removeLayer(m))`) dan dibuat ulang, sehingga popup yang sedang dibuka pengguna tertutup sendiri setiap 10 detik.
     - Di `MapView.jsx` baris 204–256, effect tile NDVI GEE memiliki dependency `[locations, showNdviLayer]`, sehingga setiap 10 detik frontend memicu request ulang `getGeeTileUrl` untuk semua lokasi!
- **Skenario Reproduksi (Trigger):**
  1. Buka Dashboard PranaTaru.
  2. Perhatikan seluruh titik lokasi di peta berubah menjadi biru (`"Menunggu Data Live..."`) dan klik salah satu marker.
  3. Dalam waktu maksimal 10 detik, popup tertutup sendiri karena `refreshData()` menghancurkan dan membuat ulang semua marker.
- **Analisis Akar Masalah (Root Cause):**
  Penghapusan `green_priority_score` hasil database dilakukan secara prematur sebelum memastikan `/ai-api/v1/assess-batch` berhasil, ditambah pembuatan array referensi `locations` baru setiap 10 detik yang memicu re-run `useEffect` di `MapView.jsx`.
- **Solusi & Perbaikan Kode (Remediation):**
  *Kode Saat Ini (Bermasalah):*
  ```jsx
  // pranataru-fe/src/App.jsx (Baris 35-63)
    const refreshData = () => {
      getLocations().then(async (locs) => {
        // Kosongkan skor dari DB agar map dot menjadi biru (loading state)
        const loadingLocs = locs.map(l => ({ ...l, green_priority_score: null, is_live: false }));
        setLocations(loadingLocs);
        // ... fetch('/ai-api/v1/assess-batch') ...
      }).catch(() => { });
      getSummary().then(setSummary).catch(() => { });
    };
  ```
  *Kode Perbaikan (Solusi):*
  ```jsx
  // pranataru-fe/src/App.jsx (Baris 35-63)
    const refreshData = () => {
      getLocations().then((locs) => {
        setLocations((prev) => {
          const prevJson = JSON.stringify(prev.map(l => [l.id, l.green_priority_score, l.status, l.area_type]));
          const nextJson = JSON.stringify(locs.map(l => [l.id, l.green_priority_score, l.status, l.area_type]));
          return prevJson === nextJson ? prev : locs;
        });
      }).catch(() => { });
      getSummary().then(setSummary).catch(() => { });
    };
  ```
- **Cara Verifikasi (Testing):**
  Buka Dashboard dan tampilan Tabel (`LocationList`). Pastikan skor prioritas hijau dari database tampil dengan benar (warna merah/oranye/hijau sesuai status) dan tidak hilang setiap 10 detik.

---

### [BUG-07] Pemblokiran Event Loop Asyncio FastAPI oleh Inferensi Sinkron PyTorch/CLIP dan HTTP Client — [🟠 HIGH]
- **Lokasi:** `pranataru-ai/app/api/classify.py` (Baris 8–10), `pranataru-ai/app/api/plant_advice.py` (Baris 22–33), `pranataru-ai/app/api/predict.py` (Baris 10–19), & `pranataru-ai/app/api/gee.py` (Baris 95–102, 307–314)
- **Deskripsi Masalah:**
  Di FastAPI, route yang dideklarasikan dengan `async def` dijalankan langsung di dalam **main asyncio event loop thread**. Namun beberapa endpoint `async def` di `pranataru-ai` memanggil fungsi CPU-bound dan blocking network I/O secara sinkron tanpa `asyncio.to_thread`:
  1. `classify.py` baris 10: `result = classifier.classify(image_bytes)` menjalankan inferensi PyTorch/CLIP secara sinkron di main thread.
  2. `plant_advice.py` baris 25: `result = plant_advisor.analyze_and_advise(...)` menjalankan multi-pass CLIP zero-shot classification secara sinkron di main thread.
  3. `predict.py` baris 19: `result = orchestrator.predict(...)` memanggil `llm_service.generate_reasoning(...)` yang menggunakan `httpx.Client` sinkron (timeout hingga 120 detik!) di main thread.
  4. `gee.py` baris 95 & 307: `_reverse_geocode()` menggunakan `urllib.request.urlopen(req, timeout=5)` secara sinkron di dalam `async def`.
  Selama salah satu fungsi tersebut berjalan, **seluruh server FastAPI membeku** dan tidak dapat melayani request lain (termasuk `/health` atau streaming SSE chatbot).
- **Skenario Reproduksi (Trigger):**
  1. Kirim request `POST /api/v1/plant-advice` atau `POST /api/v1/predict`.
  2. Secara bersamaan, panggil `GET /health` pada `pranataru-ai`.
  3. Request `/health` akan tertahan (hang) hingga inferensi CLIP atau request LLM selesai.
- **Analisis Akar Masalah (Root Cause):**
  Pemanggilan operasi sinkron berdurasi detik hingga menit secara langsung di dalam coroutine `async def` tanpa mendelegasikannya ke thread pool (`asyncio.to_thread`).
- **Solusi & Perbaikan Kode (Remediation):**
  *Kode Saat Ini (Bermasalah):*
  ```python
  # pranataru-ai/app/api/classify.py (Baris 7-11)
  @router.post("/classify", response_model=ClassifyResponse)
  async def classify_endpoint(file: UploadFile = File(...)):
      image_bytes = await file.read()
      result = classifier.classify(image_bytes)
      return ClassifyResponse(**result)
  ```
  *Kode Perbaikan (Solusi):*
  ```python
  # pranataru-ai/app/api/classify.py
  import asyncio

  @router.post("/classify", response_model=ClassifyResponse)
  async def classify_endpoint(file: UploadFile = File(...)):
      image_bytes = await file.read()
      result = await asyncio.to_thread(classifier.classify, image_bytes)
      return ClassifyResponse(**result)
  ```
  *(Terapkan `await asyncio.to_thread(...)` yang sama pada `plant_advisor.analyze_and_advise` di `plant_advice.py:25`, `orchestrator.predict` di `predict.py:19`, dan `_reverse_geocode` di `gee.py:95,307`).*
- **Cara Verifikasi (Testing):**
  Jalankan request `POST /api/v1/plant-advice` dan `GET /health` secara paralel; pastikan `/health` merespons dalam `< 50ms`.

---

### [BUG-08] Kegagalan Stream SSE `analyzeLlm` & HTTP 500 pada `/api/v1/plant-advice/llm` Saat LLM Offline Menyebabkan Infinite Loading Spinner di UI — [🟠 HIGH]
- **Lokasi:** `pranataru-fe/src/api.js` (Baris 86–127), `pranataru-fe/src/components/MapView.jsx` (Baris 340–372), `pranataru-ai/app/api/assess.py` (Baris 204–273), & `pranataru-ai/app/services/plant_advisor.py` (Baris 108–116)
- **Deskripsi Masalah:**
  1. Di `pranataru-ai/app/services/plant_advisor.py` baris 108–116, ketika LLM mengembalikan fallback template (`llm_result["source"] == "template"`) atau gagal, `get_llm_plant_advice()` mengembalikan `{"success": False, "error": "LLM returned template/failed", "recommendations": [], "saran_umum": ""}`. Di `pranataru-ai/app/api/plant_advice.py` baris 43–44, kondisi `if not result.get("success")` langsung melempar **HTTP 500**, dan di `pranataru-server/src/routes/plantAdviceRoutes.js` baris 115–116 dilempar lagi menjadi `502 AI_UNAVAILABLE`. Akibatnya, jika Ollama sedang sibuk/offline, fitur Plant Advisor gagal total tanpa menampilkan kandidat tanaman dari jurnal/lokal.
  2. Di `pranataru-fe/src/api.js` baris 86–127 (`analyzeLlm`), jika stream SSE `/api/v1/assess/llm-stream` terputus atau mengembalikan event `{ error: ... }` tanpa pernah mengirim event `{ done: true }`, callback `onDone` tidak pernah terpanggil dan `onError` pada `MapView.jsx` baris 367 hanya mencetak `console.warn` tanpa mematikan `llmLoading: false` pada `assessResult`. Akibatnya bagian rekomendasi tanaman pada `AssessResultCard` berputar (*infinite loading spinner*) selamanya.
- **Skenario Reproduksi (Trigger):**
  1. Matikan layanan Ollama lokal atau cabut koneksi internet LLM, lalu klik sebuah titik pada peta untuk menjalankan `runFullAssess`.
  2. Panel `AssessResultCard` terbuka dan indikator loading rekomendasi AI berputar tanpa henti.
- **Analisis Akar Masalah (Root Cause):**
  Handler `onError` di `MapView.jsx` tidak mengubah state `llmLoading` menjadi `false`, dan `analyzeLlm` di `api.js` keluar dari fungsi begitu loop `reader.read()` selesai meskipun flag `done` belum diterima.
- **Solusi & Perbaikan Kode (Remediation):**
  *Kode Saat Ini (Bermasalah):*
  ```jsx
  // pranataru-fe/src/components/MapView.jsx (Baris 367-370)
          (err) => {
            if (myId !== assessIdRef.current) return;
            console.warn('[LLM Stream] Error:', err);
          }
  ```
  *Kode Perbaikan (Solusi):*
  ```jsx
  // 1. pranataru-fe/src/components/MapView.jsx (Baris 367-371)
          (err) => {
            if (myId !== assessIdRef.current) return;
            console.warn('[LLM Stream] Error:', err);
            setAssessResult(prev => prev ? { ...prev, llmLoading: false, llmStreamText: '' } : prev);
          }
  // 2. pranataru-fe/src/api.js (Setelah while (true) loop di Baris 123, pastikan fallback selesai):
      let receivedTerminalEvent = false;
      // ... set receivedTerminalEvent = true saat parsed.done atau parsed.error ...
      if (!receivedTerminalEvent) {
        onError?.('Stream berakhir sebelum selesai');
      }
  ```
- **Cara Verifikasi (Testing):**
  Uji klik lokasi di peta saat server AI/LLM dimatikan dan pastikan state `llmLoading` berhenti dan menampilkan rekomendasi fallback (`res.recommendations`).

---

### [BUG-09] Nilai Fallback `0.0` pada `get_realtime_lst` dan `get_realtime_no2` Membuat Fallback `assess.py` Menjadi Dead Code & Merusak Skor Prioritas — [🟠 HIGH]
- **Lokasi:** `pranataru-ai/app/services/gee_service.py` (Baris 325–390) & `pranataru-ai/app/api/assess.py` (Baris 106–116)
- **Deskripsi Masalah:**
  Ketika Google Earth Engine tidak menemukan citra bebas awan untuk LST (MODIS) atau NO2 (Sentinel-5P), fungsi `_get_lst_sync` (`gee_service.py` baris 353) dan `_get_no2_sync` (baris 388) mengembalikan `"lst": 0.0` dan `"no2": 0.0` (angka `0.0`, bukan `None`).
  Padahal di `pranataru-ai/app/api/assess.py` baris 106–116:
  ```python
  lst_val = lst_data.get("lst")
  if lst_val is None:
      lst_val = 30.0
  ```
  Karena `0.0 is None` bernilai `False`, blok fallback `30.0°C` di `assess.py` menjadi **dead code** yang tidak pernah tereksekusi! Sistem menganggap suhu permukaan tanah di Bali adalah **`0.0°C` (titik beku es)**, yang kemudian dimasukkan ke dalam perhitungan `heat_score = max(0.0, min(100.0, ((lst_val - 22.0) / 23.0) * 100.0))` menghasilkan `0.0` dan menurunkan skor prioritas penghijauan secara drastis.
- **Skenario Reproduksi (Trigger):**
  1. Klik titik koordinat di area pegunungan/pesisir Bali yang tertutup awan pada citra MODIS 30 hari terakhir.
  2. Perhatikan respons `/api/v1/assess`: `lst.value` bernilai `0.0°C` (`source: "fallback"`) alih-alih estimasi suhu tropis `30.0°C`.
- **Analisis Akar Masalah (Root Cause):**
  Ketidakkonsistenan representasi nilai kosong antara `gee_service.py` (mengembalikan `0.0`) dan `assess.py` (mengecek `is None`).
- **Solusi & Perbaikan Kode (Remediation):**
  *Kode Saat Ini (Bermasalah):*
  ```python
  # pranataru-ai/app/api/assess.py (Baris 106-116)
      lst_val = lst_data.get("lst")
      if lst_val is None:
          lst_val = 30.0

      no2_val = no2_data.get("no2")
      if no2_val is None:
          no2_val = 0.0
  ```
  *Kode Perbaikan (Solusi):*
  ```python
  # pranataru-ai/app/api/assess.py (Baris 106-116)
      lst_val = lst_data.get("lst")
      if lst_val is None or lst_data.get("source") == "fallback" or lst_val <= 0:
          lst_val = 30.0

      no2_val = no2_data.get("no2")
      if no2_val is None:
          no2_val = 0.0
  ```
- **Cara Verifikasi (Testing):**
  Panggil `_run_fast_assessment` dengan mock `get_realtime_lst` yang mengembalikan `{"lst": 0.0, "source": "fallback"}` dan pastikan `lst.value` pada respons bernilai `30.0`.

---

### [BUG-10] Konflik Listener `deviceorientationabsolute` vs `deviceorientation` yang Menyebabkan Jarum Kompas Melompat-lompat (Jitter) di Android & Hilangnya `accuracy` GPS — [🟠 HIGH]
- **Lokasi:** `pranataru-fe/src/components/KompasPage.jsx` (Baris 346–366, 423)
- **Deskripsi Masalah:**
  1. Fungsi `attachOrientation` (baris 364–365) mendaftarkan **kedua** event listener secara bersamaan ke handler `handleOrientationEvent` yang sama:
     `window.addEventListener('deviceorientationabsolute', handleOrientationEvent, true);`
     `window.addEventListener('deviceorientation', handleOrientationEvent, true);`
     Pada Chrome Android, kedua event tersebut aktif secara bersamaan namun memiliki titik acuan `alpha` yang berbeda (`deviceorientationabsolute` mengacu pada Utara Magnetik/Sejati, sedangkan `deviceorientation` mengacu pada orientasi awal perangkat saat halaman dimuat). Akibatnya, `heading` terus-menerus ditimpa secara bergantian oleh dua nilai berbeda puluhan kali per detik, membuat jarum kompas melompat-lompat secara ekstrem!
  2. Pada baris 423 (`watchPosition`), state posisi disimpan sebagai `setUserPos({ lat: latitude, lng: longitude })` tanpa menyertakan `accuracy: pos.coords.accuracy`. Akibatnya, `userPos.accuracy ?? null` pada baris 261 selalu bernilai `null`.
- **Skenario Reproduksi (Trigger):**
  1. Buka halaman **Kompas** menggunakan Chrome di ponsel Android (saat menghadap ke Timur/Selatan ketika halaman pertama kali dibuka).
  2. Jarum kompas akan bergetar/melompat bolak-balik antara arah Utara Sejati dan arah relatif awal.
- **Analisis Akar Masalah (Root Cause):**
  Pendaftaran dua event orientasi yang saling bertabrakan tanpa mekanisme *exclusivity* (memilih `deviceorientationabsolute` jika tersedia, dan hanya menggunakan `deviceorientation` sebagai fallback).
- **Solusi & Perbaikan Kode (Remediation):**
  *Kode Saat Ini (Bermasalah):*
  ```jsx
  // pranataru-fe/src/components/KompasPage.jsx (Baris 359-366 & 422-424)
    const attachOrientation = useCallback(() => {
      if (orientationAttached.current) return;
      orientationAttached.current = true;
      window.addEventListener('deviceorientationabsolute', handleOrientationEvent, true);
      window.addEventListener('deviceorientation', handleOrientationEvent, true);
    }, [handleOrientationEvent]);
  // ...
    const { latitude, longitude } = pos.coords;
    setUserPos({ lat: latitude, lng: longitude });
  ```
  *Kode Perbaikan (Solusi):*
  ```jsx
  // pranataru-fe/src/components/KompasPage.jsx
    const hasAbsoluteOrientation = useRef(false);

    const handleOrientationEvent = useCallback((e) => {
      if (e.type === 'deviceorientationabsolute' && e.alpha != null) {
        hasAbsoluteOrientation.current = true;
      } else if (e.type === 'deviceorientation' && hasAbsoluteOrientation.current) {
        return; // Abaikan event relatif jika event absolut sudah aktif
      }
      let deg = null;
      if (e.webkitCompassHeading != null) {
        deg = e.webkitCompassHeading;
      } else if (e.alpha != null) {
        deg = (360 - e.alpha + 360) % 360;
      }
      if (deg != null) setHeading(Math.round(deg));
    }, []);
  // ... dan pada watchPosition (Baris 422-424):
    const { latitude, longitude, accuracy } = pos.coords;
    setUserPos({ lat: latitude, lng: longitude, accuracy });
  ```
- **Cara Verifikasi (Testing):**
  Uji pada Chrome Android dan pastikan event `deviceorientation` diabaikan begitu `deviceorientationabsolute` mengirimkan nilai `alpha`.

---

### [BUG-11] Unhandled Promise Rejection pada Event `reading:processed`, Duplikasi Broadcast WebSocket di `wsService.js`, dan Hang 10 Detik Saat Graceful Shutdown `server.js` — [🟡 MEDIUM]
- **Lokasi:** `pranataru-server/src/events/subscribers.js` (Baris 7–18), `pranataru-server/src/websocket/wsService.js` (Baris 3–14), & `pranataru-server/src/server.js` (Baris 36–50)
- **Deskripsi Masalah:**
  1. Di `subscribers.js` baris 7–8, listener `eventBus.on('reading:processed', async ({ reading }) => { wsService.broadcastNewReading(reading); ... })` menaruh `wsService.broadcastNewReading(reading)` **di luar** blok `try / catch`. Jika `wsService` melempar error sinkron, terjadi *UnhandledPromiseRejection* yang dapat mematikan proses Node.js.
  2. Di `wsService.js` baris 8–9 dan 13–14, server memancarkan event ke `io.to('location:X').emit(...)` **dan langsung diikuti** `io.emit(...)` (broadcast ke seluruh klien). Klien yang bergabung ke room `location:X` akan menerima setiap event `new_reading` dan `score_updated` **dua kali**.
  3. Di `server.js` baris 36–50 (`shutdown`), `server.close()` dipanggil tanpa menutup koneksi WebSocket (`io.close()`) terlebih dahulu. Karena koneksi Socket.IO yang aktif menjaga HTTP server tetap terbuka, `server.close()` tidak pernah selesai dan server selalu hang selama 10 detik penuh hingga dipaksa keluar oleh `setTimeout(..., 10000)`.
- **Skenario Reproduksi (Trigger):**
  1. Buka aplikasi frontend di browser (sehingga Socket.IO terhubung ke backend), lalu tekan `Ctrl+C` (`SIGINT`) pada terminal `pranataru-server`.
  2. Server tidak langsung berhenti melainkan tertahan selama 10 detik sebelum keluar.
- **Analisis Akar Masalah (Root Cause):**
  `http.Server.close()` menunggu semua koneksi TCP (termasuk koneksi persisten WebSocket Socket.IO) ditutup sebelum memanggil callback-nya.
- **Solusi & Perbaikan Kode (Remediation):**
  *Kode Saat Ini (Bermasalah):*
  ```javascript
  // pranataru-server/src/server.js (Baris 36-46)
  function shutdown(sig) {
    console.log(`\n${sig} received — shutting down...`);
    stopScheduler();
    server.close(() => {
      db.close();
      console.log('Server closed.');
      process.exit(0);
    });
    setTimeout(() => process.exit(1), 10000);
  }
  ```
  *Kode Perbaikan (Solusi):*
  ```javascript
  // 1. pranataru-server/src/server.js (Baris 36-46)
  function shutdown(sig) {
    console.log(`\n${sig} received — shutting down...`);
    stopScheduler();
    io.close(() => {
      db.close();
      console.log('Server closed.');
      process.exit(0);
    });
    setTimeout(() => {
      db.close();
      process.exit(1);
    }, 10000).unref();
  }

  // 2. pranataru-server/src/events/subscribers.js (Baris 7-10)
    eventBus.on('reading:processed', async ({ reading }) => {
      try {
        wsService.broadcastNewReading(reading);
        await scoringService.computeAndSave(reading.location_id);
      } catch (err) {
        console.error(`[Event] Score update failed for ${reading?.location_id}:`, err.message);
      }
    });
  ```
- **Cara Verifikasi (Testing):**
  Hubungkan klien WebSocket, kirim sinyal `SIGINT` ke proses backend, dan pastikan `Server closed.` tercetak dalam waktu `< 1 detik`.

---

### [BUG-12] Celah Upload File Tanpa Validasi Lokasi/Magic Bytes di `photoRoutes.js` & `plantAdviceRoutes.js`, serta Kelemahan Pairing IoT (`Math.random()`, Unvalidated `code`) — [🟡 MEDIUM]
- **Lokasi:** `pranataru-server/src/routes/photoRoutes.js` (Baris 22–28, 62–74), `pranataru-server/src/routes/plantAdviceRoutes.js` (Baris 46–75, 94–110), `pranataru-server/src/services/iotService.js` (Baris 31–34, 120–140), & `pranataru-server/src/controllers/iotController.js` (Baris 23–49)
- **Deskripsi Masalah:**
  1. **Orphan File Upload & Spoofed MIME Type:** Pada `photoRoutes.js`, middleware `upload.single('photo')` menulis file langsung ke disk `uploads/photos/` **sebelum** mengecek apakah `req.params.id` ada di tabel `locations`! Selain itu, `fileFilter` hanya memeriksa `file.mimetype` dari header HTTP klien (yang mudah dipalsukan) dan menggunakan `path.extname(file.originalname)` apa adanya tanpa memvalidasi *magic bytes* gambar.
  2. **Endpoint AI Tanpa Rate Limiter:** `POST /api/v1/plant-advice` dan `POST /api/v1/plant-advice/llm` di `plantAdviceRoutes.js` tidak dipasangi `generalLimiter`, sehingga rentan terhadap serangan DoS yang membanjiri model CLIP/LLM.
  3. **Token Sesi IoT Menggunakan PRNG Non-Kriptografis (`Math.random()`):** Di `iotService.js` baris 31–34, fungsi `makeToken()` membuat token sesi autentikasi dengan `Math.random()`, bukan CSPRNG (`crypto.randomBytes`). Selain itu, `setPairCode` tidak memvalidasi bahwa `code` dari perangkat wajib berupa 6 digit angka, dan `pairWithCode` menerima `code` tanpa membatasi panjang input.
- **Skenario Reproduksi (Trigger):**
  1. Kirim `POST /api/v1/locations/lokasi-palsu-999/photos` berisi file dengan header `Content-Type: image/jpeg` dan nama `shell.html`.
  2. Meskipun lokasi tidak ada di database, file tetap tersimpan di disk `uploads/photos/` dan tercatat di tabel `location_photos`.
- **Analisis Akar Masalah (Root Cause):**
  Tidak adanya pengecekan eksistensi `location_id` sebelum penyimpanan file, penggunaan `Math.random()` untuk pembuatan token keamanan, dan absennya middleware rate limiter pada route proxy AI.
- **Solusi & Perbaikan Kode (Remediation):**
  *Kode Saat Ini (Bermasalah):*
  ```javascript
  // pranataru-server/src/services/iotService.js (Baris 31-34)
  function makeToken() {
    const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
    return 'tok_' + Array.from({ length: 32 }, () => chars[Math.floor(Math.random() * chars.length)]).join('');
  }
  ```
  *Kode Perbaikan (Solusi):*
  ```javascript
  // 1. pranataru-server/src/services/iotService.js (Baris 1 & 31-34)
  import crypto from 'crypto';

  function makeToken() {
    return 'tok_' + crypto.randomBytes(24).toString('base64url');
  }

  // 2. pranataru-server/src/routes/photoRoutes.js (Validasi lokasi & ekstensi aman)
  const MIME_TO_EXT = { 'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp' };
  // Di dalam handler POST /locations/:id/photos:
  const loc = locationService.findById(req.params.id);
  if (!loc) {
    if (req.file?.path) fs.unlink(req.file.path, () => {});
    throw new AppError('NOT_FOUND', 'Location not found', 404);
  }
  ```
- **Cara Verifikasi (Testing):**
  Uji `POST /api/v1/locations/non-existent/photos` dan pastikan mengembalikan HTTP `404` serta tidak meninggalkan file di direktori `uploads/photos/`.

---

### [BUG-13] Data Reading yang Sudah Di-invalidate (`is_valid = 0`) Masih Dihitung di `idwService.js`, Cache Rekomendasi Stale di `recommendationService.js`, dan `applyModifiers` Tidak Pernah Dipanggil di `assessService.js` — [🟡 MEDIUM]
- **Lokasi:** `pranataru-server/src/services/idwService.js` (Baris 9–19), `pranataru-server/src/services/recommendationService.js` (Baris 21–32), & `pranataru-server/src/services/assessService.js` (Baris 10, 67–99)
- **Deskripsi Masalah:**
  1. **Data Sensor Tidak Valid Masuk ke Interpolasi Spasial IDW:** Di `idwService.js` baris 9–19, subquery yang mengambil bacaan PM2.5 terbaru untuk setiap lokasi (`WHERE r2.location_id = l.id ORDER BY r2.recorded_at DESC LIMIT 1`) **tidak menyertakan klausa `AND r2.is_valid = 1`**. Akibatnya, bacaan anomali/rusak yang sudah ditandai tidak valid oleh sistem atau admin tetap digunakan untuk menginterpolasi polusi lokasi sekitarnya!
  2. **Cache Rekomendasi Tanaman Tidak Pernah Diperbarui:** Di `recommendationService.js` baris 21–23, `getOrCreate(locationId)` langsung mengembalikan rekomendasi lama dari database (`if (existing.length > 0) return existing;`) meskipun status prioritas lokasi telah berubah drastis dari `Rendah` menjadi `Tinggi` atau `area_type` telah di-override.
  3. **Fungsi `applyModifiers` Tidak Pernah Dipanggil:** Di `assessService.js` baris 10, `applyModifiers` di-import dari `./scoringService.js`, tetapi di dalam fungsi `assessPoint()` (baris 67–99) fungsi tersebut tidak pernah dipanggil.
- **Skenario Reproduksi (Trigger):**
  1. Masukkan bacaan sensor ekstrem (`pm25 = 499`) pada sebuah lokasi, lalu panggil `PATCH /api/v1/readings/:id/invalidate` untuk menandainya `is_valid = 0`.
  2. Panggil `idwService.estimatePm25(lat, lon)` untuk titik di dekatnya — nilai `499` yang sudah tidak valid tetap dipakai dalam perhitungan IDW!
- **Analisis Akar Masalah (Root Cause):**
  Hilangnya filter `AND r2.is_valid = 1` pada query SQL di `idwService.js` dan ketiadaan mekanisme invalidasi cache pada tabel `recommendations` saat skor lokasi diperbarui.
- **Solusi & Perbaikan Kode (Remediation):**
  *Kode Saat Ini (Bermasalah):*
  ```javascript
  // pranataru-server/src/services/idwService.js (Baris 9-19)
  const stmtLocationsWithLatestReading = db.prepare(`
    SELECT l.id, l.kota, l.lat, l.lon, r.pm25, r.recorded_at
    FROM locations l
    INNER JOIN readings r ON r.id = (
      SELECT r2.id FROM readings r2
      WHERE r2.location_id = l.id
      ORDER BY r2.recorded_at DESC LIMIT 1
    )
    WHERE r.recorded_at >= datetime('now', '-24 hours')
  `);
  ```
  *Kode Perbaikan (Solusi):*
  ```javascript
  // pranataru-server/src/services/idwService.js (Baris 9-20)
  const stmtLocationsWithLatestReading = db.prepare(`
    SELECT l.id, l.kota, l.lat, l.lon, r.pm25, r.recorded_at
    FROM locations l
    INNER JOIN readings r ON r.id = (
      SELECT r2.id FROM readings r2
      WHERE r2.location_id = l.id AND r2.is_valid = 1
      ORDER BY r2.recorded_at DESC LIMIT 1
    )
    WHERE r.is_valid = 1 AND r.recorded_at >= datetime('now', '-24 hours')
  `);
  ```
- **Cara Verifikasi (Testing):**
  Invalidate bacaan terakhir sebuah lokasi dan pastikan `estimatePm25` hanya mengambil bacaan valid terakhir (`is_valid = 1`).

---

### [BUG-14] Crash `parse_args` pada Nilai Env Kosong di `pranataru_gateway.py` & Bug Dropdown `MapSearchBox.jsx` Terbuka Kembali Setelah Lokasi Dipilih — [🟡 MEDIUM]
- **Lokasi:** `hardware/pranataru_gateway.py` (Baris 1966–2038, 2168–2173) & `pranataru-fe/src/components/MapSearchBox.jsx` (Baris 21–53)
- **Deskripsi Masalah:**
  1. Di `hardware/pranataru_gateway.py` baris 1966–2038, `parse_args()` menggunakan `os.getenv("PRANATARU_...", default)` secara langsung di dalam `type=int` / `type=float` (misalnya `default=int(os.getenv("PRANATARU_BAUDRATE", str(DEFAULT_BAUDRATE)))`). Jika pengguna menyunting `config.env` dan membiarkan variabel kosong (contoh: `PRANATARU_BAUDRATE=` atau `PRANATARU_DEFAULT_LAT=`), `os.getenv` mengembalikan string kosong `""` dan `int("")` / `float("")` langsung melempar `ValueError: invalid literal for int() with base 10: ''` sebelum daemon sempat menyala. Selain itu, pada baris 2168, `apply_runtime_args` hanya memperbarui `BAUDRATE` jika `args.baudrate != DEFAULT_BAUDRATE`, sehingga jika `config.env` dimuat setelah import modul dengan nilai `9600`, nilai `BAUDRATE` global tidak sinkron.
  2. Di `pranataru-fe/src/components/MapSearchBox.jsx` baris 49–53, ketika pengguna memilih hasil pencarian lokasi (`handleSelect`), kode memanggil `setQuery(item.display_name.split(',')[0])` dan `setIsOpen(false)`. Namun perubahan state `query` tersebut memicu `useEffect` pencarian (baris 21–43) yang setelah debounce 400ms melakukan fetch ke Nominatim dan memanggil `setIsOpen(true)` kembali! Akibatnya dropdown pencarian muncul lagi menutupi peta meskipun pengguna sudah memilih lokasi.
- **Skenario Reproduksi (Trigger):**
  1. Ketik `"Denpasar"` pada kotak pencarian peta (`MapSearchBox`), lalu klik salah satu hasil yang muncul.
  2. Dropdown menutup sejenak, lalu 400ms kemudian terbuka kembali secara otomatis.
- **Analisis Akar Masalah (Root Cause):**
  Fungsi `handleSelect` mengubah state `query` tanpa memberi tanda (flag ref) bahwa perubahan `query` berasal dari pemilihan item, bukan ketikan baru pengguna.
- **Solusi & Perbaikan Kode (Remediation):**
  *Kode Saat Ini (Bermasalah):*
  ```jsx
  // pranataru-fe/src/components/MapSearchBox.jsx (Baris 21-53)
    useEffect(() => {
      if (!query || query.trim().length < 3) {
        setResults([]);
        setIsOpen(false);
        return;
      }
      const timer = setTimeout(async () => {
        // ... fetch Nominatim ...
        setResults(data);
        setIsOpen(true);
      }, 400);
      return () => clearTimeout(timer);
    }, [query]);

    const handleSelect = (item) => {
      setQuery(item.display_name.split(',')[0]);
      setIsOpen(false);
      onSelectLocation(parseFloat(item.lat), parseFloat(item.lon), item.display_name);
    };
  ```
  *Kode Perbaikan (Solusi):*
  ```jsx
  // pranataru-fe/src/components/MapSearchBox.jsx
    const skipNextSearchRef = useRef(false);

    useEffect(() => {
      if (skipNextSearchRef.current) {
        skipNextSearchRef.current = false;
        return;
      }
      if (!query || query.trim().length < 3) {
        setResults([]);
        setIsOpen(false);
        return;
      }
      const timer = setTimeout(async () => {
        // ... fetch Nominatim ...
        setResults(data);
        setIsOpen(true);
      }, 400);
      return () => clearTimeout(timer);
    }, [query]);

    const handleSelect = (item) => {
      skipNextSearchRef.current = true;
      setQuery(item.display_name.split(',')[0]);
      setIsOpen(false);
      onSelectLocation(parseFloat(item.lat), parseFloat(item.lon), item.display_name);
    };
  ```
- **Cara Verifikasi (Testing):**
  Ketik nama kota di `MapSearchBox`, pilih satu item dari dropdown, tunggu 1 detik, dan pastikan dropdown tetap tertutup.

---

### [BUG-15] Dead State `gpsEnabled` di `PlantAdvisorCard.jsx`, Komponen Tidak Terpakai & Modal Tutorial Tanpa Persistensi di `App.jsx`, serta CSV Formula Injection di `exportService.js` — [🔵 LOW]
- **Lokasi:** `pranataru-fe/src/components/PlantAdvisorCard.jsx` (Baris 55, 115, 297–303), `pranataru-fe/src/App.jsx` (Baris 7, 11, 16, 22–28), & `pranataru-server/src/services/exportService.js` (Baris 3–10)
- **Deskripsi Masalah:**
  1. Di `PlantAdvisorCard.jsx` baris 55, state `const [gpsEnabled, setGpsEnabled] = useState(!!lat);` hanya diinisialisasi saat mount pertama. Jika prop `lat` baru tersedia setelah komponen di-render, `gpsEnabled` tetap `false` dan `setGpsEnabled` tidak pernah dipanggil di mana pun.
  2. Di `App.jsx` baris 7, 11, 16, 22–28: komponen `SummaryCards` dan `ContextualHelp` di-import namun tidak pernah dirender; state `summary`, `forceHelp`, dan `hideBanner` tidak pernah dipakai di JSX; serta `showTutorial` selalu diinisialisasi `true` tanpa menyimpan status ke `localStorage`, sehingga modal tutorial selalu muncul setiap kali halaman di-refresh.
  3. Di `pranataru-server/src/services/exportService.js` baris 3–10, fungsi `escapeCsv(val)` tidak menetralkan karakter awal formula spreadsheet (`=`, `+`, `-`, `@`). Jika terdapat nama kota/reasoning yang diawali karakter tersebut, file CSV yang diunduh dari `/api/v1/export` berisiko memicu *CSV Formula Injection* saat dibuka di Excel/ Google Sheets.
- **Skenario Reproduksi (Trigger):**
  1. Tutup modal tutorial di Dashboard, lalu tekan `F5` (refresh browser) — modal tutorial selalu muncul kembali.
- **Analisis Akar Masalah (Root Cause):**
  State `showTutorial` tidak membaca/menulis kunci persistensi di `localStorage`, dan `escapeCsv` hanya mengecek koma, kutip ganda, serta newline.
- **Solusi & Perbaikan Kode (Remediation):**
  *Kode Saat Ini (Bermasalah):*
  ```javascript
  // pranataru-server/src/services/exportService.js (Baris 3-10)
  function escapeCsv(val) {
    if (val == null) return '';
    const str = String(val);
    if (str.includes(',') || str.includes('"') || str.includes('\n')) {
      return `"${str.replace(/"/g, '""')}"`;
    }
    return str;
  }
  ```
  *Kode Perbaikan (Solusi):*
  ```javascript
  // 1. pranataru-server/src/services/exportService.js (Baris 3-12)
  function escapeCsv(val) {
    if (val == null) return '';
    let str = String(val);
    if (/^[=+\-@]/.test(str)) {
      str = `'${str}`;
    }
    if (str.includes(',') || str.includes('"') || str.includes('\n')) {
      return `"${str.replace(/"/g, '""')}"`;
    }
    return str;
  }
  ```
  ```jsx
  // 2. pranataru-fe/src/App.jsx (Baris 22-28)
    const [showTutorial, setShowTutorial] = useState(
      () => localStorage.getItem('pranataru_tutorial_seen') !== 'true'
    );
    const closeTutorial = () => {
      localStorage.setItem('pranataru_tutorial_seen', 'true');
      setShowTutorial(false);
    };
  ```
- **Cara Verifikasi (Testing):**
  Tutup modal tutorial, muat ulang halaman browser, dan pastikan modal tidak muncul lagi secara otomatis kecuali tombol bantuan diklik.

---

## 4. Peta Jalan Perbaikan (Action Plan Prioritas)

1. **Fase Darurat (Immediate Hotfix — Wajib Diperbaiki Hari Ini):**
   - **[BUG-01]** Perbaiki reset `PRAGMA foreign_keys = ON` pasca `sqlDb.export()`, terapkan atomic file write (`tmp` + `renameSync`), dan dukung nested transaction dengan `SAVEPOINT` pada `pranataru-server/src/database/connection.js`.
   - **[BUG-02]** Perbaiki crash `TypeError` pada `confidence_scorer.py` dan `AttributeError` pada `orchestrator.py` agar endpoint `/api/v1/predict` kembali berfungsi.
   - **[BUG-03]** Hapus/masking eksposur plaintext `api_key` perangkat IoT pada `pranataru-server/src/services/deviceService.js`.
   - **[BUG-04]** Keluarkan `heading`, `userPos`, dan `assessData` dari dependency array `useEffect` socket/polling di `pranataru-fe/src/components/KompasPage.jsx` menggunakan `useRef` untuk menghentikan badai request.
   - **[BF-01]** Tambahkan definisi `getSourcesForPlant`, import `Lightbulb`, dan sesuaikan properti modal detail tanaman di `pranataru-fe/src/components/PlantAdvisorCard.jsx`.

2. **Fase Stabilisasi Fitur (Pemulihan Fitur Mati & Integrasi Antar-Modul):**
   - **[BF-02] & [BUG-06]** Hubungkan kembali `onSelect` di `MapView.jsx` dan `LocationList` agar `DetailPanel` dapat diakses, serta hentikan pengosongan `green_priority_score` setiap 10 detik di `App.jsx`.
   - **[BF-03] & [BF-06]** Perbaiki pembacaan `localStorage` `'pranataru_iot_session'` (parse JSON `sessionToken`), dukung sensor mikroklimat Arduino, dan izinkan pengiriman gambar di `ChatbotPage.jsx` & `chatbot.py`.
   - **[BF-04] & [BUG-05]** Perbarui `hardware/install_pi.sh` agar menginstal aturan sudoers `/etc/sudoers.d/pranataru-shutdown` dan hapus `timer.unref()` pada `waitForShutdownAck` di `iotService.js` agar seluruh unit test lulus.
   - **[BF-05], [BF-07], [BF-08], [BF-09]** Hapus hardcode path `/home/lero/...` pada `classifier.py`, tambahkan tombol kembali ke 2D di `CesiumView.jsx`, tambahkan subscriber `ndvi:fetched`, dan perbaiki ID asset GEE Hansen (`v1_11`) serta rentang tanggal VIIRS di `gee_service.py`.
   - **[BUG-07], [BUG-08], [BUG-09], [BUG-10]** Bungkus inferensi sinkron ML dengan `asyncio.to_thread`, perbaiki penanganan error stream SSE `analyzeLlm`, perbaiki fallback `0.0°C` LST GEE, dan pisahkan listener `deviceorientationabsolute` dari `deviceorientation`.

3. **Fase Refactoring & Pencegahan (Keamanan, Kualitas Data & Automated Testing):**
   - **[BUG-11], [BUG-12], [BUG-13], [BUG-14], [BUG-15]** Gunakan `crypto.randomBytes` untuk token sesi IoT, validasi eksistensi lokasi sebelum menyimpan upload foto, tambahkan filter `is_valid = 1` pada query interpolasi `idwService.js`, perbaiki graceful shutdown `io.close()`, dan amankan ekspor CSV dari formula injection.
   - Tambahkan *contract test* otomatis antara skema Pydantic `pranataru-ai`, respons `pranataru-server`, dan komponen React `pranataru-fe`, serta integrasikan `npm test` dan `pytest` ke dalam pipeline CI sebelum deployment.

