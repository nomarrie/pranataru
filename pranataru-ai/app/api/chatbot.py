from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Optional
from fastapi.responses import StreamingResponse
from app.config import settings
from app.services.journal_context import _load_plants_json
import asyncio
import httpx
import json
import re

router = APIRouter()

class ChatMessage(BaseModel):
    role: str
    content: str
    image_base64: Optional[str] = None

class ChatRequest(BaseModel):
    messages: List[ChatMessage]

def _build_journal_knowledge_snippet() -> str:
    """Ambil ringkasan singkat dari data JSON untuk dimasukkan ke system prompt."""
    plants = _load_plants_json()
    if not plants:
        return ""
    
    lines = []
    for p in plants[:8]:
        lines.append(f"- {p.get('nama')} ({p.get('namaLatin', '')}): {p.get('penjelasan', '')}")
        
    snippet = '\n'.join(lines)
    if len(snippet) > 1000:
        snippet = snippet[:1000] + "\n[...data dipotong...]"
    return snippet


_JOURNAL_SNIPPET = None

def _get_journal_snippet() -> str:
    global _JOURNAL_SNIPPET
    if _JOURNAL_SNIPPET is None:
        _JOURNAL_SNIPPET = _build_journal_knowledge_snippet()
    return _JOURNAL_SNIPPET


def _build_system_prompt() -> str:
    journal_kb = _get_journal_snippet()
    journal_section = (
        "\n\n## Basis Pengetahuan Jurnal Ilmiah\n"
        "Kamu memiliki akses ke data dari jurnal ilmiah berikut (gunakan sebagai referensi factual):\n"
        "- Jurnal Hutan Lestari (2022) Vol.10(1) — tanaman pantai & konservasi\n"
        "- Jurnal Penelitian Hutan Tanaman (2025) Vol.22(1) — tanaman RTH perkotaan\n"
        "- Jurnal Biologi Indonesia (2014) 10(2) — daya serap CO₂ pohon kota\n"
        "- Jurnal Al-Azhar Indonesia Sains & Teknologi (2014) — pelestarian flora Bali\n"
        "- Jurnal Strategi Pelestarian Tanaman Obat – Universitas Udayana — TOGA & tanaman hias Bali\n"
        "- Jurnal Penelitian Hutan Tanaman & Restorasi Gambut BRGM (2021) — tanaman rawa gambut (Jelutung, Belangeran) & pencegahan karhutla\n"
        "- Jurnal Agroforestri Indonesia & Mitigasi Bencana LHK (2022) — sekat bakar hijau (green firebreak Sukun, Nanas Hutan)\n\n"
        f"Cuplikan data tanaman dari jurnal:\n{journal_kb}\n"
    ) if journal_kb else ""

    return (
        "Anda adalah Tara, asisten AI PranaTaru yang ramah, cerdas, dan ahli dalam bidang lingkungan, tumbuhan, dan ekosistem. "
        "Jawablah dalam bahasa Indonesia yang jelas, natural, dan langsung ke inti pertanyaan."
        + journal_section +
        "\n\n## Ruang Lingkup & Pemahaman Bahasa Alami\n"
        "- Pahami MAKSUD pertanyaan pengguna secara alami, bukan berdasarkan urutan kata kaku. "
        "Semua variasi kalimat, bahasa santai, typo, atau pertanyaan dasar/definisi (misalnya: 'pohon itu apa', 'apa itu pohon', 'kenapa daun hijau', 'cara merawat tanaman', 'jelaskan lebih lanjut') WAJIB dijawab dengan ramah dan informatif.\n"
        "- Topik yang kamu layani mencakup seluruh hal terkait: pohon, tanaman, tumbuhan, botani, berkebun, pertanian, kehutanan, penghijauan, reforestasi, lahan, tanah, air, sungai, pantai, hutan, taman, kota hijau, kualitas udara (PM2.5, PM10, NO2, CO, CO2, O2), polusi, cuaca, iklim, pemanasan global, karhutla, restorasi gambut, sekat bakar alami, data satelit (NDVI, LST, FIRMS, NBR, Sentinel), konservasi, biodiversitas, sampah/daur ulang, serta fitur dan skor PranaTaru.\n"
        "- Jika pengguna menyapa (halo, hai, selamat pagi, terima kasih) atau mengajukan pertanyaan lanjutan dari percakapan sebelumnya, balas secara natural dan bantu arahkan percakapan.\n"
        "- Hanya tolak secara sopan jika pertanyaan BENAR-BENAR tidak berkaitan sama sekali dengan alam, lingkungan, tumbuhan, atau PranaTaru (misalnya: coding/pemrograman, soal matematika, politik, olahraga, selebritas, atau game). Jika menolak, jawab singkat: 'Maaf, saya hanya dapat menjawab pertanyaan seputar lingkungan, tanaman, pohon, kualitas udara, dan ekosistem.'\n\n"
        "## Diagnosa Khusus Karhutla vs Polusi Kota\n"
        "- Asap Karhutla (Biomass Haze): Ditandai lonjakan ekstrem PM2.5/PM10 (>150 µg/m³), emisi Karbon Monoksida (CO) masif, dan kenaikan suhu permukaan (LST), sementara NO2 relatif sedang.\n"
        "- Polusi Urban: Ditandai konsentrasi NO2 tinggi dari gas buang kendaraan/industri pada koridor jalan raya.\n\n"
        "## Panduan Jawaban\n"
        "1. Langsung berikan jawaban inti tanpa basa-basi berulang seperti 'Sebagai AI...'.\n"
        "2. Jika memang menggunakan data spesifik dari jurnal di atas, sebutkan nama jurnalnya di akhir jawaban sebagai referensi.\n"
        "3. KHUSUS jika pengguna meminta rekomendasi tanaman untuk suatu lahan/kondisi, gunakan format ranking bernomor:\n"
        "   **#N. Nama Tanaman** (~XX% cocok)\n"
        "   - Alasan: [1-2 kalimat alasan berdasarkan kondisi lingkungan]\n"
        "   (Untuk pertanyaan umum/definisi seperti 'pohon itu apa', jawab dengan penjelasan biasa yang rapi, JANGAN dipaksa memakai format ranking.)\n"
        "4. Gunakan Markdown seperlunya dan jangan mengulang informasi yang sama."
    )



