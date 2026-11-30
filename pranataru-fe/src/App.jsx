import { useState, useEffect, useRef } from 'react';
import { socket } from './main';
import Sidebar from './components/Sidebar';
import MapView from './components/MapView';
import LocationList from './components/LocationList';
import DetailPanel from './components/DetailPanel';
import SummaryCards from './components/SummaryCards';
import KompasPage from './components/KompasPage';
import ChatbotPage from './components/ChatbotPage';
import TutorialModal from './components/TutorialModal';
import ContextualHelp from './components/ContextualHelp';
import { getLocations, getSummary } from './api';

export default function App() {
  const [locations, setLocations] = useState([]);
  const [summary, setSummary] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [view, setView] = useState('map');
  const [page, setPage] = useState('dashboard');
  const [toast, setToast] = useState(null);
  const [autoAssessTarget, setAutoAssessTarget] = useState(null);
  const [showTutorial, setShowTutorial] = useState(() => localStorage.getItem('pranataru_tutorial_seen') !== 'true');
  const [forceHelp, setForceHelp] = useState(false);
  const [hideBanner, setHideBanner] = useState(() => localStorage.getItem('pranataru_hide_banner') === 'true');
  const liveBatchCacheRef = useRef(new Map());
  const isBatchInFlightRef = useRef(false);

  const closeTutorial = () => {
    localStorage.setItem('pranataru_tutorial_seen', 'true');
    setShowTutorial(false);
  };

  const handleDismissBanner = () => {
    localStorage.setItem('pranataru_hide_banner', 'true');
    setHideBanner(true);
  };

  const refreshData = (forceLiveBatch = false) => {
    getLocations().then(async (locs) => {
      // Pertahankan skor live hanya jika DB belum memiliki skor, tanpa menimpa perubahan area_type/metadata dari DB
      setLocations((prev) => {
        const prevMap = new Map(prev.map(p => [p.id, p]));
        const merged = locs.map(l => {
          const existing = prevMap.get(l.id) || liveBatchCacheRef.current.get(l.id);
          if (l.green_priority_score == null && existing?.green_priority_score != null) {
            return {
              ...l,
              green_priority_score: existing.green_priority_score,
              status: l.status || existing.status,
              is_live: existing.is_live ?? true,
            };
          }
          return l;
        });
        const prevSig = JSON.stringify(prev.map(x => [x.id, x.green_priority_score, x.status, x.area_type]));
        const nextSig = JSON.stringify(merged.map(x => [x.id, x.green_priority_score, x.status, x.area_type]));
        return prevSig === nextSig ? prev : merged;
      });

      const unassessedLocs = forceLiveBatch
        ? locs
        : locs.filter(l => l.green_priority_score == null && !liveBatchCacheRef.current.has(l.id));

      if (!unassessedLocs.length || isBatchInFlightRef.current) return;

      isBatchInFlightRef.current = true;
      try {
        const payload = unassessedLocs.map(l => ({ id: l.id, lat: parseFloat(l.lat), lon: parseFloat(l.lon) }));
        const res = await fetch(`/ai-api/v1/assess-batch`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ locations: payload })
        });
        if (!res.ok) return;
        const json = await res.json();
        if (json.success && json.data) {
          Object.entries(json.data).forEach(([id, live]) => {
            liveBatchCacheRef.current.set(Number(id) || id, { ...live, is_live: true });
            liveBatchCacheRef.current.set(String(id), { ...live, is_live: true });
          });
          setLocations(prev => prev.map(l => {
            const live = json.data[l.id] || liveBatchCacheRef.current.get(l.id);
            if (live) {
              return { ...l, ...live, is_live: true };
            }
            return l;
          }));
        }
      } catch (e) {
        console.error("Live batch failed", e);
      } finally {
        isBatchInFlightRef.current = false;
      }
    }).catch(() => { });
    getSummary().then(setSummary).catch(() => { });
  };

  useEffect(() => { refreshData(); }, []);

  // Auto-refresh every 10s
  useEffect(() => {
    const interval = setInterval(refreshData, 10000);
    return () => clearInterval(interval);
  }, []);

  // WebSocket real-time
  useEffect(() => {
    socket.on('score_updated', (d) => {
      setToast({ message: `Lokasi update — skor: ${d.score} (${d.status})`, type: d.status });
      setTimeout(() => setToast(null), 3000);
      refreshData();
    });
    socket.on('new_reading', () => refreshData());
    return () => { socket.off('score_updated'); socket.off('new_reading'); };
  }, []);

  const selected = locations.find(l => l.id === selectedId) || null;

  const showToast = (msg, type) => {
    setToast({ message: msg, type });
    setTimeout(() => setToast(null), 3000);
  };

  // Kompas page: full-screen mobile-only, no sidebar
  if (page === 'compass') {
    return (
      <div className="fixed inset-0 overflow-hidden touch-none overscroll-none bg-base pt-[env(safe-area-inset-top,0px)]">
        {/* Mobile bottom nav still visible so user can go back */}
        <Sidebar view={view} setView={setView} page={page} setPage={setPage} onShowTutorial={() => setShowTutorial(true)} />
        {/* KompasPage fills the screen minus the mobile bottom nav height */}
        <div className="absolute inset-0 pb-16 touch-none">
          <KompasPage />
        </div>
        {showTutorial && <TutorialModal onClose={closeTutorial} />}
      </div>
    );
  }

  if (page === 'chatbot') {
    return (
      <div className="fixed inset-0 flex overflow-hidden pb-16 md:pb-0 bg-base pt-[env(safe-area-inset-top,0px)]">
        <Sidebar view={view} setView={setView} page={page} setPage={setPage} onShowTutorial={() => setShowTutorial(true)} />
        <main className="flex-1 flex flex-col overflow-hidden bg-base">
          <ChatbotPage />
        </main>
        {showTutorial && <TutorialModal onClose={closeTutorial} />}
      </div>
    );
  }

  return (
    <div className="fixed inset-0 flex overflow-hidden pb-16 md:pb-0 bg-base pt-[env(safe-area-inset-top,0px)]">
      <Sidebar view={view} setView={setView} page={page} setPage={setPage} onShowTutorial={() => setShowTutorial(true)} />
      <main className="flex-1 flex flex-col overflow-hidden bg-base">
        <header className="app-header relative z-50 hidden md:flex items-center justify-between px-6 py-3 border-b border-line bg-raised">
          <div>
            <h1 className="text-lg font-semibold text-dark-100 font-mono">Dashboard</h1>
            <p className="text-xs text-dark-400">PranaTaru</p>
          </div>
          <ContextualHelp page={page} view={view} forceOpen={forceHelp} setForceOpen={setForceHelp} />
        </header>

        {view === 'list' && <SummaryCards summary={summary} />}

        {toast && (
          <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-sm font-medium shadow-lg animate-slide-in ${toast.type === 'danger' ? 'bg-red-600 text-white' :
              toast.type === 'Tinggi' ? 'bg-orange-600 text-white' :
                'bg-dark-700 text-dark-100'
            }`}>
            {toast.message}
          </div>
        )}


        <div className="flex-1 flex flex-col md:flex-row overflow-hidden gap-0 min-h-0">
          <div className={`flex-1 flex flex-col min-h-0 ${selected ? 'hidden md:flex md:w-3/5' : 'w-full'} transition-all duration-300 relative`}>
            {view === 'map' ? (
              <MapView
                locations={locations}
                selectedId={selectedId}
                onSelect={setSelectedId}
                autoAssessTarget={autoAssessTarget}
              />
            ) : (
              <LocationList
                locations={locations}
                selectedId={selectedId}
                onSelect={(id) => {
                  const loc = locations.find(l => l.id === id);
                  setSelectedId(id);
                  if (loc && loc.lat && loc.lon) {
                    setAutoAssessTarget({ lat: loc.lat, lng: loc.lon, timestamp: Date.now() });
                    setView('map');
                  }
                }}
              />
            )}
          </div>
          {selected && (
            <div className="w-full md:w-2/5 border-t md:border-t-0 md:border-l border-dark-700 overflow-y-auto bg-dark-800/30 flex-1 md:flex-none">
              <DetailPanel location={selected} onClose={() => setSelectedId(null)} showToast={showToast} onChanged={refreshData} />
            </div>
          )}
        </div>
      </main>

      {showTutorial && <TutorialModal onClose={closeTutorial} />}
    </div>
  );
}
