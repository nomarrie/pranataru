import { useState, useEffect } from 'react';
import { X, ChevronDown, Leaf, Wind, Thermometer, Droplets, Mountain, Waves, Globe, BookOpen, ExternalLink, Flame, AlertTriangle } from 'lucide-react';
import Tooltip from './Tooltip';
import { PlantRankHeader, RankingHeader, ConfidenceBar } from './PlantRankBadge';
import logoVector from '../assets/logo.svg';

function getScoreColor(score) {
  if (score >= 70) return '#EF4444';
  if (score >= 40) return '#F59E0B';
  return '#10B981';
}
function getBgScoreColor(score) {
  if (score >= 70) return '#fbdce0';
  if (score >= 40) return '#fdf8e2';
  return '#d1fae5';
}

const STATUS_LABEL = { Rendah: 'Perlu Penghijauan', Sedang: 'Prioritas Sedang', Tinggi: 'Prioritas Tinggi' };

// Format **bold** to <strong>bold</strong> directly for static text
function formatStaticText(raw) {
  if (!raw || typeof raw !== 'string') return raw;
  const parts = raw.split('**');
  return parts.map((part, index) => {
    if (index % 2 === 1) {
      return <strong key={index} className="text-fg font-bold">{part}</strong>;
    }
    return <span key={index}>{part}</span>;
  });
}

