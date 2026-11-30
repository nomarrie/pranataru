import { useState, useEffect } from 'react';
import { X, Leaf, Wind, TrendingUp, RotateCcw, Upload, ShieldAlert, CheckCircle2, Database } from 'lucide-react';
import NdviChart from './NdviChart';
import AiEvidencePanel from './AiEvidencePanel';
import Tooltip from './Tooltip';
import { getNdviHistory, getRecommendation, getCo2, classifyLocation, overrideAreaType, invalidateReading, uploadPhoto, getExternalContext } from '../api';

function getScoreColor(s) { return s >= 70 ? 'text-danger' : s >= 40 ? 'text-warning' : 'text-accent'; }
function getScoreBg(s) { return s >= 70 ? 'bg-danger/10 border-danger/30' : s >= 40 ? 'bg-warning/10 border-warning/30' : 'bg-accent/10 border-accent/30'; }

const AREA_TYPES = ['kota', 'industrial', 'pantai', 'desa', 'hutan', 'lahan_kosong', 'tegalan', 'gurun', 'unknown'];

export default function DetailPanel({ location, onClose, showToast, onChanged }) {
  const [ndviData, setNdviData] = useState([]);
  const [recommendation, setRecommendation] = useState(null);
  const [co2, setCo2] = useState(null);
  const [classifying, setClassifying] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [savingArea, setSavingArea] = useState(false);
  const [invalidating, setInvalidating] = useState(false);
  const [refreshingSources, setRefreshingSources] = useState(false);

  useEffect(() => {
    if (!location?.id) return;
    getNdviHistory(location.id).then(setNdviData).catch(() => {});
    getRecommendation(location.id).then(r => setRecommendation(r.plants || [])).catch(() => {});
    getCo2(location.id).then(setCo2).catch(() => {});
  }, [location?.id]);

  const score = location.latest_score || location || {};
  const cls = getScoreColor(score.green_priority_score);

  const handleClassify = async () => {
    setClassifying(true);
    try {
      await classifyLocation(location.id);
      showToast?.('Area berhasil diklasifikasi ulang', 'success');
      onChanged?.();
    } catch (e) { showToast?.(`Klasifikasi gagal: ${e.message}`, 'danger'); }
    setClassifying(false);
  };

  const handleAreaOverride = async (areaType) => {
    setSavingArea(true);
    try {
      await overrideAreaType(location.id, areaType);
      showToast?.(`Area diubah ke ${areaType}`, 'success');
      onChanged?.();
    } catch (e) { showToast?.(`Override gagal: ${e.message}`, 'danger'); }
    setSavingArea(false);
  };

  const handleInvalidateLatest = async () => {
    if (!location.latest_reading_id) return;
    setInvalidating(true);
    try {
      await invalidateReading(location.latest_reading_id, 'Ditandai invalid dari dashboard');
      showToast?.('Reading terbaru ditandai invalid', 'success');
      onChanged?.();
    } catch (e) { showToast?.(`Gagal menandai invalid: ${e.message}`, 'danger'); }
    setInvalidating(false);
  };

  const handleRefreshSources = async () => {
    setRefreshingSources(true);
    try {
      await getExternalContext(location.id);
      showToast?.('Data sources eksternal diperbarui', 'success');
      onChanged?.();
    } catch (e) {
      showToast?.(`Gagal update data sources: ${e.message}`, 'danger');
    }
    setRefreshingSources(false);
  };

  return (
    <div className="p-5 space-y-5 relative">
      <div className="sticky top-0 z-50 -mx-5 -mt-5 p-5 pb-4 bg-dark-800/95 backdrop-blur-xl flex items-start justify-between border-b border-dark-700/50 shadow-sm">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-lg font-semibold text-dark-100 capitalize">{location.area_type || 'Unknown'}</h3>
            <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-semibold ${cls}`}>{score.status || '—'}</span>
          </div>
          <p className="text-xs text-dark-400 font-mono mt-0.5">{location.lat?.toFixed(5)}, {location.lon?.toFixed(5)}</p>
        </div>
        <button onClick={onClose} aria-label="Tutup detail lokasi" className="p-1.5 rounded-lg bg-dark-900/50 hover:bg-dark-700 text-dark-400 hover:text-dark-200 transition-colors cursor-pointer"><X size={18} /></button>
      </div>

      <div className={`flex items-center justify-center p-6 rounded-xl border ${getScoreBg(score.green_priority_score)}`}>
        <div className="text-center">
          <div className={`text-5xl font-bold font-mono ${cls}`}>{score.green_priority_score?.toFixed(0) || '—'}</div>
          <div className="text-xs text-dark-400 mt-1">
            <Tooltip text="Green Priority Score" content="Skor (0-100) yang mengindikasikan tingkat urgensi kebutuhan penghijauan di area ini. Semakin tinggi, semakin mendesak.">Skor Prioritas Hijau</Tooltip>
          </div>
          <div className="mt-2 text-xs text-dark-300 max-w-xs leading-relaxed">{score.reasoning}</div>
          <div className="mt-3 text-[10px] text-dark-400 max-w-xs leading-relaxed">
            Decision support: skor membantu prioritas awal, bukan keputusan final lapangan.
          </div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div className="p-3 rounded-lg bg-dark-800/50 border border-dark-700">
          <div className="flex items-center gap-2 text-xs text-dark-400 mb-1">
            <Wind size={14} /> <Tooltip text="PM2.5 (Particulate Matter)" content="Partikel udara yang sangat kecil. Batas aman WHO adalah < 15 µg/m³.">PM2.5</Tooltip>
          </div>
          <div className="text-lg font-semibold font-mono text-dark-100">{score.pm25_avg?.toFixed(1) || '—'} <span className="text-xs text-dark-400">µg/m³</span></div>
        </div>
        <div className="p-3 rounded-lg bg-dark-800/50 border border-dark-700">
          <div className="flex items-center gap-2 text-xs text-dark-400 mb-1">
            <Leaf size={14} /> <Tooltip text="NDVI (Kerapatan Vegetasi)" content="Rentang -1 sampai +1. Angka mendekati +1 berarti vegetasi sangat lebat.">NDVI</Tooltip>
          </div>
          <div className="text-lg font-semibold font-mono text-dark-100">{score.ndvi_value?.toFixed(2) || '—'}</div>
        </div>
      </div>

      <AiEvidencePanel location={location} score={score} />

      <button
        onClick={handleRefreshSources}
        disabled={refreshingSources}
        className="w-full py-2 rounded-lg bg-dark-800/50 border border-dark-700 text-dark-200 text-xs hover:bg-dark-700 transition disabled:opacity-50 cursor-pointer flex items-center justify-center gap-2"
      >
        <Database size={14} />
        {refreshingSources ? 'Memperbarui data...' : 'Perbarui sumber data'}
      </button>

      <div className="p-3 rounded-lg bg-dark-800/50 border border-dark-700 space-y-3">
        <div className="flex items-center justify-between gap-3">
          <div>
            <div className="text-xs text-dark-400">Intervensi Manual</div>
            <div className="text-sm text-dark-100">Override tipe area</div>
          </div>
          <select
            value={location.area_type || 'unknown'}
            disabled={savingArea}
            onChange={(e) => handleAreaOverride(e.target.value)}
            className="bg-dark-900 border border-dark-600 rounded-lg px-2 py-1.5 text-xs text-dark-100 capitalize disabled:opacity-50"
          >
            {AREA_TYPES.map(type => <option key={type} value={type}>{type}</option>)}
          </select>
        </div>
        {location.latest_reading_id && (
          <button
            onClick={handleInvalidateLatest}
            disabled={invalidating || location.latest_reading_is_valid === 0}
            className="w-full py-2 rounded-lg border border-warning/30 text-warning text-xs hover:bg-warning/10 transition disabled:opacity-50 disabled:hover:bg-transparent cursor-pointer flex items-center justify-center gap-2"
          >
            {location.latest_reading_is_valid === 0 ? <CheckCircle2 size={14} /> : <ShieldAlert size={14} />}
            {location.latest_reading_is_valid === 0 ? 'Reading terbaru sudah invalid' : invalidating ? 'Menandai invalid...' : 'Tandai reading terbaru invalid'}
          </button>
        )}
      </div>

      {(location.area_type === 'unknown' || location.area_type === null) && (
        <button onClick={handleClassify} disabled={classifying}
          className="w-full py-2 rounded-lg bg-primary/10 border border-primary/30 text-primary-light text-sm hover:bg-primary/20 transition-all duration-200 disabled:opacity-50 cursor-pointer flex items-center justify-center gap-2">
          <RotateCcw size={14} className={classifying ? 'animate-spin' : ''} />
          {classifying ? 'Mengklasifikasi...' : 'Klasifikasi Area'}
        </button>
      )}

      <div>
        <div className="flex items-center gap-2 text-xs text-dark-400 mb-3"><TrendingUp size={14} /> Riwayat NDVI</div>
        <NdviChart data={ndviData} />
      </div>

      {recommendation?.length > 0 && (
        <div>
          <h4 className="flex items-center gap-2 text-xs text-dark-400 mb-3"><Leaf size={14} /> Rekomendasi Tanaman</h4>
          <p className="text-[10px] text-dark-400 mb-2 leading-relaxed">
            Plant Advisor mencocokkan area, skor, dan katalog tanaman demo. Validasi spesies, izin tanam, dan kondisi tanah tetap perlu dilakukan.
          </p>
          <div className="space-y-2">
            {recommendation.map((p, i) => (
              <div key={i} className="p-3 rounded-lg bg-dark-800/50 border border-dark-700">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-dark-100">{p.nama}</span>
                  <span className="text-xs text-dark-400 font-mono italic">{p.namaLatin}</span>
                </div>
                <p className="text-xs text-dark-300 mt-1 leading-relaxed">{p.alasan}</p>
                <div className="mt-2 flex flex-wrap items-center gap-2 text-[10px]">
                  {p.category && <span className="px-1.5 py-0.5 rounded bg-dark-700 text-dark-300 capitalize">{p.category}</span>}
                  {p.source && <span className="px-1.5 py-0.5 rounded bg-accent/10 text-accent">Katalog Bali</span>}
                  {p.suitability_score && <span className="text-warning">{p.suitability_score}% suitability</span>}
                  {p.co2KgPerTahun && <span className="text-accent">+{p.co2KgPerTahun} kg CO₂/tahun</span>}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {co2 && (
        <div className="p-3 rounded-lg bg-accent/5 border border-accent/20">
          <div className="text-xs text-dark-400">Estimasi Serapan CO₂</div>
          <div className="text-xl font-bold font-mono text-accent mt-1">{co2.totalCo2KgPerYear} <span className="text-xs font-normal">kg/tahun</span></div>
          <p className="text-[10px] text-dark-400 mt-1">{co2.methodology}</p>
          <p className="text-[10px] text-dark-500 mt-1 leading-relaxed">
            Estimasi demo, bukan perhitungan karbon resmi; asumsi jumlah tanaman dan survival rate perlu diverifikasi.
          </p>
        </div>
      )}

      <div className="p-4 rounded-xl border-2 border-dashed border-dark-600 hover:border-primary/40 transition-all duration-200">
        <label className="flex flex-col items-center gap-2 cursor-pointer">
          {uploading ? <div className="animate-spin w-6 h-6 border-2 border-primary border-t-transparent rounded-full" />
            : <Upload size={24} className="text-dark-400" />}
          <span className="text-xs text-dark-400">{uploading ? 'Mengupload...' : 'Upload foto lingkungan (AI detect area)'}</span>
          <input type="file" accept="image/*" className="hidden" onChange={async (e) => {
            const file = e.target.files?.[0]; if (!file) return;
            setUploading(true);
            try {
              const data = await uploadPhoto(location.id, file);
              if (data.area_type_result) {
                const source = data.vision_source || 'unknown';
                const sourceLabel = source === 'heuristic' ? 'fallback heuristic' : source;
                showToast?.(`Terdeteksi: ${data.area_type_result} (${(data.confidence * 100).toFixed(0)}%) · ${sourceLabel}`, source === 'heuristic' ? 'warning' : 'success');
              }
              else showToast?.('Foto terupload', 'success');
              onChanged?.();
            } catch (err) { showToast?.(`Upload gagal: ${err.message}`, 'danger'); }
            setUploading(false);
          }} />
        </label>
      </div>

      <div className="p-3 rounded-lg bg-warning/5 border border-warning/20">
        <p className="text-[10px] text-warning font-semibold uppercase tracking-wider mb-1">Responsible AI</p>
        <p className="text-xs text-dark-300 leading-relaxed">
          Rekomendasi ini adalah bantuan awal berbasis sensor, citra, dan model AI. Validasi lapangan tetap diperlukan sebelum penanaman.
        </p>
      </div>
    </div>
  );
}
