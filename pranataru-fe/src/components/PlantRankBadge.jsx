/**
 * PlantRankBadge — Shared component untuk menampilkan rank dan confidence score tanaman.
 *
 * Props:
 *   rank            : int  — nomor ranking (1 = terbaik)
 *   confidencePct   : str  — e.g. "87%"
 *   confidenceScore : float — 0.0–1.0 (opsional, bisa derive dari confidencePct)
 *   compact         : bool — tampilan ringkas (untuk card kecil)
 *   dark            : bool — gunakan dark theme (default true)
 */

import { Trophy, Star, TrendingUp } from 'lucide-react';

// Helper: warna berdasarkan persentase kecocokan
function getConfidenceColor(pct) {
  const n = parseInt(pct) || 0;
  if (n >= 80) return { text: '#fff', bg: '#059669', border: '#047857', label: 'Sangat Cocok' };
  if (n >= 65) return { text: '#fff', bg: '#2563EB', border: '#1D4ED8', label: 'Cocok' };
  if (n >= 50) return { text: '#fff', bg: '#D97706', border: '#B45309', label: 'Cukup Cocok' };
  return { text: '#fff', bg: '#DC2626', border: '#B91C1C', label: 'Kurang Cocok' };
}

// Helper: warna rank badge — solid
function getRankColor(rank) {
  if (rank === 1) return { bg: '#D97706', text: '#fff', icon: Trophy };
  if (rank === 2) return { bg: '#64748B', text: '#fff', icon: Star };
  if (rank === 3) return { bg: '#92400E', text: '#fff', icon: Star };
  return { bg: 'var(--bg-elevated)', text: 'var(--fg-2)', icon: null };
}

/**
 * Rank badge pill solid: "#1 🏆" or "#4"
 */
export function RankBadge({ rank, className = '' }) {
  if (!rank) return null;
  const { bg, text, icon: IconComp } = getRankColor(rank);
  return (
    <div
      className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-black shadow-md ${className}`}
      style={{ background: bg, color: text }}
    >
      {IconComp && <IconComp size={11} />}
      #{rank}
    </div>
  );
}

/**
 * Confidence badge solid: "87% Sangat Cocok"
 */
export function ConfidenceBadge({ confidencePct, compact = false, className = '' }) {
  if (!confidencePct) return null;
  const { text, bg, label } = getConfidenceColor(confidencePct);
  const pct = parseInt(confidencePct) || 0;
  return (
    <div
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full shadow-md ${className}`}
      style={{ background: bg, color: text }}
    >
      <TrendingUp size={10} />
      <span className="text-[11px] font-bold">{pct}%</span>
      {!compact && <span className="text-[10px] font-medium opacity-90">{label}</span>}
    </div>
  );
}

/**
 * Confidence progress bar
 */
export function ConfidenceBar({ confidencePct, className = '' }) {
  if (!confidencePct) return null;
  const pct = Math.min(parseInt(confidencePct) || 0, 100);
  // Label & fill mengikuti token teks utama (putih di dark, slate di light)
  const text = 'var(--fg)';
  return (
    <div className={`w-full ${className}`}>
      <div className="flex items-center justify-between mb-1">
        <span className="text-[9px] font-bold uppercase tracking-widest" style={{ color: text }}>
          Kecocokan
        </span>
        <span className="text-[11px] font-black font-mono" style={{ color: text }}>
          {pct}%
        </span>
      </div>
      <div className="w-full h-1.5 bg-shade/20 rounded-full overflow-hidden">
        <div
          className="h-full rounded-full transition-all duration-700"
          style={{ width: `${pct}%`, background: text }}
        />
      </div>
    </div>
  );
}

/**
 * Full rank + confidence header (untuk card tanaman)
 * Di overlay gambar: stack vertikal, align kanan
 * Di card biasa (no-image): horizontal row
 */
export function PlantRankHeader({ rank, confidencePct, className = '', vertical = false }) {
  if (!rank && !confidencePct) return null;

  if (vertical) {
    // Untuk overlay di atas gambar — stack vertikal, align kanan
    return (
      <div className={`flex flex-col items-end gap-1.5 ${className}`}>
        {rank && <RankBadge rank={rank} />}
        {confidencePct && <ConfidenceBadge confidencePct={confidencePct} compact />}
      </div>
    );
  }

  // Untuk no-image card — horizontal
  return (
    <div className={`flex items-center gap-2 flex-wrap ${className}`}>
      {rank && <RankBadge rank={rank} />}
      {confidencePct && <ConfidenceBadge confidencePct={confidencePct} compact={rank != null} />}
    </div>
  );
}

/**
 * Section header "Diurutkan dari yang paling cocok"
 */
export function RankingHeader({ total, className = '' }) {
  if (!total || total < 2) return null;
  return (
    <div className={`flex items-center gap-2 text-[10px] text-fg-4 ${className}`}>
      <TrendingUp size={11} className="text-accent-fg" />
      <span>Diurutkan dari yang paling cocok · <span className="font-bold text-fg-3">{total} tanaman</span></span>
    </div>
  );
}

export default { RankBadge, ConfidenceBadge, ConfidenceBar, PlantRankHeader, RankingHeader };
