import { useState, useRef, useEffect } from 'react';
import { Leaf, X, Scan, Camera, BookOpen, ExternalLink, MapPin, Sun, Droplets, Mountain, Lightbulb } from 'lucide-react';
import Tooltip from './Tooltip';
import { PlantRankHeader, RankingHeader, ConfidenceBar } from './PlantRankBadge';
import logoVector from '../assets/logo.svg';


function TypewriterText({ text, speed = 10 }) {
  const [displayed, setDisplayed] = useState('');
  useEffect(() => {
    setDisplayed('');
    if (!text) return;
    let i = 0;
    const interval = setInterval(() => {
      setDisplayed(text.slice(0, i + 1));
      i++;
      if (i >= text.length) clearInterval(interval);
    }, speed);
    return () => clearInterval(interval);
  }, [text, speed]);

  const formatText = (raw) => {
    const parts = raw.split('**');
    return parts.map((part, index) => {
      if (index % 2 === 1) {
        return <strong key={index} className="text-fg font-bold">{part}</strong>;
      }
      return <span key={index}>{part}</span>;
    });
  };

  return <>{formatText(displayed)}</>;
}

// Format **bold** to <strong>bold</strong> directly for static text
export function formatStaticText(raw) {
  if (!raw || typeof raw !== 'string') return raw;
  const parts = raw.split('**');
  return parts.map((part, index) => {
    if (index % 2 === 1) {
      return <strong key={index} className="text-fg font-bold">{part}</strong>;
    }
    return <span key={index}>{part}</span>;
  });
}

