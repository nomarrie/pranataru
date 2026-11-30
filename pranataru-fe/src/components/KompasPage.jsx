import { useState, useEffect, useRef, useCallback } from 'react';
import L from 'leaflet';
import { Map, Satellite, Layers, AlertTriangle, LocateFixed, RefreshCw, Compass, Radio } from 'lucide-react';
import KompasBottomSheet from './KompasBottomSheet';
import IotPairingPage from './IotPairingPage';
import { socket } from '../main';

const MAPBOX_TOKEN = import.meta.env.VITE_MAPBOX_TOKEN || '';

const TILE_URLS = {
  dark: MAPBOX_TOKEN
    ? `https://api.mapbox.com/styles/v1/mapbox/dark-v11/tiles/256/{z}/{x}/{y}@2x?access_token=${MAPBOX_TOKEN}`
    : 'https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}',
  satellite: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
  streets:   'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
};

/* ── GPS Error Overlay ─────────────────────────────── */
function GpsErrorOverlay({ onRetry }) {
  const openSettings = () => {
    if (/android/i.test(navigator.userAgent)) {
      window.open('intent:#Intent;action=android.settings.LOCATION_SOURCE_SETTINGS;end', '_blank');
    } else {
      window.open('app-settings:', '_blank');
    }
  };
  return (
    <div className="absolute inset-0 z-[2000] flex flex-col items-center justify-center p-8 text-center"
      style={{ background: 'rgb(var(--overlay-rgb) / 0.96)', backdropFilter: 'blur(16px)' }}>
      <div className="relative mb-8">
        <div className="w-24 h-24 rounded-full bg-accent/10 flex items-center justify-center">
          <div className="absolute w-24 h-24 rounded-full border-2 border-accent/30 animate-ping" />
          <LocateFixed size={36} className="text-accent-fg" />
        </div>
        <div className="absolute -top-1 -right-1 w-7 h-7 rounded-full bg-danger flex items-center justify-center">
          <AlertTriangle size={14} className="text-white" />
        </div>
      </div>
      <h2 className="text-xl font-bold text-fg mb-3">GPS Diperlukan</h2>
      <p className="text-sm text-fg-3 leading-relaxed max-w-xs mb-8">
        Halaman Kompas membutuhkan akses lokasi GPS untuk menampilkan kondisi lingkungan di sekitarmu secara real-time.
      </p>
      <div className="w-full max-w-xs bg-glass/[0.04] rounded-2xl p-5 mb-6 text-left space-y-3">
        <p className="text-[10px] font-bold text-fg-4 uppercase tracking-widest mb-3">Cara Mengaktifkan</p>
        {[
          'Pastikan GPS / Lokasi HP sudah aktif',
          'Izinkan akses lokasi saat browser meminta',
          'Jika sudah diblokir, buka pengaturan browser & reset izin lokasi',
        ].map((text, i) => (
          <div key={i} className="flex items-start gap-3">
            <div className="w-5 h-5 rounded-full bg-accent/20 text-accent-fg text-[10px] font-black flex items-center justify-center shrink-0 mt-0.5">{i + 1}</div>
            <p className="text-xs text-fg-2 leading-relaxed">{text}</p>
          </div>
        ))}
      </div>
      <button onClick={onRetry}
        className="btn-primary-action w-full max-w-xs py-4 rounded-2xl font-bold text-sm flex items-center justify-center gap-2.5 mb-3 active:scale-95 transition-all cursor-pointer"
        style={{ background: 'linear-gradient(135deg,#10B981,#059669)', color: 'white', boxShadow: '0 4px 24px rgba(16,185,129,0.35)' }}>
        <RefreshCw size={16} /> Coba Lagi
      </button>
      <button onClick={openSettings}
        className="w-full max-w-xs py-3.5 rounded-2xl font-semibold text-sm border border-glass/10 text-fg-3 hover:text-fg cursor-pointer">
        Buka Pengaturan GPS
      </button>
    </div>
  );
}

