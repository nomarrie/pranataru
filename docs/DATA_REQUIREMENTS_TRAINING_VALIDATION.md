# PranaTaru Data Requirements, Training, and Validation Guide

Status dokumen: planning operasional.

Tujuan dokumen ini adalah menjawab pertanyaan: setelah data ditemukan, apa yang harus ditaruh, bagaimana formatnya, apa yang dicari, lalu langkah berikutnya sampai model bisa dievaluasi dengan jujur.

## Short Answer

Ya, alurnya benar:

1. Kumpulkan data lapangan dan referensi.
2. Taruh data ke template/folder yang jelas.
3. Import ke database/dataset training.
4. Train ulang scoring model.
5. Evaluasi hasil model.
6. Validasi manual dengan manusia/ahli.
7. Baru naikkan status dari demo ke pilot.

Tapi sistem belum bisa disebut production-ready hanya karena data sudah ada. Data harus bersih, label harus konsisten, model harus diuji di data yang tidak ikut training, dan rekomendasi tanaman/CO2 harus punya bukti sumber.

## Data Yang Wajib Disiapkan

### 1. Lokasi + Label Prioritas Hijau

Ini adalah data paling penting untuk scoring.

Yang dikumpulkan:

| Field | Isi |
|---|---|
| `location_id` | ID unik lokasi |
| `name` | Nama lokasi |
| `lat` / `lon` | Koordinat |
| `area_type` | `urban`, `pantai`, `desa`, `hotel`, `hutan`, atau `unknown` |
| `priority_label` | `Rendah`, `Sedang`, atau `Tinggi` |
| `label_reason` | Alasan manusia memberi label |
| `validated_by` | Nama orang/validator |
| `validated_at` | Tanggal validasi |
| `notes` | Catatan tambahan |

Template:

```text
data/location_labels_template.csv
```

Cara ngisi:

- Ini bukan foto.
- Ini adalah penilaian manual per lokasi.
- Datangi/cek satu lokasi, lihat kondisi lingkungan, PM2.5, NDVI, kepadatan, panas, minim pohon, dan kebutuhan penghijauan.
- Beri label:
  - `Tinggi`: butuh intervensi hijau segera.
  - `Sedang`: perlu ditingkatkan, tapi tidak kritis.
  - `Rendah`: kondisi relatif aman/hijau.

Minimum untuk pilot:

- 20-50 lokasi.
- Lebih bagus 100+ lokasi.
- Tiap kategori harus ada contoh, jangan semua `Tinggi`.

Keyword pencarian data pendukung:

- `kepadatan penduduk Bali BPS kecamatan csv`
- `ruang terbuka hijau Bali dataset`
- `tutupan lahan Bali shapefile`
- `KLHK tutupan lahan Bali`
- `BIG batas administrasi Bali GeoJSON`
- `urban heat island Bali`
- `PM2.5 Bali monitoring`

Sumber yang mungkin:

- BPS untuk kepadatan penduduk.
- Ina-Geoportal/BIG untuk batas administrasi.
- KLHK untuk tutupan lahan jika tersedia.
- Google Earth Engine/Sentinel/MODIS untuk NDVI dan suhu permukaan.
- Sensor PranaTaru sendiri untuk PM2.5.

### 2. Foto Lokasi Berlabel

Ini dipakai untuk validasi vision/photo classifier dan Plant Advisor.

Yang dikumpulkan:

| Field | Isi |
|---|---|
| `photo_id` | ID unik foto |
| `location_id` | Lokasi tempat foto diambil |
| `file_path` | Path file foto |
| `area_type` | Tipe area dari manusia |
| `soil` | Kondisi tanah |
| `sunlight` | Kondisi cahaya |
| `moisture` | Kondisi kelembaban visual |
| `ground` | Permukaan tanah/lahan |
| `labeler` | Nama pemberi label |
| `confidence` | Keyakinan labeler, misal `0.80` |
| `notes` | Catatan |

Template:

```text
data/field_photos_labels_template.csv
```

Cara foto:

