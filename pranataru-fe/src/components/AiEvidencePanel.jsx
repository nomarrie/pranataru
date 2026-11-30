import { useEffect, useState } from 'react';
import { AlertTriangle, BarChart3, BrainCircuit, Cpu, Database, Eye, ShieldCheck } from 'lucide-react';
import { getAiStatus } from '../api';

function asLabel(value, fallback = 'unknown') {
  if (value === null || value === undefined || value === '') return fallback;
  return String(value);
}

function formatMetric(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return 'n/a';
  return Math.abs(number) < 10 ? number.toFixed(3) : number.toFixed(1);
}

function formatImportance(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return '0%';
  return `${Math.round(Math.min(Math.max(number, 0), 1) * 100)}%`;
}

function topFeatureRows(featureImportance = {}) {
  return Object.entries(featureImportance)
    .filter(([, value]) => Number.isFinite(Number(value)))
    .sort((a, b) => Number(b[1]) - Number(a[1]))
    .slice(0, 4);
}

function parseContext(raw) {
  if (!raw) return null;
  if (typeof raw === 'object') return raw;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function sourceTone(source) {
  const normalized = String(source || '').toLowerCase();
  if (normalized.includes('fallback') || normalized.includes('template') || normalized.includes('heuristic')) {
    return 'text-warning border-warning/20 bg-warning/10';
  }
  if (normalized.includes('none') || normalized.includes('unknown')) {
    return 'text-dark-300 border-dark-600 bg-dark-900/60';
  }
  return 'text-accent border-accent/20 bg-accent/10';
}

function EvidenceRow({ icon: Icon, label, value, tone, detail }) {
  return (
    <div className="flex items-start gap-3 py-2.5 border-t border-dark-700/70 first:border-t-0 first:pt-0 last:pb-0">
      <div className="mt-0.5 text-dark-400"><Icon size={15} /></div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs text-dark-400">{label}</span>
          <span className={`shrink-0 text-[10px] px-2 py-1 rounded border font-mono ${tone || 'bg-dark-900/60 border-dark-600 text-dark-300'}`}>
            {value}
          </span>
        </div>
        {detail && <p className="text-[11px] text-dark-300 mt-1 leading-relaxed">{detail}</p>}
      </div>
    </div>
  );
}

export default function AiEvidencePanel({ location, score }) {
  const [status, setStatus] = useState(null);

  useEffect(() => {
    let alive = true;
    getAiStatus()
      .then(data => {
        if (alive) setStatus(data);
      })
      .catch(() => {
        if (alive) setStatus({ online: false });
      });
    return () => { alive = false; };
  }, [location?.id]);

  const runtime = status?.ai_runtime || {};
  const modelInfo = status?.model_info || {};
  const metrics = modelInfo.metrics || {};
  const featureRows = topFeatureRows(modelInfo.feature_importance);
  const scoreSource = asLabel(score?.score_source || (score?.ai_used ? 'scorer+ai' : 'formula-fallback'));
  const visionSource = asLabel(score?.vision_source || runtime.vision_source, 'none');
  const llmProvider = asLabel(runtime.llm_provider || status?.models?.llm?.type);
  const llmModel = asLabel(runtime.llm_model || status?.models?.llm?.version);
  const latestReadingValid = location?.latest_reading_is_valid ?? location?.latest_reading?.is_valid;
  const invalidReason = location?.latest_reading_invalid_reason || location?.latest_reading?.invalid_reason;
  const fallbackEnabled = status?.ai_fallback_enabled ?? runtime.fallback_enabled;
  const externalContext = parseContext(score?.external_context_json);
  const externalSources = Array.isArray(externalContext?.sources) ? externalContext.sources.slice(0, 4) : [];
  const scorerDetail = [
    modelInfo.n_estimators ? `${modelInfo.n_estimators} trees` : null,
    modelInfo.features?.length ? `${modelInfo.features.length} features` : null,
    metrics.r2 !== undefined ? `R2 ${formatMetric(metrics.r2)}` : null,
    metrics.mae !== undefined ? `MAE ${formatMetric(metrics.mae)}` : null,
  ].filter(Boolean).join(' · ');

  return (
    <div className="p-3 rounded-lg bg-dark-800/50 border border-dark-700">
      <div className="flex items-center justify-between gap-3 mb-2.5">
        <div className="flex items-center gap-2">
          <BarChart3 size={15} className="text-primary-light" />
          <h4 className="text-xs text-dark-100 font-semibold">Bukti AI</h4>
        </div>
        <span className={`text-[10px] px-2 py-1 rounded-full border ${
          status?.online ? 'bg-accent/10 text-accent border-accent/20' : 'bg-danger/10 text-danger border-danger/20'
        }`}>
          {status?.online ? 'online' : 'offline'}
        </span>
      </div>

      <EvidenceRow
        icon={Cpu}
        label="Penilaian"
        value={scoreSource}
        tone={sourceTone(scoreSource)}
        detail={scoreSource === 'formula-fallback'
          ? 'Score memakai formula lokal karena AI scorer tidak tersedia.'
          : 'Score numerik berasal dari scorer tabular; Qwen/template dipakai untuk reasoning dan rekomendasi.'}
      />
      <EvidenceRow
        icon={BrainCircuit}
        label="Text model"
        value={llmProvider}
        tone={sourceTone(llmProvider)}
        detail={llmModel}
      />
      <EvidenceRow
        icon={Eye}
        label="Vision"
        value={visionSource}
        tone={sourceTone(visionSource)}
        detail={visionSource === 'heuristic'
          ? 'Foto tetap diproses, tapi klasifikasi memakai fallback heuristic.'
          : 'Source foto mengikuti provider vision yang aktif di AI server.'}
      />
      <EvidenceRow
        icon={ShieldCheck}
        label="Pelindung Fallback"
        value={fallbackEnabled ? 'enabled' : 'disabled'}
        tone={fallbackEnabled ? 'bg-dark-900/60 border-dark-600 text-dark-300' : 'bg-danger/10 border-danger/20 text-danger'}
        detail="Scorer/template/formula fallback menjaga demo tetap jalan saat model lokal lambat."
      />
      <EvidenceRow
        icon={latestReadingValid === 0 ? AlertTriangle : Database}
        label="Sensor Terkini"
        value={latestReadingValid === 0 ? 'invalid' : 'valid'}
        tone={latestReadingValid === 0 ? 'bg-warning/10 border-warning/20 text-warning' : 'bg-accent/10 border-accent/20 text-accent'}
        detail={latestReadingValid === 0 ? (invalidReason || 'Reading terbaru dikeluarkan dari feature builder.') : 'Reading valid dipakai untuk feature scoring berikutnya.'}
      />

      <EvidenceRow
        icon={Database}
        label="Data Eksternal"
        value={externalSources.length ? `${externalSources.length} sumber` : 'tidak ada'}
        tone={externalSources.length ? 'bg-accent/10 border-accent/20 text-accent' : 'bg-dark-900/60 border-dark-600 text-dark-300'}
        detail={externalSources.length
          ? externalSources.map(s => `${s.provider}:${s.data_type}`).join(' · ')
          : 'Refresh data sources untuk cache NASA/OpenAQ/Open-Meteo/GBIF context.'}
      />

      {(scorerDetail || featureRows.length > 0) && (
        <div className="mt-3 pt-3 border-t border-dark-700/70">
          <div className="flex items-center justify-between gap-2 mb-2">
            <span className="text-xs text-dark-400">{modelInfo.model_type || 'Scorer'}</span>
            {scorerDetail && <span className="text-[10px] text-dark-300 font-mono">{scorerDetail}</span>}
          </div>
          {featureRows.length > 0 && (
            <div className="space-y-1.5">
              {featureRows.map(([name, value]) => (
                <div key={name} className="grid grid-cols-[minmax(0,1fr)_72px] items-center gap-2 text-[10px]">
                  <span className="text-dark-300 font-mono truncate">{name}</span>
                  <div className="flex items-center gap-1.5">
                    <div className="h-1.5 flex-1 rounded-full bg-dark-700 overflow-hidden">
                      <div className="h-full rounded-full bg-primary-light" style={{ width: formatImportance(value) }} />
                    </div>
                    <span className="w-8 text-right text-dark-400 font-mono">{formatImportance(value)}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
