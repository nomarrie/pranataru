import { useCallback, useSyncExternalStore } from 'react';

/**
 * Theme store — sumber kebenaran adalah atribut `data-theme` pada <html>.
 *
 * - Nilai awal sudah di-set oleh inline script di index.html SEBELUM React
 *   dimuat (mencegah FOUC). Hook ini hanya membaca & mengubahnya.
 * - Default: 'dark' (preferensi sistem `prefers-color-scheme` sengaja diabaikan).
 * - Pilihan pengguna disimpan di localStorage dengan key THEME_STORAGE_KEY.
 */
export const THEME_STORAGE_KEY = 'pranataru_theme';
const TRANSITION_MS = 350;

const root = () => document.documentElement;

export function getTheme() {
  return root().getAttribute('data-theme') === 'light' ? 'light' : 'dark';
}

let transitionTimer;

export function setTheme(theme) {
  const next = theme === 'light' ? 'light' : 'dark';
  if (next === getTheme()) return;

  // Aktifkan transisi warna hanya selama pergantian tema
  const html = root();
  html.classList.add('theme-transition');
  clearTimeout(transitionTimer);
  transitionTimer = setTimeout(() => html.classList.remove('theme-transition'), TRANSITION_MS);

  html.setAttribute('data-theme', next);
  document.querySelector('meta[name="theme-color"]')
    ?.setAttribute('content', next === 'light' ? '#f8fafc' : '#0B1121');

  try {
    localStorage.setItem(THEME_STORAGE_KEY, next);
  } catch {
    /* storage diblokir (mode privat) — tema tetap berlaku untuk sesi ini */
  }
}

function subscribe(callback) {
  const observer = new MutationObserver(callback);
  observer.observe(root(), { attributes: true, attributeFilter: ['data-theme'] });

  // Sinkron antar-tab
  const onStorage = (e) => {
    if (e.key === THEME_STORAGE_KEY && e.newValue) setTheme(e.newValue);
  };
  window.addEventListener('storage', onStorage);

  return () => {
    observer.disconnect();
    window.removeEventListener('storage', onStorage);
  };
}

/** @returns {{ theme: 'dark' | 'light', isLight: boolean, setTheme: Function, toggleTheme: Function }} */
export function useTheme() {
  const theme = useSyncExternalStore(subscribe, getTheme, () => 'dark');
  const toggleTheme = useCallback(() => setTheme(getTheme() === 'light' ? 'dark' : 'light'), []);
  return { theme, isLight: theme === 'light', setTheme, toggleTheme };
}
