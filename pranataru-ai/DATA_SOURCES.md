# Data Sources — PranaTaru

## 1. Stasiun Pemantauan

15 stasiun pemantauan kualitas udara di seluruh Indonesia.
Sumber: Data stasiun ISPU BMKG (https://ispu.bmkg.go.id/).

## 2. Data PM2.5

**Sumber:** BMKG ISPU (Indeks Standar Pencemar Udara)
- Portal: https://ispu.bmkg.go.id/
- Data historis dari stasiun di 15 kota
- Format: Konsentrasi PM2.5 harian (µg/m³)

**Untuk akses real-time:**
- API BMKG membutuhkan registrasi (dataonline.bmkg.go.id)
- Implementasi saat ini menggunakan data sintetis berdasarkan distribusi real dari laporan BMKG

## 3. Data NDVI

**Sumber:** Google Earth Engine — Sentinel-2 MSI
- Koordinat stasiun BMKG → crop NDVI dari Sentinel-2
- Resolusi: 10m
- Frekuensi: Setiap 5 hari (tergantung tutupan awan)

**Akses GEE:**
```bash
pip install earthengine-api
earthengine authenticate
python3 training/fetch_gee_ndvi.py
```

Saat ini fallback ke nilai pre-computed per kota.

## 4. Augmentasi

Data real BMKG terbatas (ratusan baris). Ditambah synthetic data (100K samples)
dengan distribusi yang mencerminkan pola ISPU Indonesia.

## 5. Model

Random Forest (scikit-learn) dilatih dari data real + augmentasi.
R²: 0.98 pada test set.
