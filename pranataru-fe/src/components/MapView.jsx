import { useEffect, useRef, useState, useCallback } from 'react';
import L from 'leaflet';
import MapControls from './MapControls';
import AssessResultCard from './AssessResultCard';
import PlantAdvisorCard from './PlantAdvisorCard';
import CesiumView from './CesiumView';
import { analyzeLlm } from '../api';
import MapSearchBox from './MapSearchBox';

// ═══════════════════════════════════════
// Leaflet icon setup
// ═══════════════════════════════════════
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png',
  iconUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png',
  shadowUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png',
});

const MAPBOX_TOKEN = import.meta.env.VITE_MAPBOX_TOKEN || '';

const TILE_URLS = {
  dark: MAPBOX_TOKEN
    ? `https://api.mapbox.com/styles/v1/mapbox/dark-v11/tiles/256/{z}/{x}/{y}@2x?access_token=${MAPBOX_TOKEN}`
    : 'https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}',
  satellite: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
  streets: 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
};

// ─── Score helpers ────────────────────────────────────────────────
function getScoreColor(score) {
  if (score >= 70) return '#EF4444';
  if (score >= 40) return '#F59E0B';
  return '#10B981';
}
function getScoreSize(score) {
  return 10 + (score / 100) * 14;
}

function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function normalizeGeeTileUrl(url) {
  if (typeof url !== 'string') return url;
  if (url.startsWith('/api/v1/gee/')) return url.replace('/api/v1/gee/', '/ai-api/v1/gee/');
  return url;
}

// ═══════════════════════════════════════════════════════════════════
// Generic GEE tile-layer hook (backend)
// ═══════════════════════════════════════════════════════════════════
function useGeeLayer(show, layerRef, mapRef, endpoint, getBbox, tileOptions = {}) {
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    if (layerRef.current) {
      map.removeLayer(layerRef.current);
      layerRef.current = null;
    }

    if (!show) return;

    let isMounted = true;
    const bbox = getBbox();
    const url = bbox
      ? (endpoint.includes('?') ? `${endpoint}&bbox=${encodeURIComponent(bbox)}` : `${endpoint}?bbox=${encodeURIComponent(bbox)}`)
      : endpoint;

    fetch(url)
      .then(r => {
        if (!r.ok) throw new Error(`HTTP ${r.status} — ${r.statusText}`);
        return r.json();
      })
      .then(data => {
        if (!isMounted) return;
        if (!data.url_format) throw new Error('Server returned empty url_format');
        layerRef.current = L.tileLayer(normalizeGeeTileUrl(data.url_format), {
          opacity: 0.75,
          maxZoom: 16,
          ...tileOptions,
        }).addTo(map);
      })
      .catch(err => {
        if (!isMounted) return;
        console.error(`[GEE] Failed to load layer (${endpoint}):`, err);
      });

    return () => {
      isMounted = false;
      if (layerRef.current) {
        map.removeLayer(layerRef.current);
        layerRef.current = null;
      }
    };
  }, [show, endpoint, getBbox, tileOptions]);
}

