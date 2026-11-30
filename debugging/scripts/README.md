# Debug And Data-Prep Scripts

Script di folder ini dipindahkan dari root/runtime tree agar struktur project
lebih bersih untuk production sharing.

## Struktur

- `api/`
  Smoke/manual scripts untuk endpoint lokal.
- `llm/`
  Smoke/manual scripts untuk LLM lokal.
- `gee/`
  Smoke/manual scripts untuk Google Earth Engine.
- `data-prep/`
  Script ekstraksi/transformasi katalog tanaman dan gambar.

Script ini bukan bagian runtime production. Jalankan dari root repo jika script
masih mengasumsikan path lama relatif terhadap project.

