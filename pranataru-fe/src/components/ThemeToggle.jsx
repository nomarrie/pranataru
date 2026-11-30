import { useTheme } from '../hooks/useTheme';

/* Ikon SVG inline — matahari & bulan saling bertukar dengan rotasi + skala */
function SunIcon({ className = '' }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden="true">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" />
    </svg>
  );
}

function MoonIcon({ className = '' }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden="true">
      <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
    </svg>
  );
}

/** Ikon yang ditukar: tampilkan Bulan di dark mode, Matahari di light mode. */
function ThemeIcon({ isLight, size = 20 }) {
  const base = 'absolute inset-0 m-auto transition-all duration-500 ease-[cubic-bezier(0.34,1.56,0.64,1)]';
  return (
    <span className="relative inline-block shrink-0" style={{ width: size, height: size }}>
      <MoonIcon className={`${base} ${isLight ? 'opacity-0 -rotate-90 scale-50' : 'opacity-100 rotate-0 scale-100'}`} />
      <SunIcon className={`${base} ${isLight ? 'opacity-100 rotate-0 scale-100' : 'opacity-0 rotate-90 scale-50'}`} />
    </span>
  );
}

/**
 * ThemeToggle
 * - variant="sidebar": baris penuh menyatu dengan NavBtn + switch pill
 * - variant="mobile" : item bottom-nav (ikon + label)
 * - variant="icon"   : tombol ikon bulat
 */
export default function ThemeToggle({ variant = 'sidebar' }) {
  const { isLight, toggleTheme } = useTheme();
  const label = isLight ? 'Aktifkan mode gelap' : 'Aktifkan mode terang';

  if (variant === 'mobile') {
    return (
      <button
        type="button"
        id="theme-toggle-mobile"
        onClick={toggleTheme}
        aria-label={label}
        aria-pressed={isLight}
        className="relative flex-1 flex flex-col items-center justify-center h-full cursor-pointer text-dark-400 active:scale-95 transition-transform"
      >
        <span className={isLight ? 'text-warning-fg' : 'text-dark-400'}>
          <ThemeIcon isLight={isLight} size={24} />
        </span>
        <span className="text-[10px] mt-1">{isLight ? 'Terang' : 'Gelap'}</span>
      </button>
    );
  }

  if (variant === 'icon') {
    return (
      <button
        type="button"
        id="theme-toggle-icon"
        onClick={toggleTheme}
        aria-label={label}
        aria-pressed={isLight}
        title={label}
        className="w-9 h-9 rounded-xl flex items-center justify-center border border-line bg-elevated/60 text-fg-3 hover:text-fg hover:bg-elevated transition-colors cursor-pointer"
      >
        <ThemeIcon isLight={isLight} size={18} />
      </button>
    );
  }

  return (
    <button
      type="button"
      id="theme-toggle-sidebar"
      onClick={toggleTheme}
      aria-label={label}
      aria-pressed={isLight}
      title={label}
      className="group w-full flex items-center gap-2 p-2 px-3 rounded-2xl text-dark-400 hover:text-fg hover:bg-dark-700 transition-colors duration-200 cursor-pointer"
    >
      <span className={`w-8 h-8 rounded-xl flex items-center justify-center transition-colors ${isLight ? 'text-warning-fg' : 'text-inherit'}`}>
        <ThemeIcon isLight={isLight} size={20} />
      </span>
      <span className="flex-1 text-left text-sm font-medium whitespace-nowrap text-dark-300 group-hover:text-fg">
        {isLight ? 'Mode Terang' : 'Mode Gelap'}
      </span>
      {/* Switch pill */}
      <span
        aria-hidden="true"
        className={`theme-switch-pill ${isLight ? 'theme-switch-pill-active' : ''} relative w-9 h-5 rounded-full border transition-colors duration-300 ${isLight ? 'bg-accent border-accent' : 'bg-dark-700 border-line-strong'}`}
      >
        <span
          className={`absolute top-1/2 left-0.5 w-3.5 h-3.5 -translate-y-1/2 rounded-full bg-white shadow-sm transition-transform duration-300 ease-[cubic-bezier(0.34,1.56,0.64,1)] ${isLight ? 'translate-x-4' : 'translate-x-0'}`}
        />
      </span>
    </button>
  );
}
