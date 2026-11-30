import { ArrowRight, Building2, MapPin } from 'lucide-react';

function getScoreColor(score) {
  if (score >= 70) return '#EF4444';
  if (score >= 40) return '#F59E0B';
  return '#10B981';
}

function getScoreBg(score) {
  if (score >= 70) return 'rgba(239, 68, 68, 0.15)';
  if (score >= 40) return 'rgba(245, 158, 11, 0.15)';
  return 'rgba(16, 185, 129, 0.15)';
}

export default function LocationList({ locations, selectedId, onSelect }) {
  if (!locations.length) {
    return (
      <div className="flex flex-col items-center justify-center h-full text-center p-6 bg-base">
        <div className="w-20 h-20 rounded-full bg-surface flex items-center justify-center mx-auto mb-4 text-accent-fg">
          <Building2 size={40} />
        </div>
        <h2 className="text-lg font-bold text-fg-1 mb-2">Belum ada data lokasi</h2>
        <p className="text-xs text-fg-4">Tidak ada lokasi pemantauan yang dapat ditampilkan saat ini.</p>
      </div>
    );
  }

  return (
    <div className="flex-1 min-h-0 bg-base flex flex-col">
      <div className="p-5 border-b border-line shrink-0">
        <h2 className="text-[11px] font-bold text-fg-4 uppercase tracking-widest">Semua Lokasi</h2>
      </div>
      
      <div className="flex-1 overflow-y-auto p-4 custom-scrollbar pb-28 md:pb-6">
        <div className="space-y-3">
          {locations.map(loc => {
            const isPending = loc.green_priority_score === null;
            const scoreColor = isPending ? '#3B82F6' : getScoreColor(loc.green_priority_score);
            const scoreBg = isPending ? 'rgba(59, 130, 246, 0.15)' : getScoreBg(loc.green_priority_score);
            
            return (
              <button 
                key={loc.id}
                onClick={() => onSelect(loc.id)}
                className={`w-full flex items-center gap-4 p-4 rounded-2xl transition-all cursor-pointer text-left group
                  ${selectedId === loc.id
                    ? 'bg-elevated border-l-4 border-l-[#10B981]'
                    : 'bg-surface border-l-4 border-l-transparent hover:bg-elevated'
                  }`}
              >
                <div 
                  className="w-12 h-12 rounded-xl flex items-center justify-center shrink-0 transition-colors"
                  style={{ backgroundColor: scoreBg, color: scoreColor }}
                >
                  <MapPin size={20} />
                </div>

                <div className="flex-1 min-w-0 py-1">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="text-sm font-bold text-fg-1 capitalize truncate">
                      {loc.kota ? `${loc.kota} ${isPending ? '(Mengecek...)' : `(${loc.area_type})`}` : (isPending ? 'Mengecek...' : loc.area_type || 'Unknown')}
                    </span>
                    <span 
                      className="text-[9px] px-2 py-0.5 rounded uppercase tracking-widest font-bold whitespace-nowrap"
                      style={{ backgroundColor: scoreBg, color: scoreColor }}
                    >
                      {loc.status || '—'}
                    </span>
                  </div>
                  <div className="text-[11px] text-fg-4 font-mono truncate">
                    {loc.provinsi ? `${loc.provinsi} • ` : ''}{loc.lat?.toFixed(4)}, {loc.lon?.toFixed(4)}
                  </div>
                </div>

                <div className="text-right shrink-0">
                  <div 
                    className="text-xl font-black font-mono leading-none mb-1"
                    style={{ color: scoreColor }}
                  >
                    {isPending ? '...' : loc.green_priority_score?.toFixed(0) || '—'}
                  </div>
                  <div className="text-[9px] font-bold text-fg-4 uppercase tracking-widest">Skor</div>
                </div>

                <ArrowRight size={18} className="text-fg-4 group-hover:text-fg-1 transition-colors hidden sm:block ml-2 shrink-0" />
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