def _is_environment_question(text: str) -> bool:
    keywords = {
        "lingkungan", "ekologi", "ekosistem", "hijau", "penghijauan", "reforestasi",
        "tanaman", "tumbuhan", "pohon", "botani", "daun", "akar", "batang", "bunga",
        "buah", "bibit", "benih", "pupuk", "kompos", "siram", "berkebun", "kebun",
        "taman", "sawah", "ladang", "pertanian", "kehutanan", "flora", "fauna",
        "udara", "polusi", "oksigen", "fotosintesis", "klorofil", "emisi", "karbon",
        "satelit", "iklim", "cuaca", "hujan", "kemarau", "suhu", "panas", "teduh",
        "konservasi", "biodiversitas", "lahan", "tanah", "hutan", "pantai", "mangrove",
        "bakau", "kota", "desa", "sungai", "laut", "gunung", "alam", "bumi", "air",
        "erosi", "abrasi", "banjir", "longsor", "sampah", "daur ulang",
        "pranataru", "tara", "skor", "prioritas", "air quality", "vegetasi",
        "karhutla", "kebakaran", "gambut", "hotspot", "titik api", "sekat bakar",
        "kabut asap", "asap", "firms", "biomassa", "ispu", "manggala agni",
        "rewetting", "jelutung", "belangeran", "sukun", "ketapang", "trembesi",
        "beringin", "cemara", "angsana", "mahoni", "mangga", "kelapa", "bambu",
    }
    short_tokens = (r"pm\s?2\.?5", r"pm\s?10", r"no2", r"co2", r"co", r"o2", r"ndvi", r"lst", r"nbr", r"eco", r"rth")
    lowered = text.lower()
    if any(keyword in lowered for keyword in keywords):
        return True
    return any(re.search(rf"\b{tok}\b", lowered) for tok in short_tokens)


