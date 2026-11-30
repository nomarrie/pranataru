/**
 * MapboxView.jsx — Photorealistic 3D Drone View (Mapbox GL JS)
 *
 * STYLE: satellite-streets-v12 (classic, proven — bukan standard-satellite v3
 *        yang konflik dengan custom fill-extrusion layers)
 *
 * Rendering stack (urutan initialization wajib):
 *   style.load → addSource DEM → setTerrain → fog → sky → vegetation → buildings
 */

import { useEffect, useRef, useState, useCallback } from 'react';
import mapboxgl from 'mapbox-gl';
import 'mapbox-gl/dist/mapbox-gl.css';
import AssessResultCard from './AssessResultCard';
import MapControls from './MapControls';
import { analyzeLlm } from '../api';

mapboxgl.accessToken = import.meta.env.VITE_MAPBOX_TOKEN || '';

function getScoreColor(s) {
  if (s >= 70) return '#EF4444';
  if (s >= 40) return '#F59E0B';
  return '#10B981';
}

// ── Fog & sun position per lighting preset ────────────────────
const PRESETS = {
  dawn:  { sun: [50,  85], fog: { color: 'rgb(255,190,140)', 'high-color': 'rgb(200,80,30)',  'horizon-blend': 0.08, 'space-color': 'rgb(11,11,25)', 'star-intensity': 0.6  } },
  day:   { sun: [0,  45],  fog: { color: 'rgb(186,210,235)', 'high-color': 'rgb(36,92,223)',  'horizon-blend': 0.04, 'space-color': 'rgb(11,11,25)', 'star-intensity': 0.1  } },
  dusk:  { sun: [330, 85], fog: { color: 'rgb(255,150,80)',  'high-color': 'rgb(160,40,20)',  'horizon-blend': 0.08, 'space-color': 'rgb(11,11,25)', 'star-intensity': 0.5  } },
  night: { sun: [0,  95],  fog: { color: 'rgb(20,30,50)',    'high-color': 'rgb(10,20,60)',   'horizon-blend': 0.04, 'space-color': 'rgb(5,5,20)',   'star-intensity': 0.95 } },
};

/**
 * init3DLayers — dipanggil di dalam 'style.load', urutan wajib:
 * 1. addSource DEM dulu
 * 2. setTerrain (setelah source ada)
 * 3. setFog
 * 4. addLayer sky
 * 5. addLayer vegetation
 * 6. addLayer buildings (sisipkan sebelum label layer)
 */
function init3DLayers(map, exaggeration) {
  const preset = PRESETS.day;

  // ① NASA SRTM Digital Elevation Model — sumber data ketinggian tanah
  map.addSource('mapbox-dem', {
    type: 'raster-dem',
    url: 'mapbox://mapbox.mapbox-terrain-dem-v1',
    tileSize: 512,
    maxzoom: 14,
  });

  // ② Aktivasi terrain — GPU warps map mesh berdasarkan DEM
  map.setTerrain({ source: 'mapbox-dem', exaggeration });

  // ③ Atmospheric fog — memberikan kedalaman pada horizon
  map.setFog({ range: [0.8, 8], ...preset.fog });

  // ④ Sky layer — langit atmosferik realistis
  map.addLayer({
    id: 'eco-sky',
    type: 'sky',
    paint: {
      'sky-type': 'atmosphere',
      'sky-atmosphere-sun': preset.sun,
      'sky-atmosphere-sun-intensity': 15,
    },
  });

  // ⑤ Temukan label layer pertama untuk dijadikan anchor insert
  //    (layers kita harus di bawah label agar tidak tertimpa)
  const labelLayerId = map.getStyle().layers
    .find(l => l.type === 'symbol' && l.layout?.['text-field'])
    ?.id;


  // ⑦ Bangunan 3D
  //    KUNCI FIX: TIDAK ada filter ['==', 'extrude', 'true']
  //    karena bangunan Indonesia di OSM tidak punya tag extrude=true
  //    Fallback height: 10m untuk bangunan tanpa data tinggi
  map.addLayer({
    id: 'eco-buildings-3d',
    source: 'composite',
    'source-layer': 'building',
    type: 'fill-extrusion',
    minzoom: 14,
    paint: {
      'fill-extrusion-color': '#F8FAFC', // Warna putih tulang bersih
      // Animasi extrusi saat zoom in (zoom 14→15 = 0→full height)
      'fill-extrusion-height': [
        'interpolate', ['linear'], ['zoom'],
        14, 0,
        15, ['coalesce', ['get', 'height'], 10],
      ],
      'fill-extrusion-base': [
        'interpolate', ['linear'], ['zoom'],
        14, 0,
        15, ['coalesce', ['get', 'min_height'], 0],
      ],
      'fill-extrusion-opacity': 0.9,
      'fill-extrusion-vertical-gradient': true,
      // Ambient occlusion untuk shading realistis antar bangunan
      'fill-extrusion-ambient-occlusion-intensity': 0.4,
      'fill-extrusion-ambient-occlusion-radius': 3.0,
    },
  }, labelLayerId);
}