- Ambil 3-5 foto per lokasi.
- Foto harus memperlihatkan tanah, vegetasi, permukaan, dan konteks sekitar.
- Jangan cuma foto langit atau objek kecil.
- Ambil dari beberapa sudut.
- Simpan file foto di folder yang konsisten, misalnya:

```text
data/field_photos/location-001/photo-001.jpg
data/field_photos/location-001/photo-002.jpg
```

Contoh label manual:

| Label | Contoh Isi |
|---|---|
| `area_type` | `urban` |
| `soil` | `dry barren soil with no vegetation` |
| `sunlight` | `direct bright sunlight shining on ground` |
| `moisture` | `dry soil` |
| `ground` | `mostly bare ground` |

Minimum untuk pilot:

- 60-150 foto dari 20-50 lokasi.
- Minimal ada variasi urban, pantai, desa, hotel, dan hutan.

Keyword pencarian jika perlu dataset pembanding:

- `urban green space image dataset`
- `land use scene classification dataset`
- `soil moisture visual image dataset`
- `remote sensing land cover image dataset`
- `environmental scene classification dataset`
- `Indonesia land cover photo dataset`

Catatan jujur:

- Dataset online boleh membantu pretraining/evaluasi umum.
- Tapi untuk akurasi lokal Bali, tetap paling kuat adalah foto lapangan sendiri yang diberi label manual.

### 3. Katalog Tanaman + Evidence

Ini dipakai untuk Plant Advisor. Tanpa katalog yang benar, rekomendasi tanaman akan terlihat pintar tapi belum bisa dipertanggungjawabkan.

Yang dikumpulkan:

| Field | Isi |
|---|---|
| `plant_id` | ID unik tanaman |
| `nama` | Nama lokal |
| `nama_latin` | Nama ilmiah |
| `gbif_taxon_key` | ID taksonomi dari GBIF jika ada |
| `category` | `peneduh`, `hias`, `buah`, `herbal`, dll |
| `area` | Cocok untuk area apa |
| `sun` | Kebutuhan cahaya |
| `soil` | Jenis tanah cocok |
| `moisture` | Kelembaban cocok |
| `water_need` | `low`, `medium`, atau `high` |
| `root_risk` | Risiko akar merusak bangunan |
| `invasive_risk` | Risiko invasif |
| `co2_min` / `co2_max` | Estimasi range serapan CO2 |
| `co2_methodology` | Cara angka CO2 dihitung |
| `source_url` | Link sumber |
| `evidence_level` | `draft`, `literature`, `expert_reviewed` |
| `validated_by` | Nama validator |

Template:

```text
data/plant_evidence_template.csv
```

Cara mulai:

- Jangan langsung cari ratusan tanaman.
- Mulai dari 30-50 tanaman paling relevan untuk Bali.
- Prioritaskan tanaman lokal, tahan panas, mudah dirawat, dan aman dekat bangunan.
- Setiap tanaman harus punya minimal 1 sumber untuk taksonomi/nama latin dan 1 sumber untuk suitability/perawatan.

Keyword pencarian:

- `tanaman lokal Bali penghijauan`
- `tanaman peneduh Bali nama latin`
- `tanaman tahan kering Indonesia nama latin`
- `tanaman pekarangan Bali kebutuhan air`
- `tanaman pantai tahan garam Indonesia`
- `tanaman invasif Indonesia KLHK`
- `agroforestry tree species Indonesia carbon sequestration`
- `tropical urban tree carbon sequestration kg CO2 year`
- `Plumeria rubra water requirement sun soil`
- `Samanea saman root risk urban planting`

Sumber yang bisa dipakai:

- GBIF untuk validasi nama ilmiah dan taxon key.
- Plants of the World Online/Kew untuk taksonomi tambahan.
- Publikasi kampus/jurnal untuk kebutuhan tumbuh dan CO2.
- Dokumen pemerintah/penyuluhan pertanian untuk tanaman lokal.
- Ahli pertanian/kehutanan lokal untuk final review.

Catatan:

