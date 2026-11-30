import React, { useEffect, useRef, useState } from 'react';
import * as Cesium from 'cesium';
import MapControls from './MapControls';

// Supaya tidak perlu import CSS cesium manual di index.html, Vite plugin sudah handle
// tapi terkadang butuh import css global cesium
import 'cesium/Build/Cesium/Widgets/widgets.css';

function normalizeGeeTileUrl(url) {
  if (typeof url !== 'string') return url;
  if (url.startsWith('/api/v1/gee/')) return url.replace('/api/v1/gee/', '/ai-api/v1/gee/');
  return url;
}

export default function CesiumView({ focusLat, focusLng, onClose, onMapClick, markerColorHex = '#3B82F6' }) {
  const containerRef = useRef(null);
  const viewerRef = useRef(null);
  const markerEntityRef = useRef(null);
  
  // State untuk Heatmaps & Basemap
  const [activeLayer, setActiveLayer] = useState(null);
  const [basemap, setBasemap] = useState('satellite');
  const [isMenuOpen, setIsMenuOpen] = useState(() => window.innerWidth >= 768);
  const imageryLayerRef = useRef(null);
  const mapboxBasemapLayerRef = useRef(null);

  useEffect(() => {
    if (!containerRef.current || viewerRef.current) return;

    const cesiumToken = import.meta.env.VITE_CESIUM_ION_TOKEN || '';
    if (cesiumToken) {
      Cesium.Ion.defaultAccessToken = cesiumToken;
    }

    // 2. Inisialisasi Viewer Cesium (Menggunakan Satelit Default Cesium / Bing Maps)
    const viewer = new Cesium.Viewer(containerRef.current, {
      baseLayerPicker: false,
      geocoder: false,
      homeButton: false,
      infoBox: false,
      navigationHelpButton: false,
      sceneModePicker: false,
      animation: false,
      timeline: false,
      fullscreenButton: false,
      requestRenderMode: true, // Optimasi performa
    });

    // Efek lighting matahari agar bayangan gunung terlihat realistis
    viewer.scene.globe.enableLighting = true;

    // Hilangkan credit logo Cesium/Mapbox sementara (Opsional/Testing)
    const creditContainer = viewer.bottomContainer;
    if (creditContainer) creditContainer.style.display = 'none';

    viewerRef.current = viewer;

    // Load 3D Terrain & Buildings secara Asynchronous (API Cesium v1.116+)
    const load3D = async () => {
      try {
        // 1. Tambahkan Gunung 3D (Cesium World Terrain)
        const terrain = await Cesium.Terrain.fromWorldTerrain();
        viewer.scene.setTerrain(terrain);

        // 2. Tambahkan Gedung 3D (Cesium OSM Buildings) tanpa pewarnaan kustom
        const buildings = await Cesium.createOsmBuildingsAsync();
        viewer.scene.primitives.add(buildings);
      } catch (error) {
        console.warn('Gagal memuat 3D assets Cesium:', error);
      }
    };
    load3D();

    // 3. Terbang ke koordinat (Fly to)
    const lat = focusLat ?? -2.5;
    const lng = focusLng ?? 118.0;
    
    viewer.camera.flyTo({
      destination: Cesium.Cartesian3.fromDegrees(lng, lat, 2500), // Ketinggian 2500m
      orientation: {
        heading: Cesium.Math.toRadians(0.0),
        pitch: Cesium.Math.toRadians(-35.0), // Miring agar gunung terlihat
        roll: 0.0,
      },
      duration: 3,
    });

    // --- 3D Marker ---
    markerEntityRef.current = viewer.entities.add({
      position: Cesium.Cartesian3.fromDegrees(lng, lat, 0),
      point: {
        pixelSize: 12,
        color: Cesium.Color.fromCssColorString('#3B82F6'), // Default loading color
        outlineColor: Cesium.Color.WHITE,
        outlineWidth: 2,
        heightReference: Cesium.HeightReference.CLAMP_TO_GROUND, // Supaya marker menempel di terrain dan tidak geser (parallax)
        disableDepthTestDistance: Number.POSITIVE_INFINITY, // Selalu terlihat di atas terrain
      }
    });

    // --- Raycasting (Pendeteksi Klik pada 3D Globe) ---
    const handler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas);
    handler.setInputAction(function (click) {
      const ray = viewer.camera.getPickRay(click.position);
      if (!ray) return;
      const position = viewer.scene.globe.pick(ray, viewer.scene);
      
      if (position) {
        const cartographic = Cesium.Cartographic.fromCartesian(position);
        const clickedLng = Cesium.Math.toDegrees(cartographic.longitude);
        const clickedLat = Cesium.Math.toDegrees(cartographic.latitude);
        
        // Pindahkan marker
        if (markerEntityRef.current) {
          markerEntityRef.current.position = position;
        }
        
        // Panggil fungsi analisis di parent
        if (onMapClick) onMapClick({ lat: clickedLat, lng: clickedLng });
      }
    }, Cesium.ScreenSpaceEventType.LEFT_CLICK);

    return () => {
      handler.destroy();
      viewer.destroy();
      viewerRef.current = null;
    };
  }, []); // Hanya dipanggil sekali saat mount, abaikan focusLat/Lng agar tidak re-render/flyTo saat klik

  // Effect terpisah untuk update warna marker
  useEffect(() => {
    if (markerEntityRef.current && markerColorHex) {
      markerEntityRef.current.point.color = Cesium.Color.fromCssColorString(markerColorHex);
    }
  }, [markerColorHex]);

  // Effect terpisah untuk memindahkan kamera jika prop focus berubah (opsional, jika dipanggil dari luar)
  useEffect(() => {
    if (!viewerRef.current) return;
    const viewer = viewerRef.current;
    const lat = focusLat ?? -2.5;
    const lng = focusLng ?? 118.0;
    
    // Update marker position and color
    if (markerEntityRef.current) {
      markerEntityRef.current.position = Cesium.Cartesian3.fromDegrees(lng, lat, 0);
      if (markerColorHex) {
        markerEntityRef.current.point.color = Cesium.Color.fromCssColorString(markerColorHex);
      }
    }

  }, [focusLat, focusLng]);

  // Effect untuk mengganti Heatmap (GEE Layer)
  useEffect(() => {
    if (!viewerRef.current) return;
    const viewer = viewerRef.current;

    // Hapus layer lama jika ada
    if (imageryLayerRef.current) {
      viewer.imageryLayers.remove(imageryLayerRef.current);
      imageryLayerRef.current = null;
    }

    if (activeLayer) {
      const fetchLayer = async () => {
        try {
          const GEE_BASE = '/ai-api/v1/gee';
          let endpoint = `${GEE_BASE}/mapid${activeLayer === 'ndvi' ? '' : '/' + activeLayer}?year=2026`;
          
          if (activeLayer === 'ndvi') {
            // NDVI butuh parameter bounding box (bbox) di backend dengan format west,south,east,north
            const lat = focusLat ?? -2.5;
            const lng = focusLng ?? 118.0;
            const bbox = [lng - 0.5, lat - 0.5, lng + 0.5, lat + 0.5].join(',');
            endpoint += `&bbox=${encodeURIComponent(bbox)}`;
          }
          
          const res = await fetch(endpoint);
          const data = await res.json();
          
          if (data.url_format) {
            // Pasang ke Cesium
            const provider = new Cesium.UrlTemplateImageryProvider({
              url: normalizeGeeTileUrl(data.url_format),
              credit: 'Google Earth Engine',
            });
            const layer = viewer.imageryLayers.addImageryProvider(provider);
            layer.alpha = 0.65; // Transparansi agar satelit asli di bawahnya tetap terlihat
            imageryLayerRef.current = layer;
          }
        } catch (err) {
          console.error("Gagal memuat Cesium GEE Heatmap:", err);
        }
      };
      fetchLayer();
    }
  }, [activeLayer, focusLat, focusLng]);

  // Effect untuk mengganti Basemap (Satelit bawaan vs Mapbox Jalan)
  useEffect(() => {
    if (!viewerRef.current) return;
    const viewer = viewerRef.current;

    // Hapus mapbox layer lama jika ada
    if (mapboxBasemapLayerRef.current) {
      viewer.imageryLayers.remove(mapboxBasemapLayerRef.current);
      mapboxBasemapLayerRef.current = null;
    }

    if (basemap === 'streets' || basemap === 'dark') {
      const mapboxToken = import.meta.env.VITE_MAPBOX_TOKEN || '';
      const styleId = basemap === 'streets' ? 'streets-v12' : 'dark-v11';
      const provider = new Cesium.UrlTemplateImageryProvider({
        url: `https://api.mapbox.com/styles/v1/mapbox/${styleId}/tiles/256/{z}/{x}/{y}@2x?access_token=${mapboxToken}`,
        credit: '© Mapbox'
      });
      // Sisipkan di index 1 (di atas satelit bawaan), agar heatmap yang di top-level tidak tertimpa
      const layer = viewer.imageryLayers.addImageryProvider(provider, 1);
      mapboxBasemapLayerRef.current = layer;
    }
  }, [basemap]);

  return (
    <div className="relative w-full h-full bg-black">
      {/* UI Map Controls untuk Heatmap */}
      <MapControls 
        basemap={basemap}
        setBasemap={setBasemap}
        hideBasemap={false}
        activeLayer={activeLayer}
        setActiveLayer={setActiveLayer}
        isMenuOpen={isMenuOpen}
        setIsMenuOpen={setIsMenuOpen}
        hideOnMobile={false}
        hideNdvi={true}
      />
      {/* Container untuk Cesium */}
      <div ref={containerRef} className="w-full h-full absolute inset-0" />

      {/* Badge Informasi */}
      <div className="absolute top-4 left-4 z-[500] flex flex-col gap-2">
        <div className="flex items-center gap-2.5 bg-base/90 backdrop-blur-xl
          px-4 py-2.5 rounded-2xl border border-primary/25
          shadow-[0_0_20px_rgba(59,130,246,0.15)]">
          <div className="w-7 h-7 rounded-xl bg-gradient-to-br from-[#2563EB] to-[#60A5FA]
            flex items-center justify-center shrink-0">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none"
              stroke="white" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="12" cy="12" r="10"/>
              <path d="M2 12h20M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>
            </svg>
          </div>
          <div>
            <div className="text-fg text-[11px] font-bold">3D Mode</div>
          </div>
        </div>
        {onClose && (
          <button
            onClick={onClose}
            className="flex items-center gap-2 bg-base/90 hover:bg-elevated backdrop-blur-xl px-3.5 py-2 rounded-xl border border-line text-fg text-[11px] font-semibold shadow-lg transition-all cursor-pointer"
          >
            ← Kembali ke Peta 2D
          </button>
        )}
      </div>
      
      {/* Kontrol Navigasi Panduan */}
      <div className="absolute bottom-4 left-1/2 -translate-x-1/2 z-[500]
        bg-base/80 backdrop-blur-xl px-4 py-3 rounded-2xl border border-glass/5 flex gap-4">
        {[['Kiri','Geser Peta'],['Kanan','Zoom'],['Tengah','Putar (Tilt)']].map(([btn, action]) => (
          <div key={btn} className="flex items-center gap-2">
            <div className="text-[9px] font-bold bg-primary/15 text-primary-light px-2 py-0.5 rounded-md">Klik {btn}</div>
            <span className="text-[10px] text-fg-3">{action}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
