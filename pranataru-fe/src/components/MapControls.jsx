import { useEffect, useState } from 'react';
import { Map, Satellite, Layers, Thermometer, Wind, TreePine, Mountain, Lightbulb, Droplets, Settings, X, Check, Flame, ChevronDown, Sparkles } from 'lucide-react';
import { getAiStatus } from '../api';
import Tooltip from './Tooltip';

export default function MapControls({
  basemap, setBasemap,
  activeLayer, setActiveLayer,
  isMenuOpen, setIsMenuOpen,
  hideOnMobile,
  hideBasemap,
  hideNdvi
}) {
  const [geeSource, setGeeSource] = useState('cached_demo_fallback');
  const satelliteSourceLabel = geeSource === 'live_gee' ? 'Satelit Live' : 'cache lokal';

  useEffect(() => {
    let mounted = true;
    getAiStatus()
      .then(status => {
        if (mounted) setGeeSource(status.ai_runtime?.gee_source || 'cached_demo_fallback');
      })
      .catch(() => {
        if (mounted) setGeeSource('cached_demo_fallback');
      });
    return () => { mounted = false; };
  }, []);

  const layerSources = {
    priority_heatmap: 'Skor Prioritas Hijau · AI',
    hotspot: `NASA FIRMS Titik Api · ${satelliteSourceLabel}`,
    ndvi: `MODIS NDVI · ${satelliteSourceLabel}`,
    lst: `MODIS LST · ${satelliteSourceLabel}`,
    no2: `Sentinel-5P NO₂ · ${satelliteSourceLabel}`,
    tm_forest: `Hansen GFC · ${satelliteSourceLabel}`,
    tm_no2: `Sentinel-5P NO₂ · ${satelliteSourceLabel}`,
    slope: `SRTM slope · ${satelliteSourceLabel}`,
    nightlights: `VIIRS lights · ${satelliteSourceLabel}`,
    water: `JRC water · ${satelliteSourceLabel}`,
  };

  const toggleLayer = (layerId) => {
    if (activeLayer === layerId) {
      setActiveLayer(null);
    } else {
      setActiveLayer(layerId);
    }
  };

  if (!isMenuOpen) {
    return (
      <button 
        onClick={() => setIsMenuOpen(true)}
        className={`map-floating-ui absolute top-4 right-4 z-[1000] group cursor-pointer bg-dark-800/80 backdrop-blur-sm
          text-fg p-3 rounded-2xl
          hover:from-accent/30 hover:to-elevated/90
          transition-all duration-300 ease-out
          hover:scale-105 active:scale-95
          ${hideOnMobile ? 'hidden md:flex' : 'flex'}
          items-center justify-center`}
        title="Buka Pengaturan Peta"
      >
        <Settings size={20} className="group-hover:rotate-90 transition-transform duration-500" />
      </button>
    );
  }

  return (
    <div 
      className="map-floating-ui map-controls-panel absolute top-3 right-4 z-[1000] w-[calc(100vw-2rem)] md:w-80
        bg-gradient-to-b from-surface-alt/95 to-surface/98 backdrop-blur-2xl
        rounded-2xl overflow-hidden flex flex-col
        max-h-[calc(96vh-8rem)] md:max-h-[calc(100vh-2rem)]
        animate-[slideIn_0.3s_ease-out]"
    >
       <div className="flex items-center justify-between px-5 py-4">
         <div className="flex items-center gap-2.5">
           <div className="map-settings-badge w-8 h-8 rounded-xl bg-gradient-to-br from-accent to-[#059669] flex items-center justify-center">
             <Settings size={16} className="text-white" />
           </div>
           <div>
             <h3 className="text-fg font-semibold text-sm leading-tight">Pengaturan Peta</h3>
             <p className="text-[10px] text-fg-4 leading-tight">Atur layer & tampilan</p>
           </div>
         </div>
         <button 
           onClick={() => setIsMenuOpen(false)} 
           aria-label="Tutup pengaturan peta"
           className="w-8 h-8 rounded-xl bg-glass/5 flex items-center justify-center
             text-fg-4 hover:text-fg hover:bg-glass/10
             transition-all duration-200 cursor-pointer
             hover:rotate-90 active:scale-90"
         >
           <X size={16} />
         </button>
       </div>
       
       <div className="overflow-y-auto px-4 pb-4 flex flex-col gap-5">
         {!hideBasemap && (
           <div>
             <SectionLabel>Jenis Peta</SectionLabel>
             <div className="grid grid-cols-3 gap-2">
               <BasemapBtn active={basemap === 'dark'} onClick={() => setBasemap('dark')} icon={Map} label="Gelap" />
               <BasemapBtn active={basemap === 'satellite'} onClick={() => setBasemap('satellite')} icon={Satellite} label="Satelit" />
               <BasemapBtn active={basemap === 'streets'} onClick={() => setBasemap('streets')} icon={Layers} label="Jalan" />
             </div>
           </div>
         )}

         <div>
           <div className="flex justify-between items-center mb-3">
             <SectionLabel className="mb-0">Layer Data</SectionLabel>
             {activeLayer && (
               <button 
                 onClick={() => setActiveLayer(null)} 
                 aria-label="Nonaktifkan layer peta aktif"
                 className="text-[10px] text-danger-fg/80 hover:text-danger-fg-soft cursor-pointer
                   px-2 py-0.5 rounded-full bg-red-500/10 hover:bg-red-500/15
                   transition-all duration-200 font-medium"
               >
                 Reset
               </button>
             )}
           </div>
           <div className="flex flex-col gap-3">
             <LayerGroup title="Prioritas">
                <LayerItem id="priority_heatmap" active={activeLayer === 'priority_heatmap'} onClick={() => toggleLayer('priority_heatmap')} icon={Sparkles} label={<Tooltip text="Green Priority Score / Heatmap" content="Menunjukkan area yang paling membutuhkan penghijauan berdasarkan analisis cuaca, vegetasi, dan kepadatan polusi. Merah = Darurat.">Heatmap Prioritas Hijau</Tooltip>} source={layerSources.priority_heatmap} />
             </LayerGroup>

             <LayerGroup title="Lingkungan">
                <LayerItem id="hotspot" active={activeLayer === 'hotspot'} onClick={() => toggleLayer('hotspot')} icon={Flame} label={<Tooltip text="Titik Api / Karhutla (NASA FIRMS)" content="Deteksi satelit anomali termal dan kebakaran hutan/lahan aktif dari sensor MODIS & VIIRS.">Titik Api (Karhutla)</Tooltip>} source={layerSources.hotspot} />
                {!hideNdvi && (
                  <LayerItem id="ndvi" active={activeLayer === 'ndvi'} onClick={() => toggleLayer('ndvi')} icon={TreePine} label={<Tooltip text="NDVI (Normalized Difference Vegetation Index)" content="Indeks untuk mengukur tingkat kehijauan atau kerapatan vegetasi di suatu area.">Vegetasi (NDVI)</Tooltip>} source={layerSources.ndvi} />
                )}
                <LayerItem id="lst" active={activeLayer === 'lst'} onClick={() => toggleLayer('lst')} icon={Thermometer} label={<Tooltip text="LST (Land Surface Temperature)" content="Suhu permukaan daratan yang diukur langsung dari satelit. Membantu mendeteksi Heatwave (gelombang panas).">Suhu Permukaan (LST)</Tooltip>} source={layerSources.lst} />
                <LayerItem id="no2" active={activeLayer === 'no2'} onClick={() => toggleLayer('no2')} icon={Wind} label={<Tooltip text="Polusi NO₂ & PM2.5" content="Mengukur konsentrasi gas polutan yang berbahaya bagi pernapasan.">Polusi Udara (NO₂)</Tooltip>} source={layerSources.no2} />
             </LayerGroup>

             <LayerGroup title="Geospasial">
                <LayerItem id="slope" active={activeLayer === 'slope'} onClick={() => toggleLayer('slope')} icon={Mountain} label="Risiko Kemiringan" source={layerSources.slope} />
                <LayerItem id="nightlights" active={activeLayer === 'nightlights'} onClick={() => toggleLayer('nightlights')} icon={Lightbulb} label="Cahaya Malam" source={layerSources.nightlights} />
                <LayerItem id="water" active={activeLayer === 'water'} onClick={() => toggleLayer('water')} icon={Droplets} label="Air Permukaan" source={layerSources.water} />
             </LayerGroup>
           </div>
         </div>

       </div>
    </div>
  );
}


