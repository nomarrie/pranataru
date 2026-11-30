import { useState, useRef, useEffect, useCallback } from 'react';
import {
  Wind, Thermometer, Leaf, Mountain, Waves,
  ChevronDown, ChevronUp, Sparkles, Activity, MapPin, Navigation, BookOpen, ExternalLink
} from 'lucide-react';
import { analyzeLlm } from '../api';
import { PlantRankHeader, RankingHeader, ConfidenceBar } from './PlantRankBadge';
import logoVector from '../assets/logo.svg';

/* ── Helpers ───────────────────────────────────────────── */
function getScoreColor(s) {
  if (s >= 70) return '#EF4444';
  if (s >= 40) return '#F59E0B';
  return '#10B981';
}
function getScoreBg(s) {
  if (s >= 70) return 'rgba(239,68,68,0.12)';
  if (s >= 40) return 'rgba(245,158,11,0.12)';
  return 'rgba(16,185,129,0.12)';
}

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
const STATUS_LABEL = {
  Rendah: 'Perlu Penghijauan',
  Sedang: 'Prioritas Sedang',
  Tinggi: 'Prioritas Tinggi',
};

// degrees → compass cardinal
function headingLabel(h) {
  if (h == null) return null;
  const dirs = ['U','TL','T','TG','S','BD','B','BL'];
  return dirs[Math.round(h / 45) % 8];
}