export default function AssessResultCard({ data, onClose, onViewCesium, isCesiumMode, onCloseCesium }) {
  const [showModifiers, setShowModifiers] = useState(false);
  const [loadingText, setLoadingText] = useState("Menyusun Rekomendasi Jurnal...");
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

  useEffect(() => {
    if (!data?.isLoadingPlants) return;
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
    }, 20000);
    return () => clearInterval(interval);
  }, [data?.isLoadingPlants]);

  if (!data) return null;

  const {
    location,
    pm25,
    ndvi,
    ndvi_adjusted,
    green_priority_score,
    status,
    recommendations,
    reasoning,
    modifier_breakdown: mb,
    base_rf_score,
    model_version,
    cached,
    isAnalyzingLLM,
    isLoadingPlants,
    lst,
    no2,
    slope,
    water,
    karhutla_risk

  } = data;
  const color = getScoreColor(green_priority_score);
  const bgColor = getBgScoreColor(green_priority_score);
  const ndviValue = ndvi_adjusted ?? ndvi?.value;
  const pct = Math.min(green_priority_score, 100);

  return (
    <div className="
      absolute z-[2100] bg-surface
      text-sm text-fg rounded-xl flex flex-col shadow-2xl

      inset-x-3 bottom-3 max-h-[85dvh]
      md:inset-x-auto md:bottom-6 md:left-6 md:w-[380px] md:max-h-[82vh] md:rounded-2xl
      
      animate-[slideIn_0.3s_ease-out]
    ">

      <div className="flex justify-end p-3 pb-0 shrink-0">
        <button
          onClick={onClose}
          aria-label="Tutup hasil analisis"
          className="w-8 h-8 rounded-lg bg-elevated hover:bg-strong flex items-center justify-center text-fg-3 hover:text-fg transition-colors cursor-pointer"
        >
          <X size={16} />
        </button>
      </div>

      <div className="p-5 md:p-6 pt-2 overflow-y-auto custom-scrollbar flex-1 min-h-0">

        <div className="rounded-2xl p-5 mb-5 text-center" style={{ background: `${color}12` }}>
          <div
            className="w-36 h-36 rounded-full flex items-center justify-center mx-auto mb-3"
            style={{
              background: `conic-gradient(${color} ${green_priority_score * 3.6
                }deg, ${bgColor} 0deg)`,
            }}
          >
            <div className="w-28 h-28 bg-white rounded-full flex items-center justify-center">
              <span
                className="text-4xl font-black"
                style={{ color }}
              >
                {green_priority_score}
              </span>
            </div>
          </div>
          <div className="text-[11px] font-bold mb-3" style={{ color }}>
            <Tooltip text="Green Priority Score" content="Skor darurat penghijauan berdasarkan kepadatan populasi, suhu, polusi, dan minimnya ruang hijau.">
              Skor Prioritas Hijau
            </Tooltip>
          </div>
          <div className="w-full h-1.5 bg-shade/20 rounded-md overflow-hidden mb-3">
            <div className="h-full rounded-md transition-all duration-700" style={{ width: `${pct}%`, background: color }} />
          </div>
          <div className="flex items-center justify-center gap-2 flex-wrap">
            <span
              className="px-3 py-1 rounded-lg text-[11px] font-bold capitalize"
              style={{ background: `${color}20`, color }}
            >
              {location.area_type}
            </span>
            <span
              className="px-3 py-1 rounded-lg text-[11px] font-bold"
              style={{ background: `${color}20`, color }}
            >
              {STATUS_LABEL[status] || status}
            </span>
          </div>
          <div className="text-[11px] text-fg-3 font-mono mt-3">
            {location.lat.toFixed(4)}, {location.lon.toFixed(4)}
          </div>

          {/* ── Tombol 3D View (Desktop only) ─────────────────────────────── */}
          {!isCesiumMode && onViewCesium && (
            <div className="hidden md:block">
              <button
                onClick={() => onViewCesium(location.lat, location.lon)}
                className="
                  mt-3 w-full flex items-center justify-center gap-2
                  px-4 py-2.5 rounded-xl
                  bg-primary/10 hover:bg-primary/20
                  text-primary-fg hover:text-fg
                  text-[11px] font-bold tracking-wide
                  border border-primary/30 hover:border-primary/60
                  shadow-[0_0_15px_rgba(59,130,246,0.1)]
                  hover:shadow-[0_0_25px_rgba(59,130,246,0.25)]
                  hover:scale-[1.02] active:scale-[0.98]
                  transition-all duration-300 cursor-pointer
                  group
                "
                title="Buka tampilan 3D Globe Lokasi Ini"
              >
                <div className="w-6 h-6 rounded-lg bg-primary/20 group-hover:bg-primary
                  flex items-center justify-center transition-all duration-300">
                  <Globe size={14} className="text-primary-fg group-hover:text-white transition-colors duration-300" />
                </div>
                <div className="flex flex-col items-start leading-tight">
                  <span>Lihat 3D Lokasi Ini</span>
                  <span className="text-[9px] text-primary-fg/70 group-hover:text-primary-fg/90 font-medium transition-colors">CesiumJS Globe + Mapbox Satellite</span>
                </div>
                {/* Pulse dot */}
                <div className="relative flex h-1.5 w-1.5 ml-auto">
                  <div className="animate-ping absolute inline-flex h-full w-full rounded-full bg-primary/60 group-hover:bg-white/60 transition-colors" />
                  <div className="relative inline-flex rounded-full h-1.5 w-1.5 bg-primary group-hover:bg-white transition-colors" />
                </div>
              </button>
            </div>
          )}
          {/* ── Tombol Tutup 3D Mode (Desktop only) ─────────────────────────────── */}
          {isCesiumMode && onCloseCesium && (
            <div className="hidden md:block">
              <button
                onClick={onCloseCesium}
                className="
                  mt-3 w-full flex items-center justify-center gap-2
                  px-4 py-2.5 rounded-xl
                  bg-red-500/10 hover:bg-red-500/20
                  text-danger-fg hover:text-fg
                  text-[11px] font-bold tracking-wide
                  border border-red-500/30 hover:border-red-500/60
                  shadow-[0_0_15px_rgba(239,68,68,0.1)]
                  hover:shadow-[0_0_25px_rgba(239,68,68,0.25)]
                  hover:scale-[1.02] active:scale-[0.98]
                  transition-all duration-300 cursor-pointer
                  group
                "
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                  strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"
                  className="group-hover:-translate-x-1 transition-transform duration-300">
                  <path d="M19 12H5M12 19l-7-7 7-7" />
                </svg>
                Kembali ke 2D
              </button>
            </div>
          )}
        </div>

        <div className="grid grid-cols-2 md:grid-cols-3 gap-2.5 mb-5">
          <StatCell icon={Wind} label="Polusi" value={pm25?.value} unit="µg/m³"
            tooltip={{ text: 'PM2.5', content: 'Partikel halus. Batas aman WHO: < 15 µg/m³.' }} />
          <StatCell icon={Wind} label="NO₂" value={no2?.value} unit="µmol"
            tooltip={{ text: 'NO₂', content: 'Nitrogen Dioksida hasil pembakaran (satelit).' }} />
          <StatCell icon={Thermometer} label="Suhu" value={lst?.value} unit="°C"
            tooltip={{ text: 'LST', content: 'Land Surface Temperature rata-rata siang hari.' }} />
          <StatCell icon={Leaf} label="NDVI" value={ndviValue} unit=""
            tooltip={{ text: 'NDVI', content: 'Indeks kerapatan vegetasi. 1.0 = sangat rindang.' }} />
          <StatCell icon={Mountain} label="Elevasi" value={slope?.elevation} tooltip={{ text: 'Elevasi', content: 'Ketinggian lokasi terhadap permukaan laut.' }} unit="mdpl" />
          <StatCell
            icon={Waves}
            label="Air"
            value={water?.occurrence}
            unit="%"
            tooltip={{
              text: "Kemunculan Air",
              content:
                "Menunjukkan persentase kemunculan badan air pada lokasi berdasarkan data satelit",
            }}
          />
        </div>

        {karhutla_risk && (
          <div className={`p-3.5 rounded-xl mb-5 border transition-all ${
            karhutla_risk.score >= 56
              ? 'bg-red-500/10 border-red-500/30'
              : karhutla_risk.score >= 31
              ? 'bg-amber-500/10 border-amber-500/30'
              : 'bg-emerald-500/10 border-emerald-500/30'
          }`}>
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-1.5 font-bold text-xs">
                <Flame size={15} className={karhutla_risk.score >= 56 ? 'text-red-500 animate-pulse' : 'text-amber-500'} />
                <span className="text-fg font-semibold">Risiko Karhutla: {karhutla_risk.score}%</span>
              </div>
              <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                karhutla_risk.score >= 56
                  ? 'bg-red-500/20 text-red-400'
                  : karhutla_risk.score >= 31
                  ? 'bg-amber-500/20 text-amber-400'
                  : 'bg-emerald-500/20 text-emerald-400'
              }`}>
                {karhutla_risk.level}
              </span>
            </div>
            <p className="text-[11px] text-fg-3 leading-relaxed mb-2">
              {karhutla_risk.action}
            </p>
            <div className="text-[10px] text-fg-4 font-mono bg-base/50 px-2 py-1 rounded">
              Bahan bakar: {karhutla_risk.fuel_type}
            </div>
          </div>
        )}

        <div className="bg-base rounded-xl p-4 mb-5">
          <div className="text-[10px] font-bold text-accent-fg uppercase tracking-[0.15em] mb-2.5 flex items-center gap-1.5">
            <img src={logoVector} alt="AI" className="w-3.5 h-3.5" />
            <Tooltip text="AI Recommendation" content="Ringkasan cerdas yang dihasilkan AI dari faktor lingkungan lahan.">Analisis AI</Tooltip>
          </div>
          {isAnalyzingLLM ? (
            <div className="flex items-center gap-2 py-2">
              <div className="w-4 h-4 border-2 border-accent border-t-transparent rounded-full animate-spin" />
              <span className="text-xs text-accent-fg animate-pulse">Memuat laporan...</span>
            </div>
          ) : (
            <div className="text-[12px] text-fg-2 leading-relaxed whitespace-pre-wrap">{formatStaticText(reasoning)}</div>
          )}
        </div>


        {mb && (
          <div className="mb-5">
            <button
              onClick={() => setShowModifiers(!showModifiers)}
              className="w-full flex justify-between items-center bg-elevated hover:bg-strong rounded-xl px-4 py-3 text-[11px] font-bold text-fg-2 uppercase tracking-[0.12em] transition-colors cursor-pointer"
            >
              Faktor Penentu Skor
              <ChevronDown size={16} className={`text-fg-4 transition-transform duration-200 ${showModifiers ? 'rotate-180' : ''}`} />
            </button>
            {showModifiers && (
              <div className="bg-base rounded-b-xl -mt-1 p-4 pt-4 space-y-1">
                <ModRow label="Skor Dasar" value={mb.base_rf_score ?? base_rf_score ?? '—'} />
                <ModRow label={`Pengali Area (${location.area_type})`} value={`×${mb.area_multiplier ?? 1}`} />
                <ModRow label="Setelah Area" value={mb.after_area} />
                <ModRow label="Faktor Elevasi" value={`×${mb.elevation_factor ?? 1}`} />
                <ModRow label="Bonus Populasi" value={`+${mb.population_bonus ?? 0}`} highlight />
                <ModRow label="Penalti Industri" value={`+${mb.industry_penalty ?? 0}`} highlight />
                <ModRow label="Tingkat Kepercayaan" value={`${((mb.distance_confidence ?? 1) * 100).toFixed(0)}%`} />
                <div className="h-px bg-elevated !my-2" />
                <div className="flex justify-between items-center text-sm font-black pt-1" style={{ color }}>
                  <span>SKOR AKHIR</span>
                  <span>{green_priority_score}</span>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Nearest Stations */}
        {location.nearest_stations?.length > 0 && (
          <div className="mb-5">
            <div className="text-[10px] font-bold text-fg-4 uppercase tracking-[0.15em] mb-2.5">Stasiun Pemantau</div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {location.nearest_stations.slice(0, 4).map((s, i) => (
                <div key={i} className="bg-elevated rounded-lg px-3 py-2.5 flex justify-between items-center">
                  <span className="text-[12px] font-bold text-fg-1 truncate mr-2">{s.kota || '—'}</span>
                  <span className="text-[10px] font-mono text-fg-4 whitespace-nowrap">{s.distance_km ?? '?'} km</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Plant Recommendations Skeleton */}
        {isLoadingPlants && (
          <div className="pb-2">
            <div className="flex items-center gap-2 text-[10px] font-bold text-fg-4 uppercase tracking-[0.15em] mb-3">
              <Leaf size={12} className="text-accent-fg" />
              <span className="animate-pulse transition-opacity duration-300">{loadingText}</span>
            </div>
            <div className="space-y-3">
              {[1, 2].map(i => (
                <div key={i} className="bg-base rounded-xl p-4 animate-pulse">
                  <div className="h-3 bg-elevated rounded w-2/3 mb-2" />
                  <div className="h-2 bg-elevated rounded w-1/3 mb-4" />
                  <div className="h-2 bg-elevated rounded w-full mb-1.5" />
                  <div className="h-2 bg-elevated rounded w-5/6" />
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Plant Recommendations */}
        {!isLoadingPlants && recommendations?.length > 0 && (
          <div className="pb-2">
            <div className="flex items-center justify-between mb-2.5">
              <div className="flex items-center gap-1.5 text-[10px] font-bold text-accent-fg uppercase tracking-[0.15em]">
                <Leaf size={12} />
                Rekomendasi dari Jurnal
              </div>
            </div>
            {recommendations.length > 1 && (
              <RankingHeader total={recommendations.length} className="mb-3" />
            )}
            <div className="space-y-4">
              {[...recommendations]
                .sort((a, b) => (a.rank || 99) - (b.rank || 99))
                .map((r, i) => {
                const imageAvailable = hasPlantImage(r);
                const imageUrl = getPlantImageUrl(r);
                return (
                  <div
                    key={r.rank || i}
                    className={`group overflow-hidden border bg-base shadow-lg transition-all duration-300 hover:-translate-y-1 hover:border-accent hover:shadow-2xl ${
                      imageAvailable
                        ? 'rounded-2xl border-line'
                        : 'rounded-xl border-accent/20'
                    }`}
                  >
                  {/* ================= IMAGE ================= */}
                  {imageAvailable && (
                    <div className="relative h-48 sm:h-56 w-full overflow-hidden">
                      <img
                        src={imageUrl}
                        alt={r.nama}
                        className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
                        onError={() => markPlantImageBroken(imageUrl)}
                      />
                      <div className="absolute inset-0 bg-gradient-to-t from-base via-base/50 to-transparent" />
                      {/* Rank overlay on image */}
                      {r.rank && (
                        <div className="absolute top-3 right-3">
                          <PlantRankHeader rank={r.rank} confidencePct={r.confidence_pct} vertical />
                        </div>
                      )}
                    </div>
                  )}

                  {/* ================= CONTENT ================= */}
                  <div className={`${imageAvailable ? 'p-5 -mt-10 relative z-10' : 'p-4'}`}>

                    {/* Rank header (no-image cards) */}
                    {!imageAvailable && r.rank && (
                      <div className="mb-3">
                        <PlantRankHeader rank={r.rank} confidencePct={r.confidence_pct} />
                      </div>
                    )}

                    {/* Header */}
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex-1 min-w-0">
                        <h3 className="text-[18px] font-bold text-fg leading-tight">
                          {r.nama}
                        </h3>
                        {r.namaLatin && (
                          <p className="mt-0.5 text-[12px] italic text-accent-fg">
                            {r.namaLatin}
                          </p>
                        )}
                      </div>
                      {r.jurnal && (
                        <div className="rounded-full border border-accent/30 bg-accent/10 px-2.5 py-1 text-[10px] font-bold uppercase text-accent-fg shrink-0 backdrop-blur-md shadow-sm">
                          Jurnal
                        </div>
                      )}
                    </div>

                    {/* Alasan */}
                    <div className="mt-4 rounded-xl border border-line bg-surface/80 p-3.5 backdrop-blur-sm shadow-inner">
                      <div className="mb-1.5 text-[10px] font-bold uppercase tracking-widest text-accent-fg">
                        Alasan Ilmiah
                      </div>
                      <p className="text-[12px] leading-relaxed text-fg-2">
                        {formatStaticText(r.alasan)}
                      </p>
                    </div>

                    {/* Confidence bar */}
                    {r.confidence_pct && (
                      <ConfidenceBar confidencePct={r.confidence_pct} className="mt-3" />
                    )}

                    {/* Lingkungan */}
                    {r.lingkungan_sesuai && (
                      <div className="mt-3.5 flex items-start gap-2 text-[11px] text-fg-3 leading-relaxed">
                        <Mountain size={14} className="shrink-0 mt-0.5 text-accent-fg" />
                        <span>{formatStaticText(r.lingkungan_sesuai)}</span>
                      </div>
                    )}

                    {/* PDF */}
                    {r.pdf && (
                      <a
                        href={`/jurnal/${encodeURIComponent(r.pdf)}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        onClick={(e) => e.stopPropagation()}
                        className="mt-4 flex items-center justify-between rounded-xl border border-line bg-panel/80 px-4 py-3 transition-all hover:border-accent hover:bg-elevated-alt group/link"
                      >
                        <div className="flex items-center gap-3 overflow-hidden">
                          <BookOpen size={16} className="shrink-0 text-accent-fg" />
                          <span className="truncate text-xs font-medium text-fg-2 group-hover/link:text-fg">
                            {r.jurnal || "Buka PDF Jurnal"}
                          </span>
                        </div>
                        <ExternalLink size={16} className="text-fg-4 group-hover/link:text-accent-fg transition-colors" />
                      </a>
                    )}
                  </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

/* ── Sub-components ────────────────────────── */

function StatCell({ icon: Icon, label, value, unit, tooltip }) {
  const content = (
    <div className="bg-elevated rounded-xl p-3">
      <div className="flex items-center gap-1.5 mb-1.5">
        <Icon size={12} className="text-fg-4" />
        <span className="text-[10px] font-bold text-fg-4 uppercase tracking-wider">
          {tooltip ? <Tooltip text={tooltip.text} content={tooltip.content}>{label}</Tooltip> : label}
        </span>
      </div>
      <div className="text-[15px] font-black font-mono text-fg-1 leading-none">
        {value ?? '—'}
        {unit && <span className="text-[10px] text-fg-4 font-sans font-medium ml-1">{unit}</span>}
      </div>
    </div>
  );
  return content;
}

function ModRow({ label, value, highlight }) {
  return (
    <div className="flex justify-between items-center text-[11px] py-1.5">
      <span className="text-fg-4">{label}</span>
      <span className={`font-bold ${highlight ? 'text-warning-fg' : 'text-fg-2'}`}>{value}</span>
    </div>
  );
}
