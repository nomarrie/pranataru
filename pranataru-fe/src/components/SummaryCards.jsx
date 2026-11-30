import { MapPin, Activity, Wind, AlertTriangle } from 'lucide-react';

export default function SummaryCards({ summary }) {
  if (!summary) return null;

  const cards = [
    { label: 'Lokasi', value: summary.total_locations, icon: MapPin, color: 'text-primary' },
    { label: 'Readings', value: summary.total_readings, icon: Activity, color: 'text-accent' },
    { label: 'Rata-rata Skor', value: summary.avg_score?.toFixed(1) || '0', icon: Wind, color: 'text-warning' },
    { label: 'Status Tinggi', value: summary.status_breakdown?.Tinggi || 0, icon: AlertTriangle, color: 'text-danger' },
  ];

  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 px-6 py-3 border-b border-dark-700 bg-dark-900/50">
      {cards.map(card => (
        <div key={card.label} className="flex items-center gap-3 px-4 py-2 rounded-lg bg-dark-800/50 border border-dark-700 w-full">
          <card.icon size={18} className={card.color} />
          <div>
            <div className="text-xs text-dark-400">{card.label}</div>
            <div className="text-lg font-semibold font-mono text-dark-100">{card.value}</div>
          </div>
        </div>
      ))}
    </div>
  );
}