/* ── Compass Rose ──────────────────────────────────── */
function CompassRose({ heading }) {
  const dialRot = heading != null ? -heading : 0;
  return (
    <div className="absolute top-4 right-4 z-[1000] w-16 h-16 select-none"
      style={{ filter: 'drop-shadow(0 4px 12px rgba(0,0,0,0.5))' }}>
      <div className="absolute inset-0 rounded-full border border-glass/10"
        style={{ background: 'rgb(var(--overlay-rgb) / 0.85)', backdropFilter: 'blur(12px)' }} />
      <div className="absolute inset-0 flex items-center justify-center"
        style={{ transform: `rotate(${dialRot}deg)`, transition: 'transform 0.12s ease-out' }}>
        <svg width="64" height="64" viewBox="0 0 64 64" fill="none">
          {[0,45,90,135,180,225,270,315].map(a => {
            const r = a * Math.PI / 180, r1 = 28, r2 = a % 90 === 0 ? 22 : 25;
            return <line key={a}
              x1={32 + r1*Math.sin(r)} y1={32 - r1*Math.cos(r)}
              x2={32 + r2*Math.sin(r)} y2={32 - r2*Math.cos(r)}
              style={{ stroke: a % 90 === 0 ? 'rgb(var(--glass-rgb) / 0.5)' : 'rgb(var(--glass-rgb) / 0.2)' }}
              strokeWidth={a % 90 === 0 ? 1.5 : 1} />;
          })}
          <text x="32" y="11" textAnchor="middle" fontSize="8" fontWeight="800" fill="#EF4444" fontFamily="system-ui">N</text>
          <text x="32" y="57" textAnchor="middle" fontSize="7" fontWeight="600" style={{ fill: 'rgb(var(--glass-rgb) / 0.5)' }} fontFamily="system-ui">S</text>
          <text x="55" y="35" textAnchor="middle" fontSize="7" fontWeight="600" style={{ fill: 'rgb(var(--glass-rgb) / 0.5)' }} fontFamily="system-ui">E</text>
          <text x="9"  y="35" textAnchor="middle" fontSize="7" fontWeight="600" style={{ fill: 'rgb(var(--glass-rgb) / 0.5)' }} fontFamily="system-ui">W</text>
        </svg>
      </div>
      <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
        <div className="w-2 h-2 rounded-full bg-glass/60" />
      </div>
    </div>
  );
}

/* ── Dynamic marker (dot or arrow) ─────────────────── */
function buildArrowIcon() {
  return L.divIcon({
    html: `<div class="kompas-user-marker" style="width:44px;height:44px;display:flex;align-items:center;justify-content:center;">
      
      <!-- Pulsing Dot (shown when heading is null) -->
      <div class="kompas-dot" style="display:none;position:relative;width:40px;height:40px;align-items:center;justify-content:center;">
        <div style="width:18px;height:18px;border-radius:50%;background:#4285F4;border:3px solid #fff;box-shadow:0 0 10px rgba(66,133,244,0.5);animation:kompas-pulse 2s infinite;"></div>
      </div>

      <!-- Arrow SVG (shown when heading is available) -->
      <svg class="kompas-arrow-svg" width="44" height="44" viewBox="0 0 44 44" fill="none"
        style="display:none;transform-origin:center;transition:transform 0.12s ease-out;overflow:visible;">
        <defs>
          <filter id="ka-sh" x="-60%" y="-60%" width="220%" height="220%">
            <feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="rgba(66,133,244,0.6)"/>
          </filter>
        </defs>
        <circle cx="22" cy="22" r="11" fill="rgba(66,133,244,0.15)" stroke="rgba(66,133,244,0.35)" stroke-width="1"/>
        <path d="M22 6 L32 36 L22 30 L12 36 Z" fill="#4285F4" stroke="white" stroke-width="2.5" stroke-linejoin="round" filter="url(#ka-sh)"/>
        <circle cx="22" cy="22" r="3" fill="white" opacity="0.95"/>
      </svg>
    </div>`,
    iconSize:   [44, 44],
    iconAnchor: [22, 22],
    className:  '',
  });
}

