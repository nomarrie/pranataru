import os
import json
import random
from functools import lru_cache

_JSON_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), '..', '..', '..', 'jurnal', 'plants_structured.json')
)

@lru_cache(maxsize=1)
def _load_plants_json() -> list[dict]:
    try:
        with open(_JSON_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading JSON: {e}")
        return []

def get_journal_context_for_plants(plant_names: list[str], **kwargs) -> tuple[str, list[dict]]:
    """
    Kept for backward compatibility if imported elsewhere.
    """
    return "", []


def get_journal_context_for_area(area_type: str, num_samples: int = 10) -> tuple[str, list[dict]]:
    """
    Load JSON, filter by area, and return exactly `num_samples` random plants.
    Returns:
        context_text: Formatted string of plants to inject into LLM
        selected_plants: The raw dicts of the selected plants for merging post-LLM
    """
    plants = _load_plants_json()
    if not plants:
        return "Data jurnal tidak tersedia.", []
        
    area_key = area_type.lower()
    if "pantai" in area_key: area_key = "pantai"
    elif "kota" in area_key or "urban" in area_key: area_key = "kota"
    elif "desa" in area_key: area_key = "desa"
    elif any(k in area_key for k in ("hutan", "gambut", "karhutla", "kebakaran", "rawa", "lahan")): area_key = "hutan"
    else: area_key = "umum"
    
    # Filter by area type
    filtered = [p for p in plants if p.get("area_type") == area_key]
    
    # Backfill with "umum" if not enough
    if len(filtered) < num_samples:
        umum = [p for p in plants if p.get("area_type") == "umum" and p not in filtered]
        filtered.extend(umum)
        
    if not filtered:
        filtered = plants # fallback to all
        
    if len(filtered) > num_samples:
        selected = random.sample(filtered, num_samples)
    else:
        selected = filtered[:]
        random.shuffle(selected)
        
    # Format into context string
    lines = ["Berikut daftar 10 tanaman (bersumber dari jurnal) yang tersedia untuk lokasi ini. Berikan evaluasi dan alasan ilmiah untuk KE-10 tanaman ini:\n"]
    
    for i, p in enumerate(selected):
        lines.append(f"{i+1}. Nama: {p.get('nama')}")
        lines.append(f"   - Lingkungan/Kondisi: {p.get('lingkungan', 'Kondisi umum')}")
        lines.append(f"   - Manfaat/Penjelasan: {p.get('penjelasan', '-')}\n")
        
    context_text = "\n".join(lines)
    return context_text, selected