// ═══════════════════
// Component
// ═══════════════════
export default function MapView({ locations, selectedId, onSelect, autoAssessTarget }) {

  // ── Map refs ─────────────────────────────────────────────────
  const mapRef = useRef(null);
  const mapInstance = useRef(null);
  const tileLayer = useRef(null);

  // ── GEE tile-layer refs ──────────────────────────────────────
  const ndviLayer = useRef(null);
  const lstLayer = useRef(null);
  const no2Layer = useRef(null);
  const priorityHeatmapLayer = useRef(null);
  const hotspotLayer = useRef(null);
  const slopeLayer = useRef(null);
  const nightlightsLayer = useRef(null);
  const waterLayer = useRef(null);

  // ── Marker refs ───────────────────────────────────────────────
  const markersRef = useRef([]);
  const assessMarker = useRef(null);
  const assessCircle = useRef(null);

  // ── UI state ─────────────────────────────────────────────────
  const [basemap, setBasemap] = useState('satellite');
  const [activeLayer, setActiveLayer] = useState(null);

  const [assessResult, setAssessResult] = useState(null);
  const [assessLoading, setAssessLoading] = useState(false);
  const [showPlantAdvisor, setShowPlantAdvisor] = useState(false);
  const [clickLatLng, setClickLatLng] = useState(null);
  const [assessedScores, setAssessedScores] = useState({});
  const [isMenuOpen, setIsMenuOpen] = useState(() => window.innerWidth >= 768);
  const [globalYear, setGlobalYear] = useState('2026');
  // ── 3D Mode (CesiumJS Globe) ──────────────────────────
  const [isCesiumMode, setIsCesiumMode] = useState(false);
  const [focus3DTarget, setFocus3DTarget] = useState({ lat: null, lng: null });

  // Reset assessedScores when year changes
  useEffect(() => {
    setAssessedScores({});
  }, [globalYear]);

  useEffect(() => {
    const handleResize = () => {
      setIsMenuOpen(window.innerWidth >= 768);
    };
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  // ── Constants ────────────────────────────────────────────────
  const GEE_BASE = `/ai-api/v1/gee`;

  /**
   * getMapBbox — returns the current Leaflet viewport as a bbox query string
   * "west,south,east,north" — sent to GEE backend to clip computation.
   * Falls back to Indonesia's bounding box when the map isn't ready.
   */
  const getMapBbox = useCallback(() => {
    const map = mapInstance.current;
    if (!map) return '94,-11,141,6';
    const b = map.getBounds();
    return [
      b.getWest().toFixed(4),
      b.getSouth().toFixed(4),
      b.getEast().toFixed(4),
      b.getNorth().toFixed(4),
    ].join(',');
  }, []);

  // ═══════════════════ Init map ═══════════════════
  useEffect(() => {
    if (mapInstance.current) return;
    const bounds = L.latLngBounds(
      L.latLng(-11.0, 94.0),
      L.latLng(6.0, 141.0)
    );
    const map = L.map(mapRef.current, {
      center: [-2.5, 118],
      zoom: 5,
      minZoom: 5,
      maxBounds: bounds,
      maxBoundsViscosity: 1.0,
      zoomControl: false
    });
    L.control.zoom({ position: 'bottomright' }).addTo(map);
    tileLayer.current = L.tileLayer(TILE_URLS.satellite, { maxZoom: 19 }).addTo(map);
    mapInstance.current = map;
    L.control.scale({ position: 'bottomleft' }).addTo(map);
    return () => { map.remove(); mapInstance.current = null; };
  }, []);

  // ═══════════════════ Basemap ═══════════════════
  useEffect(() => {
    const map = mapInstance.current;
    if (!map) return;
    if (tileLayer.current) map.removeLayer(tileLayer.current);
    tileLayer.current = L.tileLayer(TILE_URLS[basemap], { maxZoom: 19 }).addTo(map);
  }, [basemap]);

  // ═══════════════════ NDVI (custom — has fallback circles) ══════════
  useEffect(() => {
    const map = mapInstance.current;
    if (!map) return;

    if (ndviLayer.current) {
      map.removeLayer(ndviLayer.current);
      ndviLayer.current = null;
    }
    if (activeLayer !== 'ndvi') return;

    let isMounted = true;
    setAssessLoading(true);

    const bbox = getMapBbox();
    fetch(`${GEE_BASE}/mapid?bbox=${encodeURIComponent(bbox)}&year=${globalYear}`)
      .then(r => {
        if (!r.ok) throw new Error(`HTTP ${r.status} — ${r.statusText}`);
        return r.json();
      })
      .then(data => {
        if (!isMounted) return;
        if (data.url_format) {
          ndviLayer.current = L.tileLayer(normalizeGeeTileUrl(data.url_format), { opacity: 0.8, maxZoom: 16 }).addTo(map);
        } else {
          throw new Error('Invalid NDVI MapID from server');
        }
      })
      .catch(err => {
        if (!isMounted) return;
        console.error('[GEE] Failed to load NDVI layer:', err);
        // Fallback circles if GEE is unreachable (optional, but we keep it)
        const fallbackLayers = (locations || []).filter(l => l.lat && l.lon).map(l =>
          L.circleMarker([l.lat, l.lon], {
            radius: 30, color: '#10B981', fillColor: '#10B981', fillOpacity: 0.3, weight: 0,
          }).addTo(map)
        );
        ndviLayer.current = {
          __isFallback: true, layers: fallbackLayers, _map: map,
          remove() { this.layers.forEach(l => this._map.removeLayer(l)); },
        };
      })
      .finally(() => {
        if (isMounted) setAssessLoading(false);
      });

    return () => {
      isMounted = false;
      if (ndviLayer.current) {
        if (ndviLayer.current.remove) ndviLayer.current.remove();
        ndviLayer.current = null;
      }
    };
  }, [activeLayer, globalYear, getMapBbox, locations]);

  // ═══════════════════ LST / NO2 / others (generic GEE hook) ══════════
  useGeeLayer(activeLayer === 'lst', lstLayer, mapInstance, `${GEE_BASE}/mapid/lst?year=${globalYear}`, getMapBbox, { opacity: 0.75 });
  useGeeLayer(activeLayer === 'no2', no2Layer, mapInstance, `${GEE_BASE}/mapid/no2?year=${globalYear}`, getMapBbox, { opacity: 0.70 });
  useGeeLayer(activeLayer === 'slope', slopeLayer, mapInstance, `${GEE_BASE}/mapid/slope`, getMapBbox, { opacity: 0.70 });
  useGeeLayer(activeLayer === 'nightlights', nightlightsLayer, mapInstance, `${GEE_BASE}/mapid/nightlights`, getMapBbox, { opacity: 0.90 });
  useGeeLayer(activeLayer === 'water', waterLayer, mapInstance, `${GEE_BASE}/mapid/water`, getMapBbox, { opacity: 0.80 });
  useGeeLayer(activeLayer === 'priority_heatmap', priorityHeatmapLayer, mapInstance, `${GEE_BASE}/mapid/priority_heatmap?year=${globalYear}`, getMapBbox, { opacity: 0.85 });
  useGeeLayer(activeLayer === 'hotspot', hotspotLayer, mapInstance, `${GEE_BASE}/mapid/hotspot?year=${globalYear}`, getMapBbox, { opacity: 0.90 });

  // ═══════════════════ Assess on map click (REAL BACKEND) ═════════════
  const assessLatLng = useCallback(async (latlng) => {
    const map = mapInstance.current;
    if (!map) return;

    map.flyTo([latlng.lat, latlng.lng], 12, { duration: 1.5 });

    setAssessLoading(true);
    setAssessResult(null);

    if (assessMarker.current) map.removeLayer(assessMarker.current);
    if (assessCircle.current) map.removeLayer(assessCircle.current);

    assessCircle.current = L.circleMarker([latlng.lat, latlng.lng], {
      radius: 8, color: '#ffffff', fillColor: '#6366f1', fillOpacity: 0.9, weight: 2,
    }).addTo(map).bindPopup('Menganalisis...').openPopup();

    try {
      const res = await fetch(`/ai-api/v1/assess?lat=${latlng.lat}&lon=${latlng.lng}&year=${globalYear || '2026'}`);
      const json = await res.json();
      if (!json.success) throw new Error(json.error?.message || 'Gagal menganalisis titik');

      const scoreColor = getScoreColor(json.data.green_priority_score || 0);
      assessCircle.current
        .setLatLng([latlng.lat, latlng.lng])
        .setStyle({ fillColor: scoreColor })
        .setPopupContent(`<strong>${json.data.location.area_type}</strong> · Skor ${json.data.green_priority_score}`)
        .openPopup();

      const resultData = { ...json.data, isAnalyzingLLM: true, isLoadingPlants: true };
      setAssessResult(resultData);

      // Update local override score so the dot color updates to match real-time
      setAssessedScores(prev => ({
        ...prev,
        [`${latlng.lat},${latlng.lng}`]: json.data.green_priority_score
      }));

      // Panggil LLM streaming
      analyzeLlm({
        pm25: json.data.pm25?.value || 0,
        ndvi: json.data.ndvi_adjusted || 0,
        lst: json.data.lst?.value || 0,
        no2: json.data.no2?.value || 0,
        slope: json.data.slope?.slope || 0,
        elevation: json.data.slope?.elevation || 0,
        water: json.data.water?.occurrence || 0,
        area: json.data.location.area_type,
        status: json.data.status,
        karhutla_risk: json.data.karhutla_risk
      }, (chunkText) => {
        setAssessResult(prev => {
          if (!prev) return prev;
          if (Math.abs(prev.location.lat - latlng.lat) > 0.0001 || Math.abs(prev.location.lon - latlng.lng) > 0.0001) return prev;
          const cleanText = chunkText.replace(/<think>[\s\S]*?(?:<\/think>|$)/g, '').trimStart();
          return {
            ...prev,
            isAnalyzingLLM: cleanText.length === 0,
            reasoning: cleanText,
            saran_aksi: ""
          };
        });
      }).then(() => {
        setAssessResult(prev => {
          if (!prev) return prev;
          if (Math.abs(prev.location.lat - latlng.lat) > 0.0001 || Math.abs(prev.location.lon - latlng.lng) > 0.0001) return prev;
          return {
            ...prev,
            isAnalyzingLLM: false,
          };
        });
      }).catch(e => {
        setAssessResult(prev => {
          if (!prev) return prev;
          if (Math.abs(prev.location.lat - latlng.lat) > 0.0001 || Math.abs(prev.location.lon - latlng.lng) > 0.0001) return prev;
          return {
            ...prev,
            isAnalyzingLLM: false,
            reasoning: "Gagal memuat analisis AI.",
          };
        });
      });

      // Panggil rekomendasi tanaman dari jurnal via LLM (background)
      fetch('/api/v1/plant-advice/llm', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          area_type: json.data.location.area_type || 'unknown',
          soil_desc: 'unknown',
          sun_desc: 'unknown',
          moist_desc: 'unknown',
          top_plants: []
        })
      })
      .then(r => r.json())
      .then(llmJson => {
        setAssessResult(prev => {
          if (!prev) return prev;
          if (Math.abs(prev.location.lat - latlng.lat) > 0.0001 || Math.abs(prev.location.lon - latlng.lng) > 0.0001) return prev;
          return {
            ...prev,
            isLoadingPlants: false,
            recommendations: (llmJson.success && llmJson.data?.recommendations) ? llmJson.data.recommendations : (prev.recommendations || [])
          };
        });
      })
      .catch(e => {
        console.error('Gagal mengambil rekomendasi tanaman:', e);
        setAssessResult(prev => {
          if (!prev) return prev;
          if (Math.abs(prev.location.lat - latlng.lat) > 0.0001 || Math.abs(prev.location.lon - latlng.lng) > 0.0001) return prev;
          return { ...prev, isLoadingPlants: false };
        });
      });

    } catch (err) {
      assessCircle.current.setPopupContent(`❌ ${err.message}`).openPopup();
    } finally {
      setAssessLoading(false);
    }
  }, [globalYear]);

  // ═══════════════════ Markers ═══════════════════
  useEffect(() => {
    const map = mapInstance.current;
    if (!map) return;
    markersRef.current.forEach(m => map.removeLayer(m));
    markersRef.current = [];

    if (!locations) return;

    locations.forEach(loc => {
      const overrideScore = assessedScores[`${loc.lat},${loc.lon}`];
      const isPending = overrideScore === undefined && loc.green_priority_score === null;
      const score = overrideScore !== undefined ? overrideScore : (loc.green_priority_score || 0);
      
      const color = isPending ? '#3B82F6' : getScoreColor(score);
      const size = isPending ? 18 : getScoreSize(score);
      const sel = loc.id === selectedId;
      const cityName = loc.kota || (isPending ? 'Mengecek...' : loc.area_type || 'Unknown');
      const provinceName = loc.provinsi || '';
      const statusText = isPending ? 'Sedang dianalisis' : loc.status || '—';
      const markerLabel = `${cityName}: skor prioritas ${isPending ? 'sedang dianalisis' : score}, status ${statusText}`;
      const icon = L.divIcon({
        html: `<div style="width:${size}px;height:${size}px;background:${color};border:${sel ? '3px solid #fff' : '2px solid rgba(255,255,255,0.5)'};border-radius:50%;opacity:0.9;box-shadow:0 0 ${sel ? '12px' : '6px'}${color}66;transition:all 0.3s;"></div>`,
        iconSize: [size, size], iconAnchor: [size / 2, size / 2], className: '',
      });
      const marker = L.marker([loc.lat, loc.lon], { icon, title: markerLabel, alt: markerLabel })
        .addTo(map)
        .bindPopup(`
          <div style="font-family:'Fira Sans';min-width:200px">
            <div style="font-weight:600;font-size:14px;display:flex;justify-content:space-between">
              <span>${escapeHtml(cityName)}</span>
              <span style="color:${color};font-weight:700">${isPending ? '...' : score}</span>
            </div>
            <div style="font-size:11px;color:#94A3B8;margin-top:2px">${escapeHtml(provinceName)} | ${escapeHtml(statusText)}</div>
            ${loc.green_priority_score ? `<div style="margin-top:6px;font-size:11px;color:#CBD5E1">Prioritas ${escapeHtml(loc.status || '—')}</div>` : ''}
          </div>`);
      marker.getElement()?.setAttribute('aria-label', markerLabel);
      marker.on('click', () => {
        onSelect?.(loc.id);
        const latlng = { lat: loc.lat, lng: loc.lon };
        setClickLatLng(latlng);
        if (!showPlantAdvisor) {
          assessLatLng(latlng);
        } else {
          map.flyTo([loc.lat, loc.lon], 12, { duration: 1.5 });
        }
      });
      markersRef.current.push(marker);
    });
  }, [locations, selectedId, onSelect, assessedScores, assessLatLng, showPlantAdvisor]);

  // ═══════════════════ Batch Assess Map Markers ═══════════════════
  useEffect(() => {
    let isMounted = true;
    if (!locations.length) return;
    
    // Jika tahun 2026 (sekarang), biarkan App.jsx yang melakukan batch assess untuk menghindari duplicate request
    if (!globalYear || globalYear === '2026') return;

    // Batch fetch scores for all locations untuk Time Machine (masa lalu)
    const payload = locations.map(loc => ({
      id: loc.id,
      lat: parseFloat(loc.lat),
      lon: parseFloat(loc.lon)
    }));
    
    const reqBody = { locations: payload, year: parseInt(globalYear) };
    
    fetch(`/ai-api/v1/assess-batch`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(reqBody)
    })
      .then(r => r.json())
      .then(json => {
        if (!isMounted) return;
        if (json.success && json.data) {
          // json.data is a dict { loc_id: { green_priority_score: X, status: Y } }
          setAssessedScores(prev => {
            const newScores = { ...prev };
            locations.forEach(loc => {
              if (json.data[loc.id]) {
                newScores[`${loc.lat},${loc.lon}`] = json.data[loc.id].green_priority_score;
              }
            });
            return newScores;
          });
        }
      })
      .catch((e) => {
        console.error("Batch assessment failed", e);
      });

    return () => {
      isMounted = false;
    };
  }, [locations, globalYear]);

  // ═══════════════════ Auto Assess ═══════════════════
  useEffect(() => {
    if (autoAssessTarget && mapInstance.current) {
      mapInstance.current.flyTo([autoAssessTarget.lat, autoAssessTarget.lng], 15, { duration: 1.5 });
      assessLatLng(autoAssessTarget);
    }
  }, [autoAssessTarget, assessLatLng]);

  // ═══════════════════ Map click handler ═══════════════════
  useEffect(() => {
    const map = mapInstance.current;
    if (!map) return;
    const handler = (e) => {
      setClickLatLng({ lat: e.latlng.lat, lng: e.latlng.lng });
      if (!showPlantAdvisor) assessLatLng(e.latlng);
    };
    map.on('click', handler);
    return () => { map.off('click', handler); };
  }, [assessLatLng, showPlantAdvisor]);

  // ═══════════════════ Close assess result ═══════════════════
  const closeAssess = () => {
    setAssessResult(null);
    if (assessCircle.current) {
      mapInstance.current?.removeLayer(assessCircle.current);
      assessCircle.current = null;
    }
  };

  // ═══════════════════ Render ═══════════════════
  return (
    <div className="map-canvas-wrapper relative w-full h-full">

      {/* ═══ OVERLAY MODE CESIUM 3D GLOBE (Eksperimen) ════════ */}
      {isCesiumMode && (
        <div className="absolute inset-0 z-[2000] hidden md:block">
          <CesiumView
            focusLat={focus3DTarget.lat}
            focusLng={focus3DTarget.lng}
            markerColorHex={
              assessResult 
                ? (assessResult.green_priority_score >= 70 ? '#EF4444' 
                   : assessResult.green_priority_score >= 40 ? '#F59E0B' 
                   : '#10B981')
                : '#3B82F6' // default loading/initial color (Blue)
            }
            onClose={() => setIsCesiumMode(false)}
            onMapClick={assessLatLng}
          />
        </div>
      )}

      <div ref={mapRef} className="w-full h-full" />

      {/* Loading spinner */}
      {assessLoading && (
        <div className="absolute top-1/2 left-1/2 transform -translate-x-1/2 -translate-y-1/2 bg-white px-6 py-4 rounded-xl shadow-2xl flex flex-col items-center gap-3 z-50">
          <div className="w-8 h-8 border-4 border-accent border-t-transparent rounded-full animate-spin" />
          <span className="text-[#059669] font-medium text-sm text-center">
            Menganalisis data...
          </span>
        </div>
      )}

      {assessResult && (
        <AssessResultCard
          data={assessResult}
          isCesiumMode={isCesiumMode}
          onClose={closeAssess}
          onCloseCesium={() => setIsCesiumMode(false)}
          onViewCesium={(lat, lng) => {
            setFocus3DTarget({ lat, lng });
            setIsCesiumMode(true);
          }}
        />
      )}

      {/* Plant Advisor overlay */}
      {showPlantAdvisor && (
        <PlantAdvisorCard
          onClose={() => { setShowPlantAdvisor(false); setAssessResult(null); }}
          lat={clickLatLng?.lat}
          lon={clickLatLng?.lng}
        />
      )}

      {/* Top Left Controls: Global Year Dropdown & Search */}
      <div className="absolute top-4 left-4 z-[1000] flex flex-col md:flex-row gap-2 md:gap-3 pointer-events-none">
        
        {/* Global Year Dropdown */}
        <div className="map-floating-ui bg-surface-alt/90 backdrop-blur-xl px-2.5 py-1.5 md:px-3.5 md:py-2.5 rounded-xl flex items-center gap-1.5 md:gap-2.5 border border-glass/5 pointer-events-auto shadow-lg self-start">
          <label className="text-[9px] md:text-[10px] font-bold text-fg-4 uppercase tracking-widest whitespace-nowrap">Tahun:</label>
          <div className="relative">
            <select
              value={globalYear}
              onChange={(e) => setGlobalYear(e.target.value)}
              aria-label="Pilih tahun data peta"
              className="appearance-none bg-glass/[0.03] hover:bg-glass/[0.06] text-fg text-xs font-semibold pl-2 pr-6 md:pl-3 md:pr-8 py-1 md:py-1.5 rounded-xl border border-glass/5 outline-none cursor-pointer transition-colors focus:border-accent/50"
            >
              {['2026', '2025', '2024', '2023', '2022', '2021', '2020', '2019'].map(y => (
                <option key={y} value={y} className="bg-surface-alt">{y}</option>
              ))}
            </select>
            <div className="absolute right-2 top-1/2 -translate-y-1/2 pointer-events-none text-fg-4 transition-colors">
              <svg className="w-2.5 h-2.5 md:w-3 md:h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19 9l-7 7-7-7"></path></svg>
            </div>
          </div>
        </div>

        {/* Map Search Box */}
        <div className="pointer-events-auto">
          <MapSearchBox 
            onSelect={(location) => {
              if (mapInstance.current) {
                mapInstance.current.flyTo([location.lat, location.lng], 15, { duration: 1.5 });
                assessLatLng(location);
              }
            }} 
          />
        </div>

      </div>

      {/* Locate Me Button — Desktop only, hidden on mobile */}

      {/* Layer control panel */}
      <MapControls
        basemap={basemap} setBasemap={setBasemap}
        activeLayer={activeLayer} setActiveLayer={setActiveLayer}
        isMenuOpen={isMenuOpen} setIsMenuOpen={setIsMenuOpen}
        hideOnMobile={showPlantAdvisor || !!assessResult}
      />

      {/* Plant Advisor toggle button */}
      {!showPlantAdvisor && (
        <button
          onClick={() => {
            setShowPlantAdvisor(true);
            setIsMenuOpen(false);
          }}
          className={`map-floating-ui plant-advisor-btn absolute bottom-20 md:bottom-8 left-4 md:left-[40%] z-[1000] flex items-center gap-2 px-5 py-3.5 rounded-2xl text-[11px] font-bold shadow-2xl transition-all duration-300 cursor-pointer ${isMenuOpen ? 'hidden md:flex' : ''
            } bg-gradient-to-r from-surface-alt to-elevated text-accent-fg hover:scale-105 active:scale-95 group`}
        >
          <div className="plant-advisor-btn-icon bg-accent/20 p-1.5 rounded-lg group-hover:bg-accent group-hover:text-white transition-colors duration-300">
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M3 9a2 2 0 012-2h.93a2 2 0 001.664-.89l.812-1.22A2 2 0 0110.07 4h3.86a2 2 0 011.664.89l.812 1.22A2 2 0 0018.07 7H19a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2V9z"
              />
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M15 13a3 3 0 11-6 0 3 3 0 016 0z"
              />
            </svg>
          </div>
          <span className="tracking-wide">Identifikasi Lahan</span>
        </button>
      )}
    </div>
  );
}