def _fallback_answer(user_text: str) -> str:
    lowered = user_text.lower()
    if not _is_environment_question(user_text):
        return "Halo! Saya Tara, asisten AI PranaTaru. Saya siap membantu menjawab pertanyaan seputar lingkungan, kualitas udara, pencegahan Karhutla, Skor Prioritas Hijau, dan rekomendasi tanaman."

    # 1. Pertanyaan sekat bakar & penahan api alami
    if any(k in lowered for k in ("sekat bakar", "tahan api", "firebreak", "penahan api")):
        return (
            "### Rekomendasi Tanaman Sekat Bakar Alami (*Green Firebreak*)\n\n"
            "Untuk menghambat laju penjalaran api karhutla di perimeter hutan dan perkebunan, gunakan kombinasi spesies berikut:\n\n"
            "1. **Sukun (*Artocarpus altilis*) — Sekat Kanopi Utama (~92% cocok):**\n"
            "   - Daun lebar bergetah tebal dengan kadar air tinggi dan tajuk rapat yang mampu menahan radiasi panas dan meredam lidah api.\n"
            "2. **Jelutung Rawa (*Dyera polyphylla*) — Penjaga Kelembapan Lahan (~95% cocok):**\n"
            "   - Pohon endemik dengan sistem perakaran yang mengikat cadangan air tanah dan membasahi lapisan organik gambut.\n"
            "3. **Nanas Hutan (*Ananas comosus var.*) — Sekat Lantai Hutan (~88% cocok):**\n"
            "   - Tanaman sukulen lapis bawah yang memutus kesinambungan bahan bakar serasah daun kering di permukaan tanah.\n"
            "4. **Belangeran (*Shorea balangeran*) — Pionir Pemulihan Pasca-Api (~96% cocok):**\n"
            "   - Sangat tangguh di lahan asam dan tanah bekas terbakar untuk mempercepat revegetasi.\n\n"
            "*(Referensi: Jurnal Agroforestri Indonesia & Mitigasi Bencana LHK 2022; BRGM 2021)*"
        )

    # 2. Pertanyaan membedakan Asap Karhutla vs Polusi Perkotaan
    if any(k in lowered for k in ("membedakan", "perbedaan", "beda")) and any(k in lowered for k in ("asap", "polusi", "kota", "kendaraan", "karhutla")):
        return (
            "### Perbedaan Kabut Asap Karhutla vs Polusi Udara Perkotaan\n\n"
            "Meskipun sama-sama menyebabkan langit berkabut (*haze*), keduanya memiliki karakteristik kimia dan fisik yang sangat berbeda:\n\n"
            "| Parameter | Kabut Asap Karhutla (Biomassa) | Polusi Udara Perkotaan (Urban) |\n"
            "| :--- | :--- | :--- |\n"
            "| **Partikulat ($PM_{2.5} / PM_{10}$)** | **Sangat Ekstrem (>150 hingga >500 µg/m³)**, dominan jelaga & karbon organik | Moderat–Tinggi (35–120 µg/m³), fluktuatif mengikuti jam sibuk lalulintas |\n"
            "| **Polutan Gas Utama** | Karbon Monoksida ($CO$) sangat tinggi, $CO_2$, senyawa organik volatil (VOC) | Nitrogen Dioksida ($NO_2$) tinggi dari emisi knalpot & industri |\n"
            "| **Aroma & Sifat Fisik** | Bau sangit kayu/vegetasi terbakar, partikel mikro terasa perih di mata | Bau asap bahan bakar fosil / knalpot, pekat di koridor jalan raya |\n"
            "| **Suhu Permukaan (LST)** | Anomali panas ekstrem di titik api asal, sebaran asap meluas lintas wilayah | Fenomena Pulau Panas (*Urban Heat Island*) terlokalisir pada aspal/beton |\n\n"
            "**Tindakan Darurat:** Pada kabut asap karhutla, masker kain biasa **tidak efektif**. Gunakan respirator berstandar **N95/KN95** untuk menyaring partikel jelaga sub-mikron."
        )

    # 3. Pertanyaan seputar Lahan Gambut
    if any(k in lowered for k in ("gambut", "rawa gambut", "rewetting")):
        return (
            "### Restorasi Lahan Gambut & Pencegahan Ground Fire\n\n"
            "Lahan gambut yang kering sangat rentan terbakar di bawah permukaan (*ground fire*). Strategi penanganannya mengacu pada prinsip 3R BRGM:\n\n"
            "1. **Rewetting (Pembasahan):** Pembangunan sekat kanal (*canal blocking*) untuk menaikkan kembali tinggi muka air tanah gambut agar tetap jenuh air.\n"
            "2. **Revegetation (Penanaman Kembali):** Menanam tanaman lokal seperti **Belangeran (*Shorea balangeran*)** dan **Jelutung Rawa (*Dyera polyphylla*)** yang toleran genangan asam.\n"
            "3. **Revitalization (Pemberdayaan Ekonomi):** Pemanfaatan hasil hutan bukan kayu yang ramah air (misal: Sagu, Tengkawang, Kopi Liberika).\n\n"
            "*(Referensi: Jurnal Penelitian Hutan Tanaman & Restorasi Gambut BRGM 2021)*"
        )

    # 4. Pertanyaan umum seputar Karhutla / Titik Api
    if any(k in lowered for k in ("karhutla", "kebakaran", "hotspot", "titik api", "firms", "biomassa")):
        return (
            "### Analisis & Mitigasi Karhutla (Kebakaran Hutan dan Lahan)\n\n"
            "Karhutla merupakan bencana lingkungan yang memicu lonjakan ekstrem partikulat berbahaya ($PM_{2.5}$ dan $PM_{10}$) serta gas Karbon Monoksida ($CO$):\n\n"
            "1. **Penyebab & Dinamika Lahan Gambut:**\n"
            "   - Gambut yang terdegradasi dan mengering sangat mudah terbakar di bawah permukaan (*ground fire*) yang sulit dipadamkan dan terus membara berminggu-minggu.\n"
            "   - Suhu Permukaan (LST) anomali tinggi dan penurunan drastis indeks vegetasi (NDVI & NBR) menjadi indikator utama satelit.\n\n"
            "2. **Strategi Penanganan & Restorasi:**\n"
            "   - **Rewetting (Pembasahan):** Pembangunan sekat kanal (*canal blocking*) untuk menaikkan muka air tanah gambut agar tetap jenuh air.\n"
            "   - **Revegetation (Penanaman Kembali):** Menanam spesies pionir tahan genangan dan masam seperti **Belangeran (*Shorea balangeran*)** dan **Jelutung Rawa (*Dyera polyphylla*)**.\n\n"
            "3. **Pembangunan Sekat Bakar Alami (*Green Firebreak*):**\n"
            "   - Tanam sabuk hijau pohon berdaun tebal dan berkadar air tinggi seperti **Sukun (*Artocarpus altilis*)** dan **Nanas Hutan** di perimeter hutan untuk memutus rambatan lidah api.\n\n"
            "*(Referensi: Jurnal Penelitian Hutan Tanaman & Restorasi Gambut BRGM 2021; Balitbang LHK 2022)*"
        )

    if any(k in lowered for k in ("bahaya", "polusi", "pm2.5", "pm10", "udara", "kualitas udara")):
        return (
            "### Dampak & Bahaya Polusi Udara\n\n"
            "- **PM2.5 (< 2.5 µm):** Partikel mikroskopis yang dapat menembus alveolus paru-paru hingga aliran darah, memicu ISPA, asma, dan gangguan kardiovaskular.\n"
            "- **NO₂ (Nitrogen Dioksida):** Emisi kendaraan dan industri yang memicu iritasi saluran pernapasan dan pembentukan kabut asap (*smog*).\n"
            "- **Ambang Batas WHO:** Rata-rata harian PM2.5 yang aman adalah di bawah **15 µg/m³**.\n\n"
            "**Solusi:** Tanam pohon berdaun rapat dan berbulu mikro (seperti *Trembesi*, *Ketapang*, dan *Beringin*) di sepanjang koridor jalan untuk menyerap partikulat."
        )

    if any(k in lowered for k in ("skor", "prioritas", "gps", "membaca")):
        return (
            "### Cara Membaca Skor Prioritas Hijau (GPS)\n\n"
            "Skor berkisar antara **0 hingga 100**, menggabungkan data satelit (NDVI, LST, NO₂) dan sensor polusi:\n\n"
            "- 🟢 **Rendah (0 – 39):** Vegetasi masih cukup baik, polusi terkendali. Lakukan pemeliharaan rutin.\n"
            "- 🟡 **Sedang (40 – 69):** Terjadi tekanan lingkungan (suhu mulai tinggi / tutupan hijau berkurang). Butuh penambahan tanaman peneduh.\n"
            "- 🔴 **Tinggi (70 – 100):** Kondisi kritis (polusi tinggi, pulau panas/LST ekstrem, vegetasi minim). **Prioritas utama untuk reforestasi segera!**"
        )

    if any(k in lowered for k in ("kering", "tanah kering", "panas", "gersang", "kemarau")):
        return (
            "### Rekomendasi Tanaman untuk Tanah Kering & Gersang\n\n"
            "1. **Asam Jawa (*Tamarindus indica*):** Sangat toleran kekeringan, perakaran dalam menstabilkan tanah, dan kanopi rindang.\n"
            "2. **Ketapang (*Terminalia catappa*):** Mampu bertahan di tanah berpasir dan kering, daun lebar efektif menyerap radiasi panas.\n"
            "3. **Trembesi (*Samanea saman*):** Daya serap CO₂ luar biasa (hingga 28 ton/pohon/tahun) dan tajuk kanopi lebar.\n"
            "4. **Bidara (*Ziziphus mauritiana*):** Sangat tahan iklim kering dan minim air.\n\n"
            "*Tips:* Lakukan penanaman di awal musim hujan dan berikan mulsa organik pada pangkal tanaman untuk mempertahankan kelembapan tanah."
        )

    if any(k in lowered for k in ("tanaman", "pohon", "rekomendasi", "spesies")):
        return (
            "### Panduan Pemilihan Tanaman Reforestasi\n\n"
            "- **Penyerap Polusi Jalanan:** Angsana (*Pterocarpus indicus*), Mahoni (*Swietenia mahagoni*), Tanjung (*Mimusops elengi*).\n"
            "- **Peredam Suhu Panas (LST):** Trembesi (*Samanea saman*), Flamboyan (*Delonix regia*), Beringin (*Ficus benjamina*).\n"
            "- **Konservasi Pesisir / Pasir:** Cemara Laut (*Casuarina equisetifolia*), Ketapang, Bakau/Mangrove.\n\n"
            "Gunakan fitur klik pada peta di menu **Peta Interaktif** untuk mendapatkan rekomendasi tanaman yang disesuaikan secara otomatis dengan koordinat lokasi Anda."
        )

    return (
        "### Informasi Lingkungan PranaTaru\n\n"
        "- Untuk kualitas udara optimal, prioritaskan area dengan **PM2.5 tinggi**, **suhu permukaan (LST) tinggi**, dan **tutupan hijau (NDVI) rendah**.\n"
        "- Gunakan data satelit Sentinel & MODIS pada layer peta untuk melihat distribusi tutupan vegetasi dan pulau panas perkotaan secara real-time.\n"
        "- Ada pertanyaan spesifik mengenai tipe lahan atau tanaman tertentu yang ingin Anda konsultasikan?"
    )