- GBIF membuktikan spesies/observasi, bukan otomatis membuktikan tanaman cocok ditanam di lokasi tertentu.
- Untuk production, field `source_url`, `evidence_level`, dan `validated_by` wajib diisi.

### 4. Metodologi CO2

Ini dipakai untuk estimasi dampak, bukan untuk klaim absolut.

Yang dibutuhkan:

| Data | Fungsi |
|---|---|
| Spesies tanaman | Menentukan estimasi biomass/pertumbuhan |
| Umur/tahap tanaman | Bibit, muda, dewasa |
| Diameter/tinggi jika ada | Untuk rumus allometric |
| Survival rate | Persentase tanaman yang diperkirakan hidup |
| Maintenance assumption | Penyiraman/perawatan |
| Range CO2 | `min`, `expected`, `max` |
| Source methodology | Link/paper/metode |

Rekomendasi pendekatan:

- Untuk demo/pilot awal: gunakan range estimasi per spesies/tanaman per tahun.
- Untuk production: gunakan metode allometric berbasis diameter/tinggi atau metodologi resmi yang disetujui ahli.
- Jangan tampilkan satu angka pasti tanpa range dan asumsi.

Keyword pencarian:

- `allometric equation tropical tree carbon sequestration Indonesia`
- `carbon sequestration urban trees tropical species`
- `IPCC biomass carbon calculation tree`
- `aboveground biomass equation tropical tree DBH height`
- `kg CO2 per tree per year tropical`
- `carbon stock estimation urban trees Indonesia`

Yang tidak wajib untuk tahap awal:

- Hardware khusus CO2.
- Sensor CO2 langsung.

Yang lebih realistis:

- Ukur/estimasi diameter batang dan tinggi tanaman saat monitoring lanjutan.
- Simpan survival rate dan umur tanam.
- Hitung ulang estimasi setiap periode.

## Data Online Yang Bisa Diambil Sistem

Data berikut idealnya tidak kamu isi manual satu-satu. Sistem sudah punya jalur awal untuk mengambil atau mem-proxy sebagian data ini.

| Data | Sumber | Status |
|---|---|---|
| NDVI | Google Earth Engine, Sentinel/MODIS | Sudah ada jalur GEE |
| LST/suhu permukaan | Google Earth Engine/MODIS | Sudah ada jalur layer |
| NO2 | Google Earth Engine/Sentinel-5P | Sudah ada jalur layer |
| Weather | NASA POWER | Sudah ada endpoint eksternal |
| Air quality modelled | Open-Meteo | Sudah ada endpoint eksternal |
| Air quality public station | OpenAQ | Sudah ada endpoint eksternal, coverage bisa sparse |
| Plant taxonomy | GBIF | Sudah ada endpoint eksternal |

Dokumen detail:

```text
docs/PRODUCTION_DATA_SOURCES.md
```

## Folder Yang Disarankan

```text
data/
  location_labels_template.csv
  field_photos_labels_template.csv
  plant_evidence_template.csv
  field_photos/
    location-001/
      photo-001.jpg
      photo-002.jpg
    location-002/
      photo-001.jpg
```

Kalau data asli sudah mulai banyak, sebaiknya jangan edit template langsung. Buat file baru:

```text
data/location_labels_real.csv
data/field_photos_labels_real.csv
data/plant_evidence_real.csv
```

## Quality Rules

Sebelum training, cek ini:

- Koordinat valid dan berada di area target.
- `priority_label` hanya `Rendah`, `Sedang`, atau `Tinggi`.
- `area_type` konsisten dengan enum sistem.
- Setiap `location_id` di foto harus ada di data lokasi.
- Setiap `file_path` foto benar-benar ada.
- Foto buram/gelap ekstrem diberi catatan atau tidak dipakai.
- Plant catalog punya `nama_latin`.
- Plant catalog punya `source_url`.
- CO2 tidak berupa klaim tunggal tanpa metodologi.

## Setelah Data Masuk, Next Step

### Step 1. Import Data

Yang perlu dibangun/dijalankan:

