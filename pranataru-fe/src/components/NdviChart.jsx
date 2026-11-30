import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import { useTheme } from '../hooks/useTheme';

// Recharts menulis warna sebagai atribut SVG, jadi palet dipilih di JS per tema
const CHART_COLORS = {
  dark:  { grid: '#1E293B', tick: '#64748B', tipBg: '#1E293B', tipBorder: '#334155', tipLabel: '#CBD5E1', line: '#10B981' },
  light: { grid: '#e2e8f0', tick: '#64748b', tipBg: '#ffffff', tipBorder: '#e2e8f0', tipLabel: '#334155', line: '#059669' },
};

export default function NdviChart({ data }) {
  const { theme } = useTheme();
  const c = CHART_COLORS[theme];

  if (!data || data.length === 0) {
    return <div className="h-48 flex items-center justify-center text-xs text-dark-500">Belum ada data NDVI</div>;
  }

  const chartData = [...data].reverse().map(d => ({
    date: new Date(d.fetched_at).toLocaleDateString('id', { month: 'short', day: 'numeric' }),
    ndvi: d.ndvi_value,
  }));

  return (
    <div className="h-48">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={chartData} margin={{ top: 5, right: 10, left: -20, bottom: 5 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={c.grid} />
          <XAxis dataKey="date" tick={{ fill: c.tick, fontSize: 10 }} axisLine={false} tickLine={false} />
          <YAxis domain={[-0.2, 1]} tick={{ fill: c.tick, fontSize: 10 }} axisLine={false} tickLine={false} />
          <Tooltip
            contentStyle={{ background: c.tipBg, border: `1px solid ${c.tipBorder}`, borderRadius: 8, fontSize: 12, boxShadow: 'var(--shadow-pop)' }}
            labelStyle={{ color: c.tipLabel }}
          />
          <Line type="monotone" dataKey="ndvi" stroke={c.line} strokeWidth={2} dot={{ fill: c.line, r: 3 }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
