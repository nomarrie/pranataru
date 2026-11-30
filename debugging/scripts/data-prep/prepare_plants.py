import os
import re
import json
import random

def get_area_type(text):
    text = text.lower()
    if any(k in text for k in ["pantai", "laut", "pesisir", "pasir", "garam", "abrasi", "mangrove"]):
        return "pantai"
    if any(k in text for k in ["hutan", "danau", "konservasi", "rimba", "gunung"]):
        return "hutan"
    if any(k in text for k in ["kota", "jalan", "taman", "rth", "polusi", "kendaraan", "kampus", "perkotaan"]):
        return "kota"
    if any(k in text for k in ["desa", "sawah", "tegalan", "pekarangan", "kebun"]):
        return "desa"
    return "kota"  # Default fallback jika tidak ada kata kunci yang cocok

def get_score(text):
    # Skor dasar acak antara 75-85
    score = random.randint(75, 85)
    text = text.lower()
    
    # Tambah skor jika memiliki khasiat/fungsi yang sangat baik
    if any(k in text for k in ["menyerap polutan", "menyerap polusi", "co2", "menyerap timbal"]):
        score += 10
    if any(k in text for k in ["peneduh", "estetika", "indah", "ekonomi", "obat", "herbal"]):
        score += 5
        
    # Kurangi skor jika memiliki risiko
    if any(k in text for k in ["berbahaya", "patah", "jatuh", "racun", "merusak", "ilmu hitam", "negatif"]):
        score -= 10
        
    # Pastikan skor tetap di rentang 50 - 99
    return min(99, max(50, score))

def parse_main_info():
    # Pastikan file dibaca dari path yang benar
    file_path = os.path.join('jurnal', 'main_info.txt')
    if not os.path.exists(file_path):
        print(f"File {file_path} tidak ditemukan!")
        return

    with open(file_path, 'r', encoding='utf-8') as f:
        text = f.read()

    plants = []
    # Pecah teks berdasarkan header jurnal
    parts = re.split(r'(informasi dari ".*?")', text)
    
    current_journal = "Unknown Journal"
    current_pdf = ""
    
    for part in parts:
        part = part.strip()
        if not part: 
            continue
            
        if part.startswith('informasi dari "'):
            # Ekstrak nama file PDF
            match = re.search(r'"(.*?\.pdf)"', part)
            if match:
                current_pdf = match.group(1)
                # Buat nama jurnal lebih pendek (hapus .pdf)
                current_journal = current_pdf.replace('.pdf', '').strip()
        else:
            # Ambil baris tabel markdown
            rows = [ln for ln in part.split('\n') if ln.strip().startswith('|') and '---' not in ln]
            for row in rows:
                # Abaikan baris header tabel
                if re.match(r'\|\s*(No|Tanaman)\s*\|', row, re.I): 
                    continue
                
                cells = [c.strip() for c in row.split('|') if c.strip()]
                if not cells: 
                    continue
                
                nama = ""
                latin = ""
                lingkungan = ""
                penjelasan = ""
                
                # Deteksi format tabel berdasarkan jumlah kolom
                if len(cells) == 7: 
                    # Tabel Jurnal Hutan Lestari (Tanaman, Nama Latin, Habitus, Habitat, Adaptasi, Manfaat, Data Iklim)
                    nama = cells[0]
                    latin = cells[1]
                    lingkungan = cells[3]
                    penjelasan = f"{cells[4]}. Manfaat: {cells[5]}."
                elif len(cells) >= 5: 
                    # Tabel jurnal lain (No, Nama Lokal, Nama Ilmiah, Lingkungan, Penjelasan)
                    nama = cells[1]
                    latin = cells[2]
                    lingkungan = cells[3]
                    penjelasan = cells[4]
                else:
                    continue
                
                # Bersihkan data jika nama kosong atau berupa strip "-"
                if nama == "-" or not nama or "Tidak disebutkan" in nama:
                    continue
                    
                # Bersihkan nama (hapus angka jika ada yang menempel)
                nama = re.sub(r'^\d+\s*', '', nama).strip()
                
                # Tentukan kategori dan skor
                gabungan_teks = lingkungan + " " + penjelasan
                area = get_area_type(gabungan_teks)
                skor = get_score(gabungan_teks)
                
                plants.append({
                    "nama": nama,
                    "namaLatin": latin if latin != "-" else "",
                    "area_type": area,
                    "skor": skor,
                    "lingkungan": lingkungan,
                    "penjelasan": penjelasan,
                    "jurnal": current_journal,
                    "pdf": current_pdf
                })
    
    # Hapus duplikat berdasarkan nama tanaman (ambil skor tertinggi)
    unik_plants = {}
    for p in plants:
        k = p['nama'].lower()
        if k not in unik_plants or p['skor'] > unik_plants[k]['skor']:
            unik_plants[k] = p
            
    final_plants = list(unik_plants.values())
    
    # Simpan ke JSON baru
    output_path = os.path.join('jurnal', 'plants_structured.json')
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(final_plants, f, indent=2, ensure_ascii=False)
        
    print(f"✅ Selesai! Berhasil mengekstrak {len(final_plants)} tanaman unik dari jurnal.")
    print(f"📁 Data telah disimpan dalam format JSON di: {output_path}")

if __name__ == '__main__':
    parse_main_info()