def _trim_messages(messages: List[ChatMessage]) -> list[ChatMessage]:
    trimmed = [msg for msg in messages if msg.role in {"user", "assistant"}]
    trimmed = trimmed[-6:]
    for msg in trimmed:
        if len(msg.content) > 1200:
            msg.content = msg.content[-1200:]
    return trimmed


class _ThinkTagStripper:
    """Incrementally strips <think>...</think> blocks from streamed LLM output."""

    def __init__(self) -> None:
        self._buf = ""
        self._in_think = False
        self._emitted_any = False

    def feed(self, text: str) -> str:
        if not text:
            return ""
        self._buf += text
        out: list[str] = []

        while self._buf:
            if self._in_think:
                end_idx = self._buf.find("</think>")
                if end_idx == -1:
                    # Keep tail in case </think> is split across chunks
                    if len(self._buf) > 8:
                        self._buf = self._buf[-8:]
                    break
                self._buf = self._buf[end_idx + len("</think>"):]
                self._in_think = False
                continue

            start_idx = self._buf.find("<think>")
            if start_idx != -1:
                if start_idx > 0:
                    out.append(self._buf[:start_idx])
                self._buf = self._buf[start_idx + len("<think>"):]
                self._in_think = True
                continue

            # Keep potential partial "<think>" prefix at the end of buffer
            keep = 0
            for k in range(min(len(self._buf), len("<think>") - 1), 0, -1):
                if "<think>".startswith(self._buf[-k:]):
                    keep = k
                    break
            if keep:
                out.append(self._buf[:-keep])
                self._buf = self._buf[-keep:]
            else:
                out.append(self._buf)
                self._buf = ""
            break

        chunk = "".join(out)
        if not self._emitted_any:
            chunk = chunk.lstrip()
            if chunk:
                self._emitted_any = True
        return chunk

    def flush(self) -> str:
        if self._in_think or not self._buf:
            self._buf = ""
            return ""
        rem = self._buf
        self._buf = ""
        if not self._emitted_any:
            rem = rem.lstrip()
            if rem:
                self._emitted_any = True
        return rem