// ═════════════════════════════════════════════════════════════
// MapboxView Component
// ═════════════════════════════════════════════════════════════
export default function MapboxView({ focusLat, focusLng, locations = [], onClose }) {
  const containerRef = useRef(null);
  const mapRef       = useRef(null);
  const markersRef   = useRef([]);
  const ndviRef      = useRef(false);

  const [assessResult, setAssessResult]   = useState(null);
  const [assessLoading, setAssessLoading] = useState(false);
  const [exaggeration, setExaggeration]   = useState(1.5);
  const [activeHeatmap, setActiveHeatmap] = useState(null);
  const [isMenuOpen, setIsMenuOpen]       = useState(false);
  const [mapReady, setMapReady]           = useState(false);
  const [globalYear]                      = useState('2026');

  // ── AI Assess ─────────────────────────────────────────────
  const assessLatLng = useCallback(async (lat, lng) => {
    const map = mapRef.current;
    if (!map) return;
    setAssessLoading(true);
    setAssessResult(null);
    map.flyTo({ center: [lng, lat], zoom: 16, pitch: 70, bearing: -20, duration: 1800, essential: true });
    try {
      const res  = await fetch(`/ai-api/v1/assess?lat=${lat}&lon=${lng}&year=${globalYear}`);
      const json = await res.json();
      if (!json.success) throw new Error(json.error?.message || 'Gagal');
      setAssessResult({ ...json.data, isAnalyzingLLM: true });
      analyzeLlm(
        { pm25: json.data.pm25?.value||0, ndvi: json.data.ndvi_adjusted||0,
          lst: json.data.lst?.value||0, no2: json.data.no2?.value||0,
          slope: json.data.slope?.slope||0, elevation: json.data.slope?.elevation||0,
          water: json.data.water?.occurrence||0,
          area: json.data.location.area_type, status: json.data.status,
          karhutla_risk: json.data.karhutla_risk },
        (chunk) => {
          const clean = chunk.replace(/<think>[\s\S]*?(?:<\/think>|$)/g, '').trimStart();
          setAssessResult(prev => prev ? { ...prev, isAnalyzingLLM: !clean, reasoning: clean, saran_aksi: '' } : prev);
        }
      ).catch(() =>
        setAssessResult(prev => prev ? { ...prev, isAnalyzingLLM: false, reasoning: 'Gagal memuat analisis AI.' } : prev)
      );
    } catch (e) {
      console.error('[MapboxView] assess error:', e);
    } finally {
      setAssessLoading(false);
    }
  }, [globalYear]);

  // ── Map init — one time ────────────────────────────────────
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new mapboxgl.Map({
      container: containerRef.current,
      style: 'mapbox://styles/mapbox/streets-v12',
      center: [focusLng ?? 118.0, focusLat ?? -2.5],
      zoom: 14,
      pitch: 70,
      bearing: -20,
      antialias: true,
    });

    map.addControl(new mapboxgl.NavigationControl({ visualizePitch: true }), 'bottom-right');

    // ── SEMUA setup 3D di dalam style.load (urutan dijamin) ──
    map.on('style.load', () => {
      init3DLayers(map, 1.5);
      setMapReady(true);

      // Fly ke lokasi setelah 3D siap
      if (focusLat != null && focusLng != null) {
        map.flyTo({
          center: [focusLng, focusLat],
          zoom: 16, pitch: 70, bearing: -20,
          duration: 2800, essential: true,
        });
      }
    });

    map.on('click', (e) => {
      assessLatLng(e.lngLat.lat, e.lngLat.lng);
    });

    mapRef.current = map;

    return () => {
      markersRef.current.forEach(m => m.remove());
      markersRef.current = [];
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ── Dynamic terrain update ─────────────────────────────────
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    map.setTerrain({ source: 'mapbox-dem', exaggeration });
  }, [exaggeration, mapReady]);

  // ── GEE Heatmap raster overlay (mirip 2D) ──────────────────
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    // Cleanup layer sebelumnya
    if (map.getLayer('eco-gee-heatmap')) map.removeLayer('eco-gee-heatmap');
    if (map.getSource('eco-gee-src')) map.removeSource('eco-gee-src');

    if (!activeHeatmap) return;

    let endpoint = '';
    if (activeHeatmap === 'ndvi') {
      const bounds = map.getBounds();
      const bbox = bounds
        ? [bounds.getWest(), bounds.getSouth(), bounds.getEast(), bounds.getNorth()].join(',')
        : '117.5,-3.0,118.5,-2.0';
      endpoint = `/ai-api/v1/gee/mapid?year=${globalYear}&bbox=${encodeURIComponent(bbox)}`;
    }
    else if (activeHeatmap === 'lst') endpoint = `/ai-api/v1/gee/mapid/lst?year=${globalYear}`;
    else if (activeHeatmap === 'no2') endpoint = `/ai-api/v1/gee/mapid/no2?year=${globalYear}`;
    else if (activeHeatmap === 'priority_heatmap') endpoint = `/ai-api/v1/gee/mapid/priority_heatmap?year=${globalYear}`;
    else if (activeHeatmap === 'hotspot') endpoint = `/ai-api/v1/gee/mapid/hotspot?year=${globalYear}`;
    else endpoint = `/ai-api/v1/gee/mapid/${activeHeatmap}`;

    fetch(endpoint)
      .then(r => r.json())
      .then(data => {
        const map2 = mapRef.current;
        if (!map2 || !data.url_format || activeHeatmap !== activeHeatmap) return;

        const tileUrl = typeof data.url_format === 'string' && data.url_format.startsWith('/api/v1/gee/')
          ? data.url_format.replace('/api/v1/gee/', '/ai-api/v1/gee/')
          : data.url_format;
        
        map2.addSource('eco-gee-src', { type: 'raster', tiles: [tileUrl], tileSize: 256 });
        
        // Letakkan di bawah layer gedung
        const insertBefore = map2.getLayer('eco-buildings-3d') ? 'eco-buildings-3d' : undefined;
        map2.addLayer({
          id: 'eco-gee-heatmap',
          type: 'raster',
          source: 'eco-gee-src',
          paint: { 'raster-opacity': activeHeatmap === 'hotspot' ? 0.85 : 0.6 }
        }, insertBefore);
      })
      .catch(e => console.warn('[MapboxView] Heatmap error:', e));
  }, [activeHeatmap, mapReady, globalYear]);

  // ═════════════════════════════════════════════════════════
  // RENDER
  // ═════════════════════════════════════════════════════════
  return (
    <div className="relative w-full h-full bg-base">

      <div ref={containerRef} className="w-full h-full" />

      {/* Loading AI */}
      {assessLoading && (
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2
          bg-base/95 backdrop-blur-xl px-7 py-5 rounded-2xl shadow-2xl z-50
          flex flex-col items-center gap-3 border border-accent/20 pointer-events-none">
          <div className="w-10 h-10 border-4 border-accent/20 border-t-[#10B981] rounded-full animate-spin" />
          <span className="text-accent-300 font-semibold text-sm">Menganalisis lokasi 3D...</span>
        </div>
      )}

      {assessResult && (
        <AssessResultCard data={assessResult} onClose={() => setAssessResult(null)} />
      )}

      {/* ═══ TOP-LEFT PANEL ══════════════════════════════════ */}
      <div className="absolute top-4 left-4 z-[500] flex flex-col gap-2 max-w-[230px]">

        {/* Badge */}
        <div className="flex items-center gap-2.5 bg-base/90 backdrop-blur-xl
          px-4 py-2.5 rounded-2xl border border-accent/25
          shadow-[0_0_20px_rgba(16,185,129,0.15)]">
          <div className="w-7 h-7 rounded-xl bg-gradient-to-br from-[#059669] to-[#34D399]
            flex items-center justify-center shrink-0">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none"
              stroke="white" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 2L2 7l10 5 10-5-10-5z"/>
              <path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/>
            </svg>
          </div>
          <div>
            <div className="text-fg text-[11px] font-bold">Mapbox 3D Drone</div>
            <div className={`text-[9px] ${mapReady ? 'text-accent-300' : 'text-warning-fg'}`}>
              {mapReady ? 'Terrain · Gedung aktif' : 'Memuat style...'}
            </div>
          </div>
        </div>



        {/* Close button (Moved below badge) */}
        <button onClick={onClose}
          className="mt-2 flex items-center gap-2
            bg-base/90 backdrop-blur-xl px-4 py-2.5 rounded-2xl
            border border-glass/10 text-fg-4 hover:text-fg
            hover:border-red-500/30 hover:bg-red-500/10
            transition-all duration-300 cursor-pointer text-[11px] font-semibold">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
            <path d="M18 6L6 18M6 6l12 12"/>
          </svg>
          Kembali ke 2D
        </button>
      </div>

      {/* ═══ TOP-RIGHT PANEL (MapControls dari 2D) ════════════ */}
      <MapControls
        basemap="streets" setBasemap={() => {}}
        activeLayer={activeHeatmap} setActiveLayer={setActiveHeatmap}
        isMenuOpen={isMenuOpen} setIsMenuOpen={setIsMenuOpen}
        hideOnMobile={false}
        hideBasemap={true}
      />


      <div className="absolute bottom-3 left-1/2 -translate-x-1/2 z-[500]
        text-[9px] text-fg-5 pointer-events-none whitespace-nowrap">
        Mapbox GL JS v3 · streets-v12 · NASA SRTM · OpenStreetMap
      </div>
    </div>
  );
}