const SectionLabel = ({ children, className = '' }) => (
  <div className={`text-[10px] font-bold text-fg-4 uppercase tracking-[0.15em] mb-2.5 ${className}`}>
    {children}
  </div>
);

const BasemapBtn = ({ active, onClick, icon: Icon, label }) => (
  <button onClick={onClick}
    className={`map-basemap-btn ${active ? 'map-basemap-btn-active' : ''} group flex flex-col items-center justify-center gap-1.5 py-3 px-2 rounded-xl text-[11px] font-medium
      transition-all duration-300 cursor-pointer
      ${active 
        ? 'bg-gradient-to-br from-accent/25 to-[#059669]/10 text-accent-fg' 
        : 'bg-glass/[0.03] text-fg-4 hover:bg-glass/[0.07] hover:text-fg-3'
      }`}
  >
    <div className={`map-basemap-icon-wrap p-2 rounded-lg transition-all duration-300
      ${active 
        ? 'bg-accent/20 scale-110' 
        : 'bg-glass/[0.05] group-hover:bg-glass/[0.08] group-hover:scale-105'
      }`}>
      <Icon size={18} className={`map-basemap-icon transition-colors duration-300 ${active ? 'text-accent-fg' : 'text-fg-4 group-hover:text-fg-3'}`} />
    </div>
    {label}
    {active && <div className="map-basemap-indicator w-4 h-0.5 rounded-full bg-accent mt-0.5" />}
  </button>
);