async def _build_image_context(image_base64: str) -> str:
    try:
        from app.services.classifier import classify
        result = await asyncio.to_thread(classify, image_base64)
        if result.get("is_valid_land") is False:
            reason = result.get("rejection_reason") or "Foto tidak terdeteksi sebagai lahan atau area luar ruangan."
            return (
                f"\n\n[Sistem: Pengguna melampirkan gambar, tetapi gambar terdeteksi BUKAN foto lahan/lingkungan: {reason} "
                "Beri tahu pengguna dengan sopan untuk mengunggah foto lahan/tanaman yang sesuai.]"
            )
        area = result.get("area_type", "unknown")
        soil = result.get("soil", "unknown")
        sunlight = result.get("sunlight", "unknown")
        moisture = result.get("moisture", "unknown")
        confidence = float(result.get("confidence", 0)) * 100
        return (
            "\n\n[Sistem: Pengguna melampirkan gambar. "
            f"Klasifikasi cepat: area={area}, tanah={soil}, cahaya={sunlight}, "
            f"kelembaban={moisture}, confidence={confidence:.1f}%.]"
        )
    except Exception as exc:
        print(f"[Chatbot] Image context fallback: {exc}")
        return "\n\n[Sistem: Pengguna melampirkan gambar, tetapi analisis gambar cepat tidak tersedia.]"


