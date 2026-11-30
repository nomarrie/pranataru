import re
import sys
import os

def clean_file(input_path, output_path):
    with open(input_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # Kita akan memproses per baris
    lines = content.split('\n')
    out_lines = []
    
    for line in lines:
        # Jika baris bukan tabel yang menyatu, biarkan saja
        if line.startswith('informasi dari') or line.startswith('seluruh tanaman') or line.startswith('1. ') or line.startswith('|') or not line.strip():
            out_lines.append(line)
            continue
            
        # Jika baris dimulai dengan NO... berarti ini tabel yang menyatu
        if line.startswith('NONama') or line.startswith('NoNama'):
            # Menentukan header tabel
            if "Lokal (Bali)" in line:
                headers = ["No", "Nama Lokal (Bali)", "Nama Ilmiah (Latin)", "Lingkungan yang Sesuai", "Penjelasan"]
            else:
                headers = ["No", "Nama Lokal", "Nama Ilmiah", "Lingkungan yang Sesuai", "Penjelasan"]
                
            out_lines.append("| " + " | ".join(headers) + " |")
            out_lines.append("|" + "|".join(["---"] * len(headers)) + "|")
            
            # Hapus header dari awal string (NONama Lokal...)
            line = re.sub(r'^NONama.*?Pohon( / Tanaman)?1', '1', line)
            line = re.sub(r'^NoNama.*?Pohon1', '1', line)
            
            # Memecah setiap record (baris). Record dipisahkan oleh 2 spasi diikuti angka
            records = re.split(r'  (?=\d+[A-Z\-])', line)
            
            for record in records:
                record = record.strip()
                if not record:
                    continue
                    
                # Format tiap record: (Nomor)(NamaLokal)(NamaIlmiah)(Lingkungan).  (Penjelasan)
                
                # Ekstrak Nomor di paling depan
                num_match = re.match(r'^(\d+-?)(.*)', record)
                if not num_match:
                    continue
                num = num_match.group(1)
                rest = num_match.group(2)
                
                # Pisahkan Lingkungan dan Penjelasan berdasarkan tanda titik diikuti spasi (.  )
                parts = re.split(r'\.\s{2,}', rest)
                penjelasan = parts[-1] if len(parts) > 1 else ""
                
                front_part = parts[0]
                if len(parts) > 2:
                    front_part = '.  '.join(parts[:-1])
                    
                # Memisahkan Nama Lokal, Nama Ilmiah, dan Lingkungan
                # Biasanya dipisahkan dari huruf kecil ke huruf Besar.
                # Contoh: AkasiaAcacia auriculiformisHindari -> Akasia | Acacia auriculiformis | Hindari
                spaced = re.sub(r'([a-z\)])([A-Z])', r'\1|\2', front_part)
                split_front = spaced.split('|')
                
                nama_lokal = split_front[0] if len(split_front) > 0 else "-"
                
                if len(split_front) >= 3:
                    nama_ilmiah = split_front[1]
                    # Gabungkan sisa string yang mungkin ikut terpisah
                    lingkungan = "".join(split_front[2:])
                elif len(split_front) == 2:
                    nama_ilmiah = split_front[1]
                    lingkungan = "-"
                else:
                    nama_ilmiah = "-"
                    lingkungan = "-"
                    
                # Tambahkan kembali titik pada lingkungan jika ada penjelasan
                if penjelasan:
                    lingkungan += "."
                    
                # Simpan dalam format tabel Markdown
                out_lines.append(f"| {num} | {nama_lokal} | {nama_ilmiah} | {lingkungan} | {penjelasan} |")
                
        else:
            # Baris biasa seperti list 1. Cemara Laut...
            out_lines.append(line)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(out_lines))
    print(f"Data berhasil dirapikan dan disimpan di: {output_path}")

if __name__ == "__main__":
    # Mengambil path yang tepat berdasarkan lokasi script
    input_file = os.path.join(os.path.dirname(__file__), 'main_info.txt')
    output_file = os.path.join(os.path.dirname(__file__), 'main_info_clean.txt')
    clean_file(input_file, output_file)