/* ── Update arrow rotation directly via DOM ────────── */
function rotateArrow(deg) {
  document.querySelectorAll('.kompas-user-marker').forEach(el => {
    const dot = el.querySelector('.kompas-dot');
    const arrow = el.querySelector('.kompas-arrow-svg');
    if (deg == null) {
      if (dot) dot.style.display = 'flex';
      if (arrow) arrow.style.display = 'none';
    } else {
      if (dot) dot.style.display = 'none';
      if (arrow) {
        arrow.style.display = 'block';
        arrow.style.transform = `rotate(${deg}deg)`;
      }
    }
  });
}

function normalizeIotSensorData(data) {
  if (!data || typeof data !== 'object') return null;
  const numericKeys = [
    'pm1_0', 'pm2_5', 'pm10', 'pm1_0_cf1', 'pm2_5_cf1',
    'soil_raw', 'soil_moisture_percent', 'light_lux',
    'temperature_c', 'humidity_percent', 'pressure_hpa',
  ];
  const normalized = { ...data };
  for (const key of numericKeys) {
    if (normalized[key] == null) continue;
    const value = Number(normalized[key]);
    if (Number.isFinite(value)) normalized[key] = value;
    else delete normalized[key];
  }
  if (normalized.soil_moisture_percent != null) {
    normalized.soil_moisture_percent = Math.max(0, Math.min(100, normalized.soil_moisture_percent));
  }
  if (normalized.humidity_percent != null) {
    normalized.humidity_percent = Math.max(0, Math.min(100, normalized.humidity_percent));
  }
  normalized.received_at = new Date().toISOString();
  return normalized;
}