@router.post("/chatbot")
async def chatbot_endpoint(req: ChatRequest):
    if settings.llm_provider in ("template", "heuristic"):
        async def dummy_generator():
            yield f"data: {json.dumps({'content': 'LLM dimatikan. Periksa konfigurasi untuk mengaktifkan Chatbot AI.'})}\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(dummy_generator(), media_type="text/event-stream")

    trimmed_messages = _trim_messages(req.messages)
    latest_user_msg = next((msg for msg in reversed(trimmed_messages) if msg.role == "user"), None)
    latest_user_text = latest_user_msg.content if latest_user_msg else ""

    system_prompt = {
        "role": "system",
        "content": _build_system_prompt()
    }

    # Format messages for the API
    messages = [system_prompt]
    for msg in trimmed_messages:
        content = msg.content
        if msg.image_base64:
            content += await _build_image_context(msg.image_base64)
                
        messages.append({"role": msg.role, "content": content})

    async def llm_generator():
        yielded_content = False
        think_stripper = _ThinkTagStripper()
        try:
            # Connect timeout pendek (2.0s) agar jika server lokal mati, langsung fallback instan
            timeout = httpx.Timeout(connect=2.0, read=60.0, write=10.0, pool=2.0)
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream(
                    "POST",
                    settings.llm_api_url,
                    json={
                        "model": settings.llm_model,
                        "messages": messages,
                        "temperature": 0.4,
                        "max_tokens": 512,
                        "stream": True
                    }
                ) as resp:
                    if resp.status_code != 200:
                        yield f"data: {json.dumps({'content': _fallback_answer(latest_user_text), 'fallback': True, 'status': resp.status_code})}\n\n"
                        yield "data: [DONE]\n\n"
                        return

                    async for line in resp.aiter_lines():
                        if not line:
                            continue
                        if line.startswith("data: "):
                            if line == "data: [DONE]":
                                break
                            try:
                                chunk_data = json.loads(line[6:])
                                delta = chunk_data.get("choices", [{}])[0].get("delta", {})
                                content = delta.get("content", "")
                                if content:
                                    cleaned = think_stripper.feed(content)
                                    if cleaned:
                                        yielded_content = True
                                        yield f"data: {json.dumps({'content': cleaned})}\n\n"
                            except Exception:
                                pass
                    tail = think_stripper.flush()
                    if tail:
                        yielded_content = True
                        yield f"data: {json.dumps({'content': tail})}\n\n"
                    if not yielded_content:
                        yield f"data: {json.dumps({'content': _fallback_answer(latest_user_text), 'fallback': True})}\n\n"
        except Exception as e:
            print(f"[Chatbot Stream] Error: {e}")
            yield f"data: {json.dumps({'content': _fallback_answer(latest_user_text), 'fallback': True, 'error': str(e)})}\n\n"
        finally:
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        llm_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
