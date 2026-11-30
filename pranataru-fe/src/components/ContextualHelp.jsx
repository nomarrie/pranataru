import { useState, useEffect, useRef } from 'react';
import { HelpCircle, X, ChevronRight } from 'lucide-react';

const helpContent = {
  'dashboard-map': {
    title: 'Panduan Environmental Map',
    items: [
      'Gunakan peta interaktif untuk menjelajahi berbagai wilayah.',
      'Buka Pengaturan Peta (ikon ⚙️) untuk memilih layer data geospasial.',
      'Warna yang lebih menyala pada Heatmap menunjukkan tingkat prioritas lingkungan tinggi.',
      'Klik salah satu penanda (marker) untuk melihat detail lokasi tersebut.',
    ]
  },
  'dashboard-list': {
    title: 'Panduan Dashboard (Daftar)',
    items: [
      'Daftar lokasi menampilkan semua titik pemantauan secara urut.',
      'Perhatikan Green Priority Score (GPS) untuk mengetahui status darurat lingkungan.',
      'Klik lokasi mana saja untuk melihat data rinci serta ringkasan sensor.',
      'Gunakan filter (jika ada) untuk memilah lokasi berdasarkan kondisi.',
    ]
  },
  'compass': {
    title: 'Panduan Scan History / Kompas',
    items: [
      'Menampilkan riwayat analisis dan pergerakan lokasi yang pernah diperiksa.',
      'Klik salah satu riwayat untuk membuka detail hasil scan sebelumnya.',
      'Bandingkan skor prioritas dari waktu ke waktu.',
    ]
  }
};

export default function ContextualHelp({ page, view, forceOpen, setForceOpen }) {
  const [isOpen, setIsOpen] = useState(false);
  const menuRef = useRef(null);

  const activeKey = page === 'dashboard' ? `dashboard-${view}` : page;
  const content = helpContent[activeKey] || helpContent['dashboard-map'];

  useEffect(() => {
    if (forceOpen) {
      setIsOpen(true);
      if (setForceOpen) setForceOpen(false);
    }
  }, [forceOpen, setForceOpen]);

  // Close on outside click for mobile
  useEffect(() => {
    function handleClickOutside(event) {
      if (menuRef.current && !menuRef.current.contains(event.target)) {
        setIsOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  return (
    <div className="relative" ref={menuRef} style={{ zIndex: 99999 }}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="w-9 h-9 rounded-full bg-elevated hover:bg-strong flex items-center justify-center text-fg-3 hover:text-accent-fg transition-colors cursor-pointer shadow-sm"
        title="Bantuan Halaman"
        style={{ zIndex: 99999 }}
      >
        <HelpCircle size={20} />
      </button>

      {isOpen && (
        <div className="absolute top-12 right-0 w-72 md:w-80 bg-surface rounded-2xl shadow-(--shadow-modal) border border-glass/10 animate-[slideIn_0.2s_ease-out] overflow-hidden" style={{ zIndex: 99999 }}>
          <div className="flex items-center justify-between p-4 border-b border-glass/5 bg-glass/[0.02]">
            <div className="font-bold text-fg flex items-center gap-2">
              <HelpCircle size={16} className="text-accent-fg" /> Bantuan
            </div>
            <button 
              onClick={() => setIsOpen(false)}
              aria-label="Tutup bantuan"
              className="text-fg-4 hover:text-fg transition-colors cursor-pointer"
            >
              <X size={18} />
            </button>
          </div>
          <div className="p-5">
            <h3 className="text-sm font-bold text-fg-1 mb-4">{content.title}</h3>
            <ul className="flex flex-col gap-3">
              {content.items.map((item, idx) => (
                <li key={idx} className="flex items-start gap-2 text-xs text-fg-3 leading-relaxed">
                  <ChevronRight size={14} className="text-accent-fg shrink-0 mt-0.5" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