- Import `location_labels_real.csv` ke database.
- Import metadata foto ke database/dataset.
- Import `plant_evidence_real.csv` ke catalog tanaman.
- Fetch/cache data eksternal untuk tiap lokasi.

Output yang diharapkan:

- Semua lokasi punya label manual.
- Sebagian besar lokasi punya foto.
- Plant Advisor memakai katalog real, bukan demo catalog.

### Step 2. Build Training Dataset

Gabungkan:

- Sensor PM2.5.
- NDVI/GEE.
- Weather NASA POWER.
- Air quality external jika ada.
- Area type manual/vision.
- Label prioritas manual.

Target model:

```text
priority_label / green_priority_score
```

Catatan:

- Kalau label manual cuma kategori, model bisa dilatih sebagai classifier.
- Kalau ada score angka 0-100 dari validator, model bisa tetap regressor.
- Untuk PranaTaru saat ini, pendekatan paling enak adalah tetap scoring 0-100, lalu bucket ke `Rendah/Sedang/Tinggi`.

### Step 3. Retrain Champion Model

Model yang dibandingkan:

- HistGradientBoostingRegressor
- RandomForestRegressor
- ExtraTreesRegressor
- Opsional nanti: LightGBM, XGBoost, CatBoost

Yang penting bukan nama modelnya, tapi hasil validasinya.

Output:

```text
pranataru-ai/app/models/model.pkl
pranataru-ai/app/models/metadata.json
pranataru-ai/app/models/leaderboard.json
```

### Step 4. Evaluate

Minimal evaluasi:

- MAE untuk score 0-100.
- RMSE untuk error besar.
- Accuracy bucket `Rendah/Sedang/Tinggi`.
- Recall untuk kategori `Tinggi`.
- Confusion matrix.
- Daftar contoh prediksi yang salah.

Kenapa recall `Tinggi` penting:

- Kalau lokasi benar-benar kritis tapi model bilang aman, itu risiko besar.
- Untuk PranaTaru, false negative pada area prioritas tinggi lebih bahaya daripada false positive.

### Step 5. Validate With Humans

Validasi yang perlu:

- Review 10-20 hasil scoring oleh manusia/ahli.
- Review rekomendasi tanaman.
- Review estimasi CO2 dan wording klaim.
- Review apakah foto classifier masuk akal.

Output:

- Catatan model mana yang salah.
- Label mana yang perlu diperbaiki.
- Tanaman mana yang perlu dihapus/ditandai berisiko.

### Step 6. Update Product Status

Gunakan status ini:

| Status | Syarat |
|---|---|
| Demo | Data sebagian synthetic/demo, belum validasi lapangan |
| Pilot | Ada 20-50 lokasi real, foto berlabel, evaluasi model, provenance jelas |
| Public beta | Ada 100+ lokasi, validasi lintas area, monitoring error, SOP human review |
| Production/ministry-grade | Ada audit data, metodologi resmi, keamanan, deployment production, monitoring, dan review ahli |

## Apa Yang Belum Bisa Dianggap Ready

Belum production-ready kalau:

- Data training masih synthetic/bootstrap.
- Foto lokal belum berlabel.
- Plant catalog masih demo.
- CO2 belum punya metodologi/sumber.
- Belum ada holdout test set.
- Belum ada review manusia/ahli.
- Belum ada dokumentasi batasan sistem di UI/report.

## Summary

Yang perlu kamu cari bukan cuma "dataset besar", tapi empat jenis evidence:

1. Lokasi real dengan label prioritas manual.
2. Foto lokasi real dengan label kondisi visual.
3. Katalog tanaman real dengan sumber dan risiko.
4. Metodologi CO2 yang punya asumsi/range.

Setelah itu, pekerjaan berikutnya adalah membuat pipeline:

```text
CSV/foto masuk -> validasi data -> import -> build training dataset -> train champion model -> evaluate -> human review -> update model/catatan
```

Kalau empat data itu sudah siap, PranaTaru belum otomatis production-ready, tapi sudah punya bahan yang benar untuk naik dari demo ke pilot yang bisa diuji serius.
