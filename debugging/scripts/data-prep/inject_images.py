import os
import json
import re
import difflib

def parse_link_gambar(filepath):
    """
    Membaca file link gambar.txt dan mengekstrak mapping nama -> URL.
    Menangani URL yang ada di baris yang sama maupun di baris berikutnya.
    """
    links = {}
    current_name = None
    
    if not os.path.exists(filepath):
        print(f"File {filepath} tidak ditemukan.")
        return links
        
    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            
            # Jika baris dimulai dengan http, ini milik nama sebelumnya
            if line.startswith("http"):
                if current_name:
                    links[current_name] = line
                    current_name = None
                continue
            
            # Cocokkan format "1. Nama Tanaman(Latin) http..." atau tanpa http
            match = re.search(r'^\d+\.\s*(.*?)(?:\(.*?\))?\s*(http.*)?$', line)
            if match:
                name = match.group(1).strip().lower()
                url = match.group(2)
                
                # Bersihkan nama jika masih ada yang menempel
                name = name.split('(')[0].strip()
                
                if url:
                    links[name] = url.strip()
                    current_name = None
                else:
                    current_name = name
                    
    return links

def get_local_files_map(directory):
    """
    Mengambil daftar file lokal dan membuat dictionary untuk fuzzy matching.
    """
    if not os.path.exists(directory):
        print(f"Direktori {directory} tidak ditemukan.")
        return {}, []
        
    local_files = os.listdir(directory)
    
    # map: "nama ternormalisasi" -> "nama file asli"
    files_map = {}
    normalized_names = []
    
    for f in local_files:
        if not (f.lower().endswith('.jpg') or f.lower().endswith('.jpeg') or f.lower().endswith('.png') or f.lower().endswith('.webp')):
            continue
            
        # Ambil nama tanpa ekstensi, ubah dash/underscore jadi spasi
        name_only = os.path.splitext(f)[0].lower()
        norm_name = name_only.replace('-', ' ').replace('_', ' ')
        
        files_map[norm_name] = f
        normalized_names.append(norm_name)
        
    return files_map, normalized_names

def find_image(plant_name, links_dict, local_map, local_names_list):
    """
    Mencari gambar dengan prioritas:
    1. File lokal (fuzzy matching)
    2. Link di txt (fuzzy matching)
    3. Null
    """
    plant_name_norm = plant_name.lower()
    
    # 1. Cek file lokal
    matches_local = difflib.get_close_matches(plant_name_norm, local_names_list, n=1, cutoff=0.7)
    if matches_local:
        matched_norm = matches_local[0]
        original_filename = local_map[matched_norm]
        return f"/images/tanaman/{original_filename}", "lokal"
        
    # 2. Cek link txt
    links_names = list(links_dict.keys())
    matches_link = difflib.get_close_matches(plant_name_norm, links_names, n=1, cutoff=0.7)
    if matches_link:
        matched_key = matches_link[0]
        return links_dict[matched_key], "web"
        
    return None, "none"

def inject_images():
    json_path = os.path.join('jurnal', 'plants_structured.json')
    txt_path = os.path.join('foto tanaman', 'link gambar.txt')
    photo_dir = os.path.join('foto tanaman', 'tanaman')
    
    if not os.path.exists(json_path):
        print("plants_structured.json tidak ditemukan! Jalankan prepare_plants.py dulu.")
        return
        
    # Load JSON
    with open(json_path, 'r', encoding='utf-8') as f:
        plants = json.load(f)
        
    # Load Image sources
    links_dict = parse_link_gambar(txt_path)
    local_map, local_names_list = get_local_files_map(photo_dir)
    
    print(f"Ditemukan {len(local_map)} foto lokal dan {len(links_dict)} link web.")
    
    # Inject
    count_lokal = 0
    count_web = 0
    count_none = 0
    
    for p in plants:
        img_url, source = find_image(p['nama'], links_dict, local_map, local_names_list)
        p['image_url'] = img_url
        
        if source == "lokal":
            count_lokal += 1
        elif source == "web":
            count_web += 1
        else:
            count_none += 1
            
    # Save back
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(plants, f, indent=2, ensure_ascii=False)
        
    print(f"\nSelesai menginjeksi gambar ke JSON!")
    print(f"- Menggunakan Foto Lokal : {count_lokal} tanaman")
    print(f"- Menggunakan Link Web   : {count_web} tanaman")
    print(f"- Tidak ada foto/link    : {count_none} tanaman")

if __name__ == '__main__':
    inject_images()