/* ══════════════════════════════════════════════════
   KompasPage
══════════════════════════════════════════════════ */
export default function KompasPage() {
  const mapRef        = useRef(null);
  const mapInstance   = useRef(null);
  const tileLayerRef  = useRef(null);
  const userMarkerRef = useRef(null);
  const accuracyRef   = useRef(null);
  const watchIdRef    = useRef(null);
  const headingRef    = useRef(null);
  const assessedKey   = useRef(null);
  const lastAssessPos = useRef(null);
  const orientationAttached = useRef(false);

  const [basemap,       setBasemap]       = useState('satellite');
  const [userPos,       setUserPos]       = useState(null);
  const [gpsError,      setGpsError]      = useState(null);
  const [gpsLoading,    setGpsLoading]    = useState(true);
  const [heading,       setHeading]       = useState(null);
  const [assessData,    setAssessData]    = useState(null);
  const [assessLoading, setAssessLoading] = useState(false);
  const [iosNeedsPerm,  setIosNeedsPerm]  = useState(false);

  // IoT pairing state
  const [showIot,       setShowIot]       = useState(false);
  const [iotSession,    setIotSession]    = useState(() => {
    try { return JSON.parse(localStorage.getItem('pranataru_iot_session') || 'null'); } catch { return null; }
  });
  const [iotSensorData, setIotSensorData] = useState(null);
  const iotSessionRef = useRef(iotSession);

  // Keep ref in sync
  useEffect(() => {
    iotSessionRef.current = iotSession;
    if (iotSession) {
      localStorage.setItem('pranataru_iot_session', JSON.stringify(iotSession));
    } else {
      localStorage.removeItem('pranataru_iot_session');
      setIotSensorData(null);
    }
  }, [iotSession]);

  /* ── Pulse animation for dot ─────────────────────── */
  useEffect(() => {
    if (document.getElementById('kompas-pulse-anim')) return;
    const s = document.createElement('style');
    s.id = 'kompas-pulse-anim';
    s.textContent = `@keyframes kompas-pulse { 0%,100%{box-shadow:0 0 0 4px rgba(66,133,244,.2)} 50%{box-shadow:0 0 0 10px rgba(66,133,244,.5)} }`;
    document.head.appendChild(s);
  }, []);

  /* ── IoT: join WS room, send GPS/env, and keep REST fallback ── */
  const latestEnvRef = useRef({ userPos: null, assessData: null, heading: null });
  useEffect(() => {
    latestEnvRef.current = { userPos, assessData, heading };
  }, [userPos, assessData, heading]);

  useEffect(() => {
    if (!iotSession) return;
    const { sessionToken } = iotSession;
    const sessionHeader = { 'X-Session-Token': sessionToken };
    let wsReady = false;

    const joinSocket = () => {
      socket.emit('iot:phone:join', { sessionToken }, (ack) => {
        if (ack?.success) {
          wsReady = true;
        } else if (ack?.error) {
          setIotSession(null);
        }
      });
    };

    const handleSensor = data => {
      const normalized = normalizeIotSensorData(data);
      if (normalized) setIotSensorData(normalized);
    };
    const handleUnpaired = () => {
      setIotSession(null);
    };
    const handleIotError = () => {
      // REST fallback below will clear the session if the token is invalid.
      wsReady = false;
    };

    socket.on('connect', joinSocket);
    socket.on('iot:sensor', handleSensor);
    socket.on('iot:unpaired', handleUnpaired);
    socket.on('iot:error', handleIotError);
    if (socket.connected) joinSocket();

    // Send GPS + assess data to server every 5 seconds
    const sendEnv = async () => {
      const { userPos: pos, assessData: snap, heading: hdg } = latestEnvRef.current;
      if (!pos) return;
      const body = {
        lat: pos.lat, lon: pos.lng,
        accuracy: pos.accuracy ?? null,
        heading: hdg ?? null,
        ...(snap ? {
          ndvi: snap.ndvi_adjusted ?? snap.ndvi?.value ?? null,
          lst:  snap.lst?.value ?? null,
          no2:  snap.no2?.value ?? null,
          pm25_gee: snap.pm25?.value ?? null,
          score: snap.green_priority_score ?? null,
          status: snap.status ?? null,
          area_type: snap.location?.area_type ?? null,
        } : {}),
      };
      try {
        if (wsReady && socket.connected) {
          socket.emit('iot:env', body, (ack) => {
            if (ack && !ack.success) setIotSession(null);
          });
        } else {
          const res = await fetch('/api/v1/iot/env', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', ...sessionHeader },
            body: JSON.stringify(body),
          });
          if (res.status === 401) setIotSession(null);
        }
      } catch {}
    };

    // REST fallback for PM sensor data when WS is unavailable.
    const pollSensor = async () => {
      if (wsReady && socket.connected) return;
      try {
        const res = await fetch('/api/v1/iot/sensor', { headers: sessionHeader });
        if (res.status === 401) { setIotSession(null); return; }
        const json = await res.json();
        if (json.success && json.data) {
          const normalized = normalizeIotSensorData(json.data);
          if (normalized) setIotSensorData(normalized);
        }
      } catch {}
    };

    sendEnv();
    pollSensor();
    const envId    = setInterval(sendEnv, 5000);
    const sensorId = setInterval(pollSensor, 5000);
    return () => {
      clearInterval(envId);
      clearInterval(sensorId);
      socket.off('connect', joinSocket);
      socket.off('iot:sensor', handleSensor);
      socket.off('iot:unpaired', handleUnpaired);
      socket.off('iot:error', handleIotError);
    };
  }, [iotSession]);

  /* ── Init Leaflet ────────────────────────────────── */
  useEffect(() => {
    if (mapInstance.current) return;
    const map = L.map(mapRef.current, {
      center: [-2.5, 118], zoom: 5,
      zoomControl: false, attributionControl: false,
    });
    L.control.attribution({ position: 'bottomleft', prefix: false }).addTo(map);
    L.control.zoom({ position: 'bottomright' }).addTo(map);
    tileLayerRef.current = L.tileLayer(TILE_URLS.satellite, { maxZoom: 20 }).addTo(map);
    mapInstance.current = map;
    return () => { map.remove(); mapInstance.current = null; };
  }, []);

  /* ── Basemap swap ────────────────────────────────── */
  useEffect(() => {
    const map = mapInstance.current;
    if (!map) return;
    if (tileLayerRef.current) map.removeLayer(tileLayerRef.current);
    tileLayerRef.current = L.tileLayer(TILE_URLS[basemap], { maxZoom: 20 }).addTo(map);
  }, [basemap]);

  /* ── Update compass rose state + rotate DOM arrow ── */
  useEffect(() => {
    headingRef.current = heading;
    rotateArrow(heading);
  }, [heading]);

  /* ── Orientation handler (core logic) ───────────── */
  const hasAbsoluteOrientation = useRef(false);
  const handleOrientationEvent = useCallback((e) => {
    if (e.type === 'deviceorientationabsolute' && e.alpha != null) {
      hasAbsoluteOrientation.current = true;
    } else if (e.type === 'deviceorientation' && hasAbsoluteOrientation.current) {
      return;
    }
    let deg = null;
    // iOS Safari provides webkitCompassHeading (true north, clockwise)
    if (e.webkitCompassHeading != null) {
      deg = e.webkitCompassHeading;
    } else if (e.alpha != null) {
      // Android: alpha = degrees from North, counter-clockwise → invert
      deg = (360 - e.alpha + 360) % 360;
    }
    if (deg != null) setHeading(Math.round(deg));
  }, []);

  /* ── Attach orientation events ───────────────────── */
  const attachOrientation = useCallback(() => {
    if (orientationAttached.current) return;
    orientationAttached.current = true;
    // deviceorientationabsolute = Chrome Android (true north, more accurate)
    // deviceorientation          = fallback (iOS + older Android)
    window.addEventListener('deviceorientationabsolute', handleOrientationEvent, true);
    window.addEventListener('deviceorientation', handleOrientationEvent, true);
  }, [handleOrientationEvent]);

  /* ── Request iOS permission then attach ──────────── */
  const requestOrientation = useCallback(async () => {
    if (typeof DeviceOrientationEvent === 'undefined') return;

    if (typeof DeviceOrientationEvent.requestPermission === 'function') {
      // iOS 13+ requires explicit user gesture
      setIosNeedsPerm(true);
      return; // wait for user to tap button
    }
    // Android / desktop — just attach
    attachOrientation();
  }, [attachOrientation]);

  /* ── iOS permission button handler ──────────────── */
  const handleIosPermission = useCallback(async () => {
    try {
      const perm = await DeviceOrientationEvent.requestPermission();
      if (perm === 'granted') {
        setIosNeedsPerm(false);
        attachOrientation();
      }
    } catch (e) {
      console.warn('[Kompas] iOS orientation permission error', e);
    }
  }, [attachOrientation]);

  /* ── Assess location ─────────────────────────────── */
  const assessLocation = useCallback(async (lat, lng) => {
    const key = `${lat.toFixed(4)},${lng.toFixed(4)}`;
    if (assessedKey.current === key) return;
    assessedKey.current = key;
    setAssessLoading(true);
    setAssessData(null);
    try {
      const res  = await fetch(`/ai-api/v1/assess?lat=${lat}&lon=${lng}&year=2026`);
      const json = await res.json();
      if (json.success) setAssessData(json.data);
    } catch (e) { console.error('[KompasPage] assess failed', e); }
    finally { setAssessLoading(false); }
  }, []);

  /* ── GPS watch ───────────────────────────────────── */
  const startGpsWatch = useCallback(() => {
    setGpsLoading(true);
    setGpsError(null);

    if (!navigator.geolocation) {
      setGpsError('Geolocation tidak didukung browser ini.');
      setGpsLoading(false);
      return;
    }

    let firstFix = true;

    watchIdRef.current = navigator.geolocation.watchPosition(
      ({ coords: { latitude: lat, longitude: lng, accuracy: acc } }) => {
        setUserPos({ lat, lng, accuracy: acc });
        setGpsLoading(false);
        setGpsError(null);

        // Create or move marker
        if (userMarkerRef.current) {
          userMarkerRef.current.setLatLng([lat, lng]);
          // Re-apply rotation after Leaflet DOM update
          requestAnimationFrame(() => rotateArrow(headingRef.current));
        } else if (mapInstance.current) {
          userMarkerRef.current = L.marker([lat, lng], {
            icon: buildArrowIcon(),
            zIndexOffset: 1000,
          }).addTo(mapInstance.current);
          requestAnimationFrame(() => rotateArrow(headingRef.current));
        }

        // Accuracy circle
        if (accuracyRef.current) {
          accuracyRef.current.setLatLng([lat, lng]).setRadius(acc);
        } else if (mapInstance.current) {
          accuracyRef.current = L.circle([lat, lng], {
            radius: acc, color: '#4285F4', fillColor: '#4285F4',
            fillOpacity: 0.08, weight: 1,
          }).addTo(mapInstance.current);
        }

        if (firstFix) {
          firstFix = false;
          mapInstance.current?.flyTo([lat, lng], 17, { duration: 1.8 });
          assessLocation(lat, lng);
          requestOrientation();
          lastAssessPos.current = { lat, lng };
        } else {
          const prev = lastAssessPos.current;
          if (prev) {
            const d = Math.sqrt((lat - prev.lat) ** 2 + (lng - prev.lng) ** 2);
            if (d > 0.0005) {
              lastAssessPos.current = { lat, lng };
              assessedKey.current = null;
              assessLocation(lat, lng);
            }
          }
        }
      },
      (err) => {
        setGpsLoading(false);
        setGpsError(err.message || 'GPS tidak tersedia.');
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 5000 }
    );
  }, [assessLocation, requestOrientation]);

  /* ── Mount ───────────────────────────────────────── */
  useEffect(() => {
    startGpsWatch();
    return () => {
      if (watchIdRef.current != null)
        navigator.geolocation.clearWatch(watchIdRef.current);
      window.removeEventListener('deviceorientationabsolute', handleOrientationEvent, true);
      window.removeEventListener('deviceorientation', handleOrientationEvent, true);
    };
  }, []); // eslint-disable-line

  /* ── Retry ───────────────────────────────────────── */
  const handleRetry = useCallback(() => {
    if (watchIdRef.current != null) navigator.geolocation.clearWatch(watchIdRef.current);
    assessedKey.current = null;
    lastAssessPos.current = null;
    orientationAttached.current = false;
    setUserPos(null);
    setAssessData(null);
    startGpsWatch();
  }, [startGpsWatch]);

  /* ── Render ──────────────────────────────────────── */
  return (
    <div className="relative w-full h-full overflow-hidden bg-base touch-none overscroll-none">

      {/* Leaflet — always in DOM */}
      <div ref={mapRef} className="absolute inset-0 z-0" />

      {/* GPS searching */}
      {gpsLoading && (
        <div className="absolute inset-0 z-[1500] flex flex-col items-center justify-center"
          style={{ background: 'rgb(var(--overlay-rgb) / 0.85)', backdropFilter: 'blur(8px)' }}>
          <div className="relative mb-6">
            <div className="w-20 h-20 rounded-full bg-[#4285F4]/10 flex items-center justify-center">
              <div className="absolute w-20 h-20 rounded-full border-2 border-[#4285F4]/30 animate-ping" />
              <LocateFixed size={32} className="text-[#4285F4] animate-pulse" />
            </div>
          </div>
          <p className="text-fg font-semibold text-base mb-1">Mencari sinyal GPS...</p>
          <p className="text-fg-4 text-sm">Pastikan GPS HP sudah aktif</p>
        </div>
      )}

      {/* GPS denied */}
      {!gpsLoading && gpsError && <GpsErrorOverlay onRetry={handleRetry} />}

      {/* iOS compass permission banner (moved to bottom above sheet) */}
      {iosNeedsPerm && !gpsLoading && !gpsError && (
        <div className="absolute bottom-24 left-4 right-4 z-[1000] rounded-2xl p-4 flex items-center gap-3 shadow-2xl"
          style={{ background: 'rgb(var(--overlay-rgb) / 0.95)', backdropFilter: 'blur(16px)', border: '1px solid rgba(66,133,244,0.3)' }}>
          <Compass size={24} className="text-[#4285F4] shrink-0" />
          <div className="flex-1 min-w-0">
            <p className="text-xs font-bold text-fg mb-0.5">Izinkan Sensor Kompas</p>
            <p className="text-[10px] text-fg-4">Melihat arah mata angin dan panah</p>
          </div>
          <button onClick={handleIosPermission}
            className="shrink-0 px-3 py-2 rounded-xl text-[11px] font-bold text-white cursor-pointer hover:bg-[#3367D6] transition-colors"
            style={{ background: '#4285F4' }}>
            Izinkan
          </button>
          <button onClick={() => setIosNeedsPerm(false)} className="shrink-0 text-fg-4 hover:text-fg p-1">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
          </button>
        </div>
      )}

      {/* Compass rose (only show if heading is active) */}
      {heading != null && <CompassRose heading={heading} />}

      {/* Basemap selector */}
      <div className="absolute top-4 left-4 z-[1000] flex gap-1.5 bg-base/90 backdrop-blur-xl rounded-2xl p-1.5 border border-glass/[0.06]">
        {[
          { id: 'satellite', Icon: Satellite, label: 'Satelit' },
          { id: 'dark',      Icon: Map,       label: 'Gelap'   },
          { id: 'streets',   Icon: Layers,    label: 'Jalan'   },
        ].map(({ id, Icon, label }) => (
          <button key={id} onClick={() => setBasemap(id)} title={label}
            className={`flex flex-col items-center gap-1 px-3 py-2 rounded-xl text-[9px] font-bold uppercase tracking-widest transition-all duration-200 cursor-pointer
              ${basemap === id
                ? 'bg-accent text-white shadow-[0_0_12px_rgba(16,185,129,0.4)]'
                : 'text-fg-4 hover:text-fg hover:bg-glass/[0.06]'}`}>
            <Icon size={16} />{label}
          </button>
        ))}
      </div>

      {/* Re-center */}
      {userPos && (
        <button
          onClick={() => mapInstance.current?.flyTo([userPos.lat, userPos.lng], 17, { duration: 1.2 })}
          className="absolute z-[1000] w-11 h-11 rounded-2xl bg-base/90 backdrop-blur-xl border border-glass/[0.06] flex items-center justify-center text-[#4285F4] hover:bg-[#4285F4]/20 transition-all cursor-pointer active:scale-90"
          style={{ top: heading != null ? 'calc(5.5rem + env(safe-area-inset-top, 0px))' : 'calc(1rem + env(safe-area-inset-top, 0px))', right: '1rem' }} title="Ke lokasi saya">
          <LocateFixed size={20} />
        </button>
      )}

      {/* Heading debug badge — helps user verify sensor working */}
      {heading != null && (
        <div className="absolute bottom-24 right-4 z-[1000] px-2.5 py-1.5 rounded-xl bg-base/90 border border-glass/[0.06] text-[10px] font-mono text-[#4285F4]">
          {Math.round(heading)}°
        </div>
      )}

      {/* IoT toggle button (Moved from top-center to right side below Re-center) */}
      <button
        onClick={() => setShowIot(v => !v)}
        className="absolute z-[1000] w-11 h-11 rounded-2xl backdrop-blur-xl border flex items-center justify-center transition-all cursor-pointer active:scale-90"
        style={{
          top: heading != null ? 'calc(9rem + env(safe-area-inset-top, 0px))' : 'calc(4.5rem + env(safe-area-inset-top, 0px))', 
          right: '1rem',
          background: iotSession ? 'rgba(16,185,129,0.15)' : 'rgb(var(--overlay-rgb) / 0.90)',
          borderColor: iotSession ? 'rgba(16,185,129,0.4)' : 'rgb(var(--glass-rgb) / 0.06)',
          boxShadow: iotSession ? '0 0 16px rgba(16,185,129,0.25)' : 'none',
        }}
        title="Pairing IoT">
        <Radio size={18} className={iotSession ? 'text-accent-fg' : 'text-fg-4'} />
      </button>

      {/* IoT Pairing Panel */}
      {showIot && (
        <IotPairingPage
          onClose={() => setShowIot(false)}
          session={iotSession}
          onSessionChange={setIotSession}
        />
      )}

      <KompasBottomSheet
        assessData={assessData}
        assessLoading={assessLoading}
        userPos={userPos}
        heading={heading}
        iotSensorData={iotSensorData}
      />
    </div>
  );
}