export default function PlantAdvisorCard({ onClose, lat, lon }) {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [loading, setLoading] = useState(false);
  const [loadingLlm, setLoadingLlm] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const fileRef = useRef(null);
  const [gpsEnabled, setGpsEnabled] = useState(!!lat);
  useEffect(() => {
    if (lat && lon) setGpsEnabled(true);
  }, [lat, lon]);
  const [selectedPlant, setSelectedPlant] = useState(null);
  const [loadingText, setLoadingText] = useState("Menganalisis kondisi lahan...");
  const [brokenPlantImages, setBrokenPlantImages] = useState(() => new Set());

  const getPlantImageUrl = (plant) => (
    typeof plant?.image_url === 'string' ? plant.image_url.trim() : plant?.image_url
  );

  const hasPlantImage = (plant) => {
    const url = getPlantImageUrl(plant);
    return Boolean(url) && !brokenPlantImages.has(url);
  };

  const markPlantImageBroken = (url) => {
    if (!url) return;
    setBrokenPlantImages(prev => {
      if (prev.has(url)) return prev;
      const next = new Set(prev);
      next.add(url);
      return next;
    });
  };

  // Dynamic loading text effect
  useEffect(() => {
    if (!loadingLlm) return;
    const texts = [
      "Mengambil data tanaman dari jurnal ilmiah...",
      "Mengevaluasi kesesuaian lingkungan...",
      "Menghitung kecocokan berbasis AI...",
      "Menyusun alasan ilmiah (reasoning)...",
      "Memilih 10 kandidat tanaman terbaik..."
    ];
    let i = 0;
    setLoadingText(texts[0]);
    const interval = setInterval(() => {
      i = (i + 1) % texts.length;
      setLoadingText(texts[i]);
    }, 20000); // ganti tiap 20 detik
    return () => clearInterval(interval);
  }, [loadingLlm]);

  const handleFile = (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setFile(f);
    setPreview(URL.createObjectURL(f));
    setResult(null);
    setError(null);
  };

  const handleSubmit = async () => {
    if (!file) return;
    setLoading(true);
    setError(null);

    try {
      const form = new FormData();
      form.append('file', file);
      if (gpsEnabled && lat && lon) {
        form.append('lat', lat);
        form.append('lon', lon);
      }

      // Step 1: CLIP analysis — returns conditions only, no plants yet
      const res = await fetch('/api/v1/plant-advice', { method: 'POST', body: form });
      const json = await res.json();
      if (!json.success) throw new Error(json.error?.message || 'Gagal');
      setResult(json.data); // conditions only, by_category & recommendations = []

      // Step 2: LLM reasoning + plant recommendations from journal
      setLoadingLlm(true);
      try {
        const llmPayload = {
          area_type: json.data.area_type,
          soil_desc: json.data.soil_desc || json.data.conditions?.soil || 'unknown',
          sun_desc: json.data.sun_desc || json.data.conditions?.sunlight || 'unknown',
          moist_desc: json.data.moist_desc || json.data.conditions?.moisture || 'unknown',
          top_plants: [],
        };
        const llmRes = await fetch('/api/v1/plant-advice/llm', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(llmPayload)
        });
        const llmJson = await llmRes.json();
        if (llmJson.success && llmJson.data) {
          setResult(prev => ({
            ...prev,
            saran_umum: llmJson.data.saran_umum || prev.saran_umum,
            recommendations: llmJson.data.recommendations || [],
            journal_sources: llmJson.data.journal_sources || [],
          }));
        }
      } catch (e) {
        console.error('LLM timeout atau error:', e);
      } finally {
        setLoadingLlm(false);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  // Helper: URL PDF jurnal
  const getPdfUrl = (pdfFilename) => `/jurnal/${encodeURIComponent(pdfFilename)}`;

  const getSourcesForPlant = (plant) => {
    if (!plant) return [];
    const plantName = (typeof plant === 'string' ? plant : plant.nama || '').toLowerCase().trim();
    const matched = (result?.journal_sources || []).filter((src) => {
      if (Array.isArray(src.plants_matched)) {
        return src.plants_matched.some(n => String(n).toLowerCase().trim() === plantName);
      }
      return String(src.nama || '').toLowerCase().trim() === plantName;
    });
    if (matched.length > 0) return matched;
    if (typeof plant === 'object' && (plant.jurnal || plant.pdf)) {
      return [{ jurnal: plant.jurnal || plant.pdf, pdf: plant.pdf || '' }];
    }
    return [];
  };


  return (
    <>
      {/* Plant Detail Modal */}
      {selectedPlant && (
        <div
          className="fixed inset-0 z-[1100] flex items-end md:items-center justify-center p-4"
          onClick={() => setSelectedPlant(null)}
        >
          <div className="absolute inset-0 bg-black/70 backdrop-blur-sm" />
          <div
            className="relative w-full max-w-md bg-canvas border border-line-alt rounded-2xl shadow-2xl overflow-hidden animate-[fadeIn_0.2s_ease-out] max-h-[85dvh] flex flex-col"
            onClick={e => e.stopPropagation()}
          >
            {/* Modal Header */}
            <div className="flex items-start justify-between px-5 py-4 bg-elevated-alt border-b border-line-strong shrink-0">
              <div className="flex-1 min-w-0 pr-3">
                <h3 className="text-fg-1 font-bold text-base leading-tight">{selectedPlant.nama}</h3>
                <p className="text-[12px] text-accent-fg italic mt-0.5">{selectedPlant.namaLatin}</p>
              </div>
              <button
                onClick={() => setSelectedPlant(null)}
                aria-label="Tutup detail tanaman"
                className="text-fg-3 hover:text-fg transition-colors cursor-pointer p-1 rounded-md hover:bg-muted shrink-0"
              >
                <X size={16} />
              </button>
            </div>

            {/* Modal Body */}
            <div className="overflow-y-auto p-5 custom-scrollbar flex-1 min-h-0">

              {/* Image in Modal */}
              {hasPlantImage(selectedPlant) && (
                <div className="w-full h-64 rounded-xl overflow-hidden bg-canvas border border-line-alt mb-5 shadow-inner">
                  <img
                    src={getPlantImageUrl(selectedPlant)}
                    alt={selectedPlant.nama}
                    className="w-full h-full object-cover"
                    onError={() => markPlantImageBroken(getPlantImageUrl(selectedPlant))}
                  />
                </div>
              )}

              {/* Stats */}
              <div className="grid grid-cols-3 gap-2 mb-5">
                <div className="bg-panel rounded-lg p-2.5 text-center border border-line-alt">
                  <div className="text-[10px] text-fg-3 mb-0.5">Kecocokan</div>
                  <div className="text-sm font-black text-accent-fg">
                    {selectedPlant.confidence_pct != null
                      ? `${selectedPlant.confidence_pct}%`
                      : selectedPlant.confidence_score != null
                        ? `${Math.round(selectedPlant.confidence_score * 100)}%`
                        : selectedPlant.match_score != null
                          ? `${(selectedPlant.match_score * 100).toFixed(0)}%`
                          : '-'}
                  </div>
                </div>
                <div className="bg-panel rounded-lg p-2.5 text-center border border-line-alt">
                  <div className="text-[10px] text-fg-3 mb-0.5">{selectedPlant.spaceM2 != null ? 'Ruang' : 'Peringkat'}</div>
                  <div className="text-xs font-semibold text-fg-1">
                    {selectedPlant.spaceM2 != null
                      ? `${selectedPlant.spaceM2 < 0.5 ? '<0.5' : selectedPlant.spaceM2} m²`
                      : selectedPlant.rank != null
                        ? `#${selectedPlant.rank}`
                        : '-'}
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
            </div>
          </div>
        </div>
      )}

      <div className="absolute left-3 right-3 bottom-6 rounded-xl md:left-6 md:right-auto md:w-[420px] md:rounded-xl md:bottom-6 z-[1001]
      bg-canvas border border-line-alt shadow-2xl overflow-hidden
      flex flex-col max-h-[85dvh] md:max-h-[80vh] animate-[fadeIn_0.3s_ease-out]">

        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 bg-elevated-alt border-b border-line-strong shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-full bg-accent/10 flex items-center justify-center">
              <Scan size={16} className="text-accent-fg" />
            </div>
            <div>
              <h3 className="text-fg-1 font-bold text-sm leading-tight tracking-tight">Identifikasi Lahan</h3>
              <p className="text-[10px] text-fg-3 leading-tight mt-0.5">Analisis visual & rekomendasi AI</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="text-fg-3 hover:text-fg transition-colors cursor-pointer p-1 rounded-md hover:bg-muted"
          >
            <X size={16} />
          </button>
        </div>

        <div className="overflow-y-auto p-5 custom-scrollbar flex-1 min-h-0">
          {/* Upload area */}
          {!result && (
            <div className="flex flex-col gap-5">
              <div className="text-sm text-fg-3 text-center px-2 leading-relaxed">
                Ambil atau unggah foto lahan Anda, AI akan menganalisis kondisi dan merekomendasikan tanaman terbaik.
              </div>

              {!preview ? (
                <label className="flex flex-col items-center justify-center gap-4 cursor-pointer py-10 px-6 bg-elevated-alt rounded-xl border border-dashed border-line-alt hover:border-accent hover:bg-raised transition-all duration-200 group">
                  <div className="w-14 h-14 rounded-full bg-accent/10 group-hover:bg-accent/20 flex items-center justify-center transition-colors">
                    <Camera className="w-6 h-6 text-fg-3 group-hover:text-accent-fg transition-colors" />
                  </div>
                  <div className="text-center">
                    <span className="block text-sm font-medium text-fg-1 mb-1 group-hover:text-fg">Ambil Foto Lahan</span>
                    <span className="block text-[11px] text-fg-3">Klik untuk membuka kamera atau galeri</span>
                  </div>
                  <input ref={fileRef} type="file" accept="image/*" capture="environment" className="hidden" onChange={handleFile} />
                </label>
              ) : (
                <div className="relative rounded-xl overflow-hidden bg-elevated-alt border border-line-alt">
                  <img src={preview} alt="preview" className="w-full h-48 object-cover" />
                  <button
                    onClick={() => { setFile(null); setPreview(null); setError(null); }}
                    aria-label="Hapus foto terpilih"
                    className="absolute top-3 right-3 bg-panel/80 hover:bg-muted text-fg rounded-full w-8 h-8 flex items-center justify-center cursor-pointer transition-colors backdrop-blur-sm"
                  >
                    <X size={14} />
                  </button>
                </div>
              )}

              {gpsEnabled && lat && lon && (
                <div className="flex items-center justify-center gap-2 text-xs font-medium text-accent-fg bg-elevated-alt py-2.5 rounded-xl border border-line-alt">
                  <Scan size={12} /> Lokasi: {lat.toFixed(3)}, {lon.toFixed(3)}
                </div>
              )}

              {preview && (
                <button
                  onClick={handleSubmit}
                  disabled={loading}
                  className={`w-full py-3.5 rounded-xl text-sm font-semibold transition-all duration-200 cursor-pointer flex items-center justify-center gap-2 shadow-sm ${loading
                    ? 'bg-accent/40 text-fg/70 cursor-wait'
                    : 'btn-primary-action bg-accent text-white hover:bg-[#0d8b6e] hover:shadow-lg active:scale-[0.98]'
                    }`}
                >
                  {loading ? (
                    <>
                      <svg className="animate-spin h-5 w-5" viewBox="0 0 24 24"><circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" /><path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" /></svg>
                      Menganalisis Lahan...
                    </>
                  ) : (
                    <>
                      <Scan size={18} /> Mulai Analisis
                    </>
                  )}
                </button>
              )}
            </div>
          )}

          {error && (
            <div className="bg-elevated-alt border border-red-500/20 text-danger-fg text-xs p-3 rounded-xl mb-5 flex items-start gap-2">
              <X size={14} className="mt-0.5 shrink-0" /> {error}
            </div>
          )}

          {/* Results */}
          {result && (
            <div className="animate-[fadeIn_0.4s_ease]">
              {/* Show image thumbnail */}
              {preview && (
                <div className="mb-4 relative rounded-xl overflow-hidden bg-elevated-alt border border-line-alt h-32 flex-shrink-0">
                  <img src={preview} alt="preview" className="w-full h-full object-cover opacity-80" />
                  <div className="absolute inset-0 bg-gradient-to-t from-canvas to-transparent"></div>
                </div>
              )}

              {/* Conditions detected */}
              <div className="flex gap-2 mb-5 overflow-x-auto pb-1 custom-scrollbar">
                <div className="flex-shrink-0 bg-elevated-alt px-3 py-2 rounded-lg flex items-center gap-2 border border-line-alt">
                  <Mountain size={13} className="text-fg-3" />
                  <span className="text-xs font-medium text-fg-1">{result.soil_desc || soils[result.conditions?.soil] || result.conditions?.soil?.split(',')[0]}</span>
                </div>
                <div className="flex-shrink-0 bg-elevated-alt px-3 py-2 rounded-lg flex items-center gap-2 border border-line-alt">
                  <Sun size={13} className="text-orange-fg" />
                  <span className="text-xs font-medium text-fg-1">{suns[result.conditions?.sunlight] || result.conditions?.sunlight?.split(',')[0]}</span>
                </div>
                <div className="flex-shrink-0 bg-elevated-alt px-3 py-2 rounded-lg flex items-center gap-2 border border-line-alt">
                  <Droplets size={13} className="text-link" />
                  <span className="text-xs font-medium text-fg-1">{moists[result.conditions?.moisture] || result.conditions?.moisture?.split(',')[0]}</span>
                </div>
              </div>

              {/* Saran AI */}
              <div className="bg-elevated-alt rounded-xl p-4 mb-5 border border-line-alt">
                <div className="flex items-center gap-2 text-[10px] font-semibold text-accent-fg uppercase tracking-widest mb-2">
                  <img src={logoVector} alt="AI" className="w-3.5 h-3.5" />
                  <Tooltip text="AI Recommendation" content="Analisis kondisi lahan berbasis data jurnal ilmiah.">Analisis AI</Tooltip>
                </div>
                {loadingLlm ? (
                  <div className="flex flex-col items-center justify-center py-4 space-y-2">
                    <div className="animate-spin w-5 h-5 border-2 border-accent border-t-transparent rounded-full" />
                    <span className="text-xs text-fg-3 animate-pulse transition-opacity duration-300">{loadingText}</span>
                  </div>
                ) : (
                  <div className="text-xs text-fg-2 leading-relaxed whitespace-pre-line">
                    {result.saran_umum ? <TypewriterText text={result.saran_umum} /> : ''}
                  </div>
                )}
              </div>

              {/* Rekomendasi Tanaman — muncul setelah LLM selesai */}
              <div className="mb-2">
                <div className="flex items-center justify-between mb-3 px-1">
                  <div className="flex items-center gap-2 text-[10px] font-semibold text-fg-3 uppercase tracking-wider">
                    <Leaf size={13} className="text-accent-fg" />
                    Rekomendasi Tanaman dari Jurnal
                  </div>
                </div>

                {/* Skeleton loader saat LLM masih berjalan */}
                {loadingLlm && (
                  <div className="flex flex-col gap-3">
                    {[1, 2, 3].map(i => (
                      <div key={i} className="bg-elevated-alt rounded-xl p-4 border border-line-alt animate-pulse">
                        <div className="h-4 bg-muted rounded w-2/3 mb-2" />
                        <div className="h-3 bg-muted rounded w-1/3 mb-4" />
                        <div className="h-3 bg-muted rounded w-full mb-1.5" />
                        <div className="h-3 bg-muted rounded w-5/6" />
                      </div>
                    ))}
                  </div>
                )}

                {/* Plant cards dari rekomendasi LLM */}
                {/* Plant cards */}
                {!loadingLlm &&
                  (() => {
                    // Sort by rank (1..N) — server sudah sorted, ini safety net
                    const sorted = [...(result.recommendations || [])].sort((a, b) => (a.rank || 99) - (b.rank || 99));
                    return (
                      <>
                        {/* Ranking header */}
                        {sorted.length > 1 && (
                          <RankingHeader total={sorted.length} className="mb-3 px-1" />
                        )}
                        {sorted.map((plant, i) => {
                    const imageAvailable = hasPlantImage(plant);
                    const imageUrl = getPlantImageUrl(plant);
                    return (
                      <div
                        key={plant.rank || i}
                        onClick={() => setSelectedPlant(plant)}
                        className={`group mb-5 overflow-hidden border bg-elevated-alt shadow-lg transition-all duration-300 hover:-translate-y-1 hover:border-accent hover:shadow-2xl cursor-pointer ${
                          imageAvailable
                            ? 'rounded-2xl border-line-alt'
                            : 'rounded-xl border-accent/20'
                        }`}
                      >

                      {/* ================= IMAGE ================= */}

                      {imageAvailable && (
                        <div className="relative h-64 w-full overflow-hidden">
                          <img
                            src={imageUrl}
                            alt={plant.nama}
                            className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
                            onError={() => markPlantImageBroken(imageUrl)}
                          />

                          <div className="absolute inset-0 bg-gradient-to-t from-black/20 via-transparent to-transparent" />

                          {/* Rank badge overlay on image */}
                          {plant.rank && (
                            <div className="absolute top-3 right-3">
                              <PlantRankHeader rank={plant.rank} confidencePct={plant.confidence_pct} vertical />
                            </div>
                          )}
                        </div>
                      )}

                      {/* ================= CONTENT ================= */}

                      <div className={imageAvailable ? 'p-5' : 'p-4'}>

                        {/* Rank header (no-image cards) */}
                        {!imageAvailable && plant.rank && (
                          <div className="mb-3">
                            <PlantRankHeader rank={plant.rank} confidencePct={plant.confidence_pct} />
                          </div>
                        )}

                        {/* Header */}
                        <div className="flex items-start justify-between gap-3">

                          <div className="flex-1 min-w-0">

                            <h3 className="text-[22px] font-bold text-fg leading-tight">
                              {plant.nama}
                            </h3>

                            {plant.namaLatin && (
                              <p className="mt-1 text-[13px] italic text-accent-fg">
                                {plant.namaLatin}
                              </p>
                            )}

                          </div>

                          {plant.jurnal && (
                            <div className="rounded-full border border-accent/30 bg-accent/10 px-3 py-1 text-[11px] font-semibold text-accent-fg">
                              Jurnal
                            </div>
                          )}

                        </div>

                        {/* Confidence progress bar */}
                        {plant.confidence_pct && (
                          <ConfidenceBar confidencePct={plant.confidence_pct} className="mt-4" />
                        )}

                        {/* Alasan */}
                        <div className="mt-5 rounded-xl border border-line-alt bg-surface p-4">

                          <div className="mb-2 text-[11px] font-bold uppercase tracking-widest text-accent-fg">
                            Alasan Ilmiah
                          </div>

                          <p className="text-[13px] leading-7 text-fg-2">
                            {formatStaticText(plant.alasan)}
                          </p>

                        </div>

                        {/* Lingkungan */}

                        {plant.lingkungan_sesuai && (
                          <div className="mt-4 flex items-start gap-3">

                            <MapPin
                              size={16}
                              className="mt-1 shrink-0 text-accent-fg"
                            />

                            <span className="text-[13px] leading-6 text-fg-3">
                              {formatStaticText(plant.lingkungan_sesuai)}
                            </span>

                          </div>
                        )}

                        {/* PDF */}

                        {plant.pdf && (
                          <a
                            href={getPdfUrl(plant.pdf)}
                            target="_blank"
                            rel="noopener noreferrer"
                            onClick={(e) => e.stopPropagation()}
                            className="mt-5 flex items-center justify-between rounded-xl border border-line-alt bg-panel px-4 py-3 transition hover:border-accent hover:bg-elevated-alt"
                          >
                            <div className="flex items-center gap-3 overflow-hidden">

                              <BookOpen
                                size={16}
                                className="shrink-0 text-accent-fg"
                              />

                              <span className="truncate text-sm text-fg-2">
                                {plant.jurnal}
                              </span>

                            </div>

                            <ExternalLink
                              size={16}
                              className="text-fg-3"
                            />

                          </a>
                        )}

                      </div>
                      </div>
                        );
                      })}
                      </>
                    );
                  })()
                }
                {/* Empty state jika LLM selesai tapi tidak ada rekomendasi */}
                {!loadingLlm && (result.recommendations || []).length === 0 && result.saran_umum && (
                  <div className="bg-elevated-alt rounded-xl p-4 border border-dashed border-line-alt text-center text-[11px] text-fg-3">
                    Tidak ada rekomendasi spesifik untuk kondisi ini.
                  </div>
                )}
              </div>

              {/* Try again */}
              <button
                onClick={() => { setResult(null); setFile(null); setPreview(null); }}
                className="btn-secondary-action w-full mt-5 py-3 bg-elevated-alt hover:bg-muted text-fg-3 hover:text-fg rounded-xl text-sm font-medium transition-all duration-200 cursor-pointer flex items-center justify-center gap-2 border border-line-alt hover:border-fg-3"
              >
                <Camera size={16} /> Analisis Foto Lain
              </button>
            </div>
          )}
        </div>
      </div>
    </>
  );
}


const soils = {
  'dry barren soil with no vegetation': 'Tanah kering',
  'fertile dark soil with rich organic matter': 'Tanah subur',
  'rocky soil with stones and pebbles': 'Tanah berbatu',
  'sandy soil like beach sand': 'Tanah pasir',
  'clay soil that is sticky when wet': 'Tanah liat',
  'red laterite soil common in tropics': 'Tanah laterit',
  'compacted soil from foot traffic': 'Tanah padat',
};

const suns = {
  'direct bright sunlight shining on ground': 'Cahaya penuh',
  'partial shade with dappled sunlight through trees': 'Teduh sebagian',
  'full shade with no direct sunlight, dark area': 'Teduh penuh',
  'overcast cloudy lighting conditions': 'Kondisi mendung',
};

const moists = {
  'dry dusty environment with no water': 'Kering',
  'moderate moisture, normal soil moisture': 'Lembab normal',
  'wet damp environment, water visible or recent rain': 'Basah',
  'irrigated garden soil, clearly watered regularly': 'Terawat',
};
