import React, { useState, useEffect, useRef } from 'react';

export default function MapSearchBox({ onSelect }) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState([]);
  const [isOpen, setIsOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const dropdownRef = useRef(null);
  const skipNextSearchRef = useRef(false);

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target)) {
        setIsOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  useEffect(() => {
    if (skipNextSearchRef.current) {
      skipNextSearchRef.current = false;
      return;
    }
    const timer = setTimeout(async () => {
      if (!query.trim()) {
        setResults([]);
        setIsOpen(false);
        return;
      }

      setLoading(true);
      try {
        const res = await fetch(`https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(query)}&limit=5&countrycodes=id`);
        const data = await res.json();
        setResults(data);
        setIsOpen(true);
      } catch (error) {
        console.error("Search failed:", error);
      } finally {
        setLoading(false);
      }
    }, 250); // Faster debounce for real-time feel

    return () => clearTimeout(timer);
  }, [query]);

  const handleSelect = (item) => {
    skipNextSearchRef.current = true;
    setQuery(item.display_name);
    setIsOpen(false);
    onSelect({
      lat: parseFloat(item.lat),
      lng: parseFloat(item.lon),
      name: item.display_name
    });
  };

  return (
    <div className="relative w-64" ref={dropdownRef}>
      <div className="map-floating-ui bg-surface-alt/90 backdrop-blur-xl rounded-xl border border-glass/5 flex items-center shadow-lg">
        <div className="pl-3 text-fg-4">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"></path>
          </svg>
        </div>
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Cari lokasi di Indonesia"
          placeholder="Cari lokasi (Mis: Jakarta)"
          className="w-full bg-transparent text-fg text-xs font-semibold px-3 py-2.5 outline-none placeholder-fg-4 focus:ring-0"
        />
        {query && !loading && (
          <button 
            onClick={() => { setQuery(''); setResults([]); setIsOpen(false); }}
            aria-label="Bersihkan pencarian lokasi"
            className="pr-3 text-fg-4 hover:text-fg transition-colors"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12"></path>
            </svg>
          </button>
        )}
        {loading && (
          <div className="pr-3">
            <div className="w-3 h-3 border-2 border-accent border-t-transparent rounded-full animate-spin"></div>
          </div>
        )}
      </div>

      {isOpen && results.length > 0 && (
        <div className="map-floating-ui absolute top-full left-0 w-full mt-2 bg-surface-alt/95 backdrop-blur-xl border border-glass/10 rounded-xl shadow-2xl overflow-hidden z-[1001]">
          <ul className="max-h-60 overflow-y-auto" role="listbox" aria-label="Hasil pencarian lokasi">
            {results.map((item) => (
              <li
                key={item.place_id}
                onClick={() => handleSelect(item)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault();
                    handleSelect(item);
                  }
                }}
                role="option"
                tabIndex={0}
                aria-selected="false"
                className="px-4 py-3 border-b border-glass/5 cursor-pointer hover:bg-glass/[0.06] transition-colors group"
              >
                <div className="text-xs text-fg font-medium group-hover:text-accent-fg transition-colors line-clamp-1">
                  {item.name || item.display_name.split(',')[0]}
                </div>
                <div className="text-[10px] text-fg-4 line-clamp-1 mt-0.5">
                  {item.display_name}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
      
      {isOpen && results.length === 0 && !loading && query.length > 0 && (
        <div className="map-floating-ui absolute top-full left-0 w-full mt-2 bg-surface-alt/95 backdrop-blur-xl border border-glass/10 rounded-xl shadow-2xl p-4 z-[1001] text-center text-xs text-fg-4">
          Lokasi tidak ditemukan
        </div>
      )}
    </div>
  );
}