function numberOrNull(value) {
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

function getHardwarePm(sensorData) {
  if (!sensorData) return { pm1: null, pm25: null, pm10: null, fresh: false };
  const pm1 = numberOrNull(sensorData.pm1_0);
  const pm25 = numberOrNull(sensorData.pm2_5);
  const pm10 = numberOrNull(sensorData.pm10);
  const ts = sensorData.recorded_at || sensorData.received_at;
  const ageMs = ts ? Date.now() - new Date(ts).getTime() : null;
  return {
    pm1,
    pm25,
    pm10,
    fresh: ageMs == null ? true : ageMs >= 0 && ageMs < 30000,
    recordedAt: ts || null,
  };
}

/* ── Stat cell ─────────────────────────────────────────── */
function StatCell({ icon: Icon, label, value, unit, color }) {
  const fmt = (v) => {
    if (v == null) return '—';
    if (typeof v !== 'number') return v;
    return v < 10 ? v.toFixed(2) : v.toFixed(1);
  };
  return (
    <div className="bg-glass/[0.04] rounded-2xl p-3 flex flex-col gap-1">
      <div className="flex items-center gap-1.5">
        <Icon size={11} className="text-fg-4" />
        <span className="text-[9px] font-bold text-fg-4 uppercase tracking-widest">{label}</span>
      </div>
      <div className="text-[15px] font-black font-mono leading-none" style={{ color: color || 'var(--fg-1)' }}>
        {fmt(value)}
        {value != null && unit && <span className="text-[10px] text-fg-4 font-sans font-normal ml-0.5">{unit}</span>}
      </div>
    </div>
  );
}

/* ── Plant card ────────────────────────────────────────── */
function PlantCard({ plant }) {
  return (
    <div className="bg-glass/[0.04] border border-accent/20 rounded-2xl p-4">
      <div className="flex justify-between items-start gap-2 mb-2">
        <div>
          <div className="font-bold text-[13px] text-fg-1">{plant.nama}</div>
          <div className="text-[10px] text-fg-4 italic">{plant.namaLatin}</div>
        </div>
        {plant.co2KgPerTahun && (
          <div className="shrink-0 bg-accent/15 text-accent-fg px-2 py-1 rounded-lg text-[10px] font-black font-mono">
            {plant.co2KgPerTahun} kg CO₂
          </div>
        )}
      </div>
      <p className="text-[11px] text-fg-3 leading-relaxed mb-2">{plant.alasan}</p>
      <div className="flex flex-wrap gap-1.5">
        {plant.category && (
          <span className="px-2 py-0.5 rounded-md bg-glass/[0.05] text-fg-3 text-[9px] font-bold uppercase tracking-widest">
            {plant.category}
          </span>
        )}
        {plant.suitability_score && (
          <span className="px-2 py-0.5 rounded-md bg-warning/10 text-warning-fg text-[9px] font-bold">
            {plant.suitability_score}% cocok
          </span>
        )}
      </div>
    </div>
  );
}

/* ══════════════════════════════════════════════════════════
   SHEET STATES: 'peek' | 'half' | 'full'
   peek  ≈ 72px  — only handle + score badge visible
   half  ≈ 50vh  — score + stats grid
   full  ≈ 88vh  — everything
══════════════════════════════════════════════════════════ */
const SHEET_HEIGHTS = { peek: '72px', half: '50dvh', full: 'calc(100dvh - env(safe-area-inset-top, 0px) - 2rem)' };

export default function KompasBottomSheet({ assessData, assessLoading, userPos, heading, iotSensorData }) {
  const [sheetState, setSheetState] = useState('peek');
  const [showModifiers, setShowModifiers] = useState(false);

  // AI state
  const [aiLoading,  setAiLoading]  = useState(false);
  const [aiText,     setAiText]     = useState('');
  const [aiDone,     setAiDone]     = useState(false);
  const [aiPlants,   setAiPlants]   = useState([]);
  const [aiKey,      setAiKey]      = useState(null);

  const [plantsLoading, setPlantsLoading] = useState(false);
  const [plantsLoadingText, setPlantsLoadingText] = useState("Mengambil data tanaman dari jurnal ilmiah...");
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
    if (!plantsLoading) return;
    const texts = [
      "Mengambil data tanaman dari jurnal ilmiah...",
      "Mengevaluasi kesesuaian lingkungan...",
      "Menghitung kecocokan berbasis AI...",
      "Menyusun alasan ilmiah (reasoning)...",
      "Memilih 10 kandidat tanaman terbaik..."
    ];
    let i = 0;
    setPlantsLoadingText(texts[0]);
    const interval = setInterval(() => {
      i = (i + 1) % texts.length;
      setPlantsLoadingText(texts[i]);
    }, 20000);
    return () => clearInterval(interval);
  }, [plantsLoading]);

  // Drag handling
  const dragStartY  = useRef(null);
  const dragStartState = useRef(null);

  // When location changes → reset AI
  useEffect(() => {
    const key = userPos ? `${userPos.lat?.toFixed(3)},${userPos.lng?.toFixed(3)}` : null;
    if (key !== aiKey) {
      setAiText(''); setAiDone(false); setAiPlants([]); setPlantsLoading(false);
    }
  }, [userPos, aiKey]);

  // When new assess data arrives → bump to 'half' if still at peek
  useEffect(() => {
    if (assessData && sheetState === 'peek') {
      setSheetState('half');
    }
  }, [assessData]);

  /* ── AI trigger ────────────────────────────────────── */
  const handleAnalyze = async () => {
    if (!assessData || aiLoading) return;
    const key = `${userPos?.lat?.toFixed(3)},${userPos?.lng?.toFixed(3)}`;
    const hw = getHardwarePm(iotSensorData);
    const satellitePm25 = numberOrNull(assessData.pm25?.value) ?? 0;
    const primaryPm25 = hw.pm25 ?? satellitePm25;
    setAiKey(key);
    setAiLoading(true);
    setAiText('');
    setAiDone(false);
    setAiPlants([]);
    setSheetState('full');

    setPlantsLoading(true);

    fetch('/api/v1/plant-advice/llm', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        area_type: assessData.location?.area_type || 'unknown',
        soil_desc: 'unknown',
        sun_desc: 'unknown',
        moist_desc: 'unknown',
        top_plants: []
      })
    })
    .then(r => r.json())
    .then(llmJson => {
      if (llmJson.success && llmJson.data && llmJson.data.recommendations) {
        setAiPlants(llmJson.data.recommendations);
      }
    })
    .catch(e => {
      console.error('Gagal mengambil rekomendasi tanaman:', e);
    })
    .finally(() => {
      setPlantsLoading(false);
    });

    const payload = {
      pm25:      primaryPm25,
      pm25_source: hw.pm25 != null ? 'hardware_pms_realtime' : (assessData.pm25?.method || 'satellite_or_model'),
      pm25_satellite_proxy: satellitePm25,
      ndvi:      assessData.ndvi_adjusted ?? assessData.ndvi?.value ?? 0,
      lst:       assessData.lst?.value ?? 0,
      no2:       assessData.no2?.value ?? 0,
      slope:     assessData.slope?.slope ?? 0,
      elevation: assessData.slope?.elevation ?? 0,
      water:     assessData.water?.occurrence ?? 0,
      area:      assessData.location?.area_type ?? 'unknown',
      status:    assessData.status ?? 'Sedang',
      
      // Inject physical hardware sensor data if available
      hw_pm1_0:  hw.pm1,
      hw_pm2_5:  hw.pm25,
      hw_pm10:   hw.pm10,
    };

    try {
      await analyzeLlm(payload, (chunk) => {
        const clean = chunk.replace(/<think>[\s\S]*?(?:<\/think>|$)/g, '').trimStart();
        setAiText(clean);
      });
      if (assessData.recommendations?.length > 0) setAiPlants(assessData.recommendations);
    } catch {
      setAiText('Gagal memuat analisis AI. Coba lagi.');
    } finally {
      setAiLoading(false);
      setAiDone(true);
    }
  };

  /* ── Drag / swipe handlers ─────────────────────────── */
  const cycleUp   = useCallback(() => {
    setSheetState(s => s === 'peek' ? 'half' : 'full');
  }, []);
  const cycleDown = useCallback(() => {
    setSheetState(s => s === 'full' ? 'half' : 'peek');
  }, []);

  const onTouchStart = (e) => {
    dragStartY.current     = e.touches[0].clientY;
    dragStartState.current = sheetState;
  };
  const onTouchEnd = (e) => {
    if (dragStartY.current == null) return;
    const delta = e.changedTouches[0].clientY - dragStartY.current;
    if (delta < -40) cycleUp();
    else if (delta > 40) cycleDown();
    dragStartY.current = null;
  };

  const score = assessData?.green_priority_score;
  const color = score != null ? getScoreColor(score) : '#64748B';
  const dir   = headingLabel(heading);

  /* ── PEEK BAR content ──────────────────────────────── */
  const PeekBar = () => (
    <div className="flex items-center justify-between px-5 py-2">
      <div className="flex items-center gap-3">
        {/* Score pill */}
        {score != null ? (
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl"
            style={{ background: getScoreBg(score), border: `1px solid ${color}30` }}>
            <div className="w-1.5 h-1.5 rounded-full animate-pulse" style={{ background: color }} />
            <span className="text-[11px] font-black font-mono" style={{ color }}>{score}</span>
            <span className="text-[9px] font-semibold text-fg-4">GPS</span>
          </div>
        ) : assessLoading ? (
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-glass/[0.04] border border-glass/[0.06]">
            <div className="w-3 h-3 border-2 border-accent border-t-transparent rounded-full animate-spin" />
            <span className="text-[10px] text-fg-4">Menganalisis...</span>
          </div>
        ) : (
          <span className="text-[11px] text-fg-5">Membaca GPS...</span>
        )}

        {/* Heading direction badge */}
        {dir && (
          <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-glass/[0.04]">
            <Navigation size={10} className="text-[#4285F4]"
              style={{ transform: `rotate(${heading ?? 0}deg)`, transition: 'transform 0.15s' }} />
            <span className="text-[10px] font-bold text-fg-3">{dir}</span>
          </div>
        )}
      </div>

      {/* Expand/collapse chevron */}
      <button onClick={cycleUp} className="w-7 h-7 rounded-xl flex items-center justify-center text-fg-5 hover:text-fg cursor-pointer">
        <ChevronUp size={16} />
      </button>
    </div>
  );

  /* ── FULL CONTENT ──────────────────────────────────── */
  const FullContent = () => {
    if (!assessData) return (
      <div className="px-5 pb-6 flex items-center gap-3">
        <div className="w-4 h-4 border-2 border-accent border-t-transparent rounded-full animate-spin" />
        <span className="text-sm text-fg-3">Menganalisis lingkungan...</span>
      </div>
    );

    const {
      status, pm25, ndvi, ndvi_adjusted, lst, no2, slope, water,
      location, modifier_breakdown: mb, base_rf_score, model_version, cached,
    } = assessData;
    const ndviVal = ndvi_adjusted ?? ndvi?.value;
    const pct     = Math.min(score || 0, 100);
    const hw = getHardwarePm(iotSensorData);
    const primaryPm25 = hw.pm25 ?? pm25?.value;

    return (
      <div className="px-5 pb-10 space-y-4">

        {/* Location header */}
        <div className="flex items-start justify-between">
          <div>
            <div className="flex items-center gap-2 mb-0.5">
              <div className="w-2 h-2 rounded-full animate-pulse" style={{ background: color, boxShadow: `0 0 8px ${color}` }} />
              <span className="text-[10px] font-bold uppercase tracking-widest" style={{ color }}>
                {STATUS_LABEL[status] || status}
              </span>
            </div>
            <h2 className="text-base font-bold text-fg capitalize">
              {location?.area_type || 'Lokasi Kamu'}
            </h2>
            <div className="flex items-center gap-1.5 mt-0.5">
              <MapPin size={10} className="text-fg-4" />
              <span className="text-[10px] text-fg-4 font-mono">
                {location?.lat?.toFixed(5)}, {location?.lon?.toFixed(5)}
              </span>
            </div>
          </div>
          <button onClick={cycleDown}
            className="w-8 h-8 rounded-xl bg-glass/[0.05] flex items-center justify-center text-fg-4 cursor-pointer">
            <ChevronDown size={16} />
          </button>
        </div>

        {/* Score display */}
        <div className="rounded-2xl p-4 text-center" style={{ background: getScoreBg(score) }}>
          <div className="text-5xl font-black font-mono leading-none mb-1" style={{ color }}>
            {score?.toFixed(0) || '—'}
          </div>
          <div className="text-[10px] font-bold uppercase tracking-widest mb-2.5" style={{ color }}>
            Skor Prioritas Hijau
          </div>
          <div className="w-full h-1.5 bg-shade/20 rounded-full overflow-hidden">
            <div className="h-full rounded-full transition-all duration-700" style={{ width: `${pct}%`, background: color }} />
          </div>
        </div>

        {/* Stats grid */}
        <div className="grid grid-cols-3 gap-2">
          <StatCell icon={Wind}        label={hw.pm25 != null ? 'PM2.5 HW' : 'PM2.5'} value={primaryPm25} unit="µg/m³" />
          <StatCell icon={Wind}        label="NO₂"     value={no2?.value}         unit="µmol"  />
          <StatCell icon={Thermometer} label="Suhu"    value={lst?.value}         unit="°C"    />
          <StatCell icon={Leaf}        label="NDVI"    value={ndviVal}            color="#10B981" />
          <StatCell icon={Mountain}    label="Elevasi" value={slope?.elevation}   unit="mdpl"  />
          <StatCell icon={Waves}       label="Air"     value={water?.occurrence}  unit="%"     />
        </div>

        {/* IoT Sensor card — real-time dari hardware Pi */}
        {iotSensorData && (
          <div className="rounded-2xl p-3.5" style={{ background: 'rgba(16,185,129,0.06)', border: '1px solid rgba(16,185,129,0.15)' }}>
            <div className="flex items-center justify-between gap-2 mb-2.5">
              <div className="flex items-center gap-2">
                <div className={`w-1.5 h-1.5 rounded-full ${hw.fresh ? 'bg-accent animate-pulse' : 'bg-warning'}`} />
                <span className="text-[9px] font-bold text-accent-fg uppercase tracking-widest">Sensor Fisik IoT</span>
              </div>
              <span className="text-[8px] font-bold uppercase tracking-widest text-fg-4">
                {hw.fresh ? 'Real-time' : 'Stale'}
              </span>
            </div>
            <div className="grid grid-cols-3 gap-2">
              {[
                // Always reserve these three cells. An em dash clearly says that
                // the paired device has not supplied a real particulate reading.
                { label: 'PM1.0', val: hw.pm1, unit: 'µg/m³' },
                { label: 'PM2.5', val: hw.pm25, unit: 'µg/m³', accent: true },
                { label: 'PM10', val: hw.pm10, unit: 'µg/m³' },
                iotSensorData.soil_moisture_percent != null && { label: 'Soil', val: iotSensorData.soil_moisture_percent, unit: '%' },
                iotSensorData.soil_raw != null && { label: 'Soil raw', val: iotSensorData.soil_raw, unit: 'ADC' },
                iotSensorData.light_lux != null && { label: 'Cahaya', val: iotSensorData.light_lux, unit: 'lux' },
                iotSensorData.temperature_c != null && { label: 'Suhu', val: iotSensorData.temperature_c, unit: '°C' },
                iotSensorData.humidity_percent != null && { label: 'Kelembapan', val: iotSensorData.humidity_percent, unit: '%' },
                iotSensorData.pressure_hpa != null && { label: 'Tekanan', val: iotSensorData.pressure_hpa, unit: 'hPa' },
              ].filter(Boolean).map(({ label, val, unit, accent }) => (
                <div key={label} className="bg-glass/[0.04] rounded-xl px-2 py-2 text-center">
                  <div className="text-[8px] font-bold text-fg-4 uppercase mb-0.5">{label}</div>
                  <div className="text-[13px] font-black font-mono" style={{ color: accent ? (() => { const v = val; return v <= 15 ? '#10B981' : v <= 35 ? '#F59E0B' : v <= 55 ? '#F97316' : '#EF4444'; })() : '#E2E8F0' }}>
                    {typeof val === 'number' ? val.toFixed(1) : val ?? '—'}
                  </div>
                  <div className="text-[8px] text-fg-5">{unit}</div>
                </div>
              ))}
            </div>
            {hw.pm1 == null && hw.pm25 == null && hw.pm10 == null && (
              <div className="mt-2 text-center text-[9px] text-fg-4">
                PM1.0/PM2.5/PM10 menunggu data dari PMS7003 atau sensor PM yang terhubung.
              </div>
            )}
          </div>
        )}


        {/* Modifier breakdown */}
        {mb && (
          <div>
            <button onClick={() => setShowModifiers(v => !v)}
              className="w-full flex justify-between items-center bg-glass/[0.04] hover:bg-glass/[0.06] rounded-2xl px-4 py-3 text-[10px] font-bold text-fg-3 uppercase tracking-wider transition-colors cursor-pointer">
              Faktor Penentu Skor
              <ChevronDown size={14} className={`text-fg-4 transition-transform duration-300 ${showModifiers ? 'rotate-180' : ''}`} />
            </button>
            {showModifiers && (
              <div className="bg-base rounded-b-2xl -mt-1 p-4 space-y-1.5">
                {[
                  ['Skor Dasar', mb.base_rf_score ?? base_rf_score ?? '—'],
                  [`Pengali Area (${location?.area_type})`, `×${mb.area_multiplier ?? 1}`],
                  ['Setelah Area', mb.after_area],
                  ['Faktor Elevasi', `×${mb.elevation_factor ?? 1}`],
                  ['Bonus Populasi', `+${mb.population_bonus ?? 0}`, true],
                  ['Penalti Industri', `+${mb.industry_penalty ?? 0}`, true],
                  ['Kepercayaan', `${((mb.distance_confidence ?? 1) * 100).toFixed(0)}%`],
                ].map(([label, val, highlight]) => (
                  <div key={label} className="flex justify-between text-[10px] py-1">
                    <span className="text-fg-4">{label}</span>
                    <span className={`font-bold ${highlight ? 'text-warning-fg' : 'text-fg-2'}`}>{val}</span>
                  </div>
                ))}
                <div className="h-px bg-glass/10 my-1" />
                <div className="flex justify-between text-sm font-black pt-1" style={{ color }}>
                  <span>SKOR AKHIR</span><span>{score}</span>
                </div>
              </div>
            )}
          </div>
        )}

        {/* AI Analyze button */}
        {!aiDone && !aiLoading && (
          <button onClick={handleAnalyze}
            className="btn-primary-action w-full py-4 rounded-2xl font-bold text-sm flex items-center justify-center gap-2.5 cursor-pointer transition-all duration-300 active:scale-95"
            style={{ background: 'linear-gradient(135deg,#10B981,#059669)', color: 'white', boxShadow: '0 4px 24px rgba(16,185,129,0.35)' }}>
            <img src={logoVector} alt="AI" className="w-4 h-4 drop-shadow-[0_0_8px_rgba(255,255,255,0.8)] brightness-[200] contrast-[200]" />
            Analisis Area Ini
          </button>
        )}

        {/* AI loading */}
        {aiLoading && (
          <div className="bg-base rounded-2xl p-4">
            <div className="flex items-center gap-2.5 mb-3">
              <div className="w-4 h-4 border-2 border-accent border-t-transparent rounded-full animate-spin" />
              <span className="text-xs text-accent-fg animate-pulse font-semibold">AI sedang menganalisis...</span>
            </div>
            {aiText && <p className="text-[11px] text-fg-3 leading-relaxed whitespace-pre-wrap">{aiText}</p>}
          </div>
        )}

        {/* AI result */}
        {aiDone && aiText && (
          <div>
            <div className="bg-base rounded-2xl p-4 mb-3">
              <div className="flex items-center gap-2 mb-3">
                <div className="w-6 h-6 rounded-lg bg-accent/20 flex items-center justify-center">
                  <img src={logoVector} alt="AI" className="w-3.5 h-3.5" />
                </div>
                <span className="text-[10px] font-bold text-accent-fg uppercase tracking-widest">Analisis AI</span>
              </div>
              <p className="text-[12px] text-fg-2 leading-relaxed whitespace-pre-wrap">{aiText}</p>
            </div>
            <button onClick={handleAnalyze}
              className="w-full py-2.5 rounded-2xl text-xs font-bold text-accent-fg border border-accent/30 hover:bg-accent/10 transition-all cursor-pointer">
              Analisis Ulang
            </button>
          </div>
        )}

        {/* Plant Recommendations Skeleton */}
        {plantsLoading && (
          <div className="pb-2 mt-4">
            <div className="flex items-center gap-2 text-[10px] font-bold text-fg-4 uppercase tracking-[0.15em] mb-3">
              <Leaf size={12} className="text-accent-fg" />
              <span className="animate-pulse transition-opacity duration-300">{plantsLoadingText}</span>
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

        {/* Plant recommendations — muncul langsung dari assessData atau setelah AI selesai */}
        {(() => {
          if (plantsLoading) return null;
          const plants = aiDone && aiPlants.length > 0 ? aiPlants : (assessData?.recommendations || []);
          if (plants.length === 0) return null;
          // Sort by rank (1..N)
          const sorted = [...plants].sort((a, b) => (a.rank || 99) - (b.rank || 99));
          return (
            <div className="mt-4">
              <div className="flex items-center gap-2 mb-2">
                <div className="w-6 h-6 rounded-xl bg-accent/15 flex items-center justify-center">
                  <Leaf size={13} className="text-accent-fg" />
                </div>
                <span className="text-[10px] font-bold text-accent-fg uppercase tracking-widest">Rekomendasi Tanaman</span>
              </div>
              {sorted.length > 1 && (
                <RankingHeader total={sorted.length} className="mb-3" />
              )}
              <div className="space-y-4">
                {sorted.map((r, i) => {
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

                        {/* Info tags */}
                        <div className="mt-3.5 flex flex-wrap gap-1.5">
                          {r.co2KgPerTahun && (
                            <span className="px-2 py-0.5 rounded-md bg-accent/15 text-accent-fg text-[9px] font-black font-mono">
                              {r.co2KgPerTahun} kg CO₂
                            </span>
                          )}
                          {r.category && (
                            <span className="px-2 py-0.5 rounded-md bg-glass/[0.05] text-fg-3 text-[9px] font-bold uppercase tracking-widest">
                              {r.category}
                            </span>
                          )}
                          {r.suitability_score && (
                            <span className="px-2 py-0.5 rounded-md bg-warning/10 text-warning-fg text-[9px] font-bold">
                              {r.suitability_score}% cocok
                            </span>
                          )}
                        </div>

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
          );
        })()}

        {/* Responsible AI */}
        <div className="p-3.5 rounded-2xl bg-warning/5 border border-warning/15">
          <p className="text-[9px] font-bold text-warning-fg uppercase tracking-widest mb-1">Responsible AI</p>
          <p className="text-[10px] text-fg-3 leading-relaxed">
            Rekomendasi berbasis sensor, citra satelit, dan model AI. Validasi lapangan tetap diperlukan sebelum penanaman.
          </p>
        </div>
      </div>
    );
  };

  /* ── Render ────────────────────────────────────────── */
  return (
    <div
      onTouchStart={onTouchStart}
      onTouchEnd={onTouchEnd}
      className="absolute bottom-0 left-0 right-0 z-[1000] flex flex-col"
      style={{
        height: SHEET_HEIGHTS[sheetState],
        transition: 'height 0.4s cubic-bezier(0.32,0.72,0,1)',
        background: 'linear-gradient(to bottom,rgb(var(--overlay-rgb) / 0.97),rgb(var(--overlay-alt-rgb) / 0.99))',
        backdropFilter: 'blur(24px)',
        borderRadius: '20px 20px 0 0',
        borderTop: '1px solid rgb(var(--glass-rgb) / 0.08)',
        overflow: 'hidden',
        willChange: 'height',
      }}
    >
      {/* Drag handle — always visible */}
      <div className="flex justify-center pt-2.5 pb-1 cursor-pointer select-none" onClick={() => setSheetState(s => s === 'peek' ? 'half' : s === 'half' ? 'full' : 'peek')}>
        <div className="w-9 h-1 rounded-full bg-glass/[0.15]" />
      </div>

      {/* Peek bar — always visible */}
      <PeekBar />

      {/* Scrollable full content — only visible when not peeking */}
      {sheetState !== 'peek' && (
        <div className="flex-1 overflow-y-auto min-h-0 custom-scrollbar pb-10">
          <FullContent />
        </div>
      )}
    </div>
  );
}