const LayerGroup = ({ title, children }) => {
  const [isOpen, setIsOpen] = useState(true);
  return (
    <div className="map-layer-group rounded-xl bg-glass/[0.02] overflow-hidden">
      <button 
        onClick={() => setIsOpen(!isOpen)}
        className="w-full flex items-center justify-between px-3 py-2.5 cursor-pointer
          hover:bg-glass/[0.03] transition-colors duration-200"
      >
        <span className="text-[11px] font-semibold text-fg-3">{title}</span>
        <ChevronDown 
          size={14} 
          className={`text-fg-5 transition-transform duration-300 ${isOpen ? 'rotate-180' : ''}`} 
        />
      </button>
      <div className={`flex flex-col gap-1 overflow-hidden transition-all duration-300 ease-in-out
        ${isOpen ? 'max-h-96 opacity-100 px-1.5 pb-2' : 'max-h-0 opacity-0'}`}>
        {children}
      </div>
    </div>
  );
};

const LayerItem = ({ active, onClick, icon: Icon, label, source }) => (
  <button onClick={onClick}
    className={`map-layer-item ${active ? 'map-layer-item-active' : ''} group flex items-center gap-3 px-2.5 py-2 rounded-xl text-[11px] font-medium
      transition-all duration-300 cursor-pointer text-left w-full
      ${active 
        ? 'bg-gradient-to-r from-accent/15 to-transparent text-accent-fg' 
        : 'text-fg-3 hover:bg-glass/[0.04] hover:text-fg'
      }`}
  >
    <div className={`p-1.5 rounded-lg flex-shrink-0 transition-all duration-300
      ${active 
        ? 'bg-accent/20 scale-110' 
        : 'bg-glass/[0.05] group-hover:bg-glass/[0.08]'
      }`}>
      <Icon size={14} className={`transition-colors duration-300 ${active ? 'text-accent-fg' : 'text-fg-4 group-hover:text-fg-3'}`} />
    </div>
    <span className="flex-1 min-w-0">
      <span className="block leading-snug">{label}</span>
      <span className={`block text-[9px] leading-tight mt-0.5 transition-colors duration-300
        ${active ? 'text-accent-200/60' : 'text-fg-5 group-hover:text-fg-4'}`}>
        {source}
      </span>
    </span>
    <div className={`w-5 h-5 rounded-full flex items-center justify-center flex-shrink-0
      transition-all duration-300
      ${active 
        ? 'bg-accent scale-100' 
        : 'bg-glass/[0.05] scale-90 opacity-0 group-hover:opacity-50'
      }`}>
      {active && <Check size={12} className="text-white" />}
    </div>
  </button>
);
