import { Building2, Compass, Lightbulb, Map, MessageSquare } from 'lucide-react';
import logo from '../assets/logo.png';
import ThemeToggle from './ThemeToggle';

export default function Sidebar({ view, setView, page, setPage, onShowTutorial }) {
  const NavBtn = ({ icon: Icon, active, onClick, title, badge }) => (
    <div className="relative w-full">
      <div onClick={onClick} className={`sidebar-nav-item w-full flex items-center gap-2 p-2 px-3 cursor-pointer transition-colors duration-200 ${active ? 'sidebar-nav-item-active border-l-4 rounded-xl border-accent bg-dark-700/50 text-fg' : 'rounded-2xl text-dark-400 hover:text-fg hover:bg-dark-700'}`} title={title}>
        <div className={`sidebar-nav-icon w-8 h-8 rounded-xl flex items-center justify-center transition-all duration-200 ${active ? 'text-accent' : 'text-inherit'}`}>
          <Icon size={20} />
        </div>
        <span className={`sidebar-nav-label text-sm font-medium whitespace-nowrap ${active ? 'text-fg' : 'text-dark-300 group-hover:text-fg'}`}>{title}</span>
      </div>
      {badge > 0 && (
        <span className="absolute -top-1 -right-1 w-4.5 h-4.5 rounded-full bg-danger text-white text-[9px] font-bold flex items-center justify-center">
          {badge}
        </span>
      )}
    </div>
  );

  const MobileNavBtn = ({ icon: Icon, active, onClick, title, badge }) => (
    <div className="relative flex-1 flex flex-col items-center justify-center h-full cursor-pointer" onClick={onClick}>
      <Icon size={24} className={active ? 'text-accent' : 'text-dark-400'} />
      <span className={`text-[10px] mt-1 ${active ? 'text-accent' : 'text-dark-400'}`}>{title}</span>
      {badge > 0 && (
        <span className="absolute top-2 right-1/4 w-4 h-4 rounded-full bg-danger text-white text-[9px] font-bold flex items-center justify-center">
          {badge}
        </span>
      )}
    </div>
  );

  return (
    <>
      {/* Desktop Sidebar — Kompas is mobile-only, not shown here */}
      <aside className="app-sidebar hidden md:flex w-56 bg-dark-900 border-r border-dark-700 flex-col items-start p-3 py-4 gap-4 shrink-0 z-40 relative">
        <div className="pt-3 w-full flex items-center gap-2">
          <img src={logo} alt="PranaTaru Logo" className="size-10 bg-white rounded-full" />
          <h1 className="text-fg text-xl font-bold">PranaTaru</h1>
        </div>

        <nav className="flex flex-col pt-5 gap-2 flex-1 w-full">
          <NavBtn icon={Map} active={page === 'dashboard' && view === 'map'} onClick={() => { setPage('dashboard'); setView('map'); }} title="Peta" />
          <NavBtn icon={Building2} active={page === 'dashboard' && view === 'list'} onClick={() => { setPage('dashboard'); setView('list'); }} title="Daftar Lokasi" />
          <NavBtn icon={MessageSquare} active={page === 'chatbot'} onClick={() => { setPage('chatbot'); }} title="Tara" />
          <div className="sidebar-divider w-full h-px bg-dark-700 my-2" />
          <NavBtn icon={Lightbulb} active={false} onClick={onShowTutorial} title="Panduan" />
        </nav>

        <ThemeToggle variant="sidebar" />

        {/* Kompas hint for desktop users */}
        <div className="sidebar-info-box w-full p-3 rounded-xl bg-dark-800 border border-dark-700">
          <div className="flex items-center gap-2 mb-1">
            <Compass size={14} className="sidebar-info-icon text-dark-400" />
            <span className="sidebar-info-title text-xs font-semibold text-dark-300">Kompas</span>
          </div>
          <p className="sidebar-info-text text-[10px] text-dark-500 leading-relaxed">
            Fitur Kompas tersedia di perangkat mobile. Akses melalui menu bawah di HP kamu.
          </p>
        </div>
      </aside>

      {/* Mobile Bottom Navigation */}
      <nav className="app-mobile-nav md:hidden fixed bottom-0 left-0 right-0 h-16 bg-dark-900 border-t border-dark-700 flex items-center justify-around z-[9999]">
        <MobileNavBtn icon={Map} active={page === 'dashboard' && view === 'map'} onClick={() => { setPage('dashboard'); setView('map'); }} title="Peta" />
        <MobileNavBtn icon={Building2} active={page === 'dashboard' && view === 'list'} onClick={() => { setPage('dashboard'); setView('list'); }} title="Daftar" />
        <MobileNavBtn icon={MessageSquare} active={page === 'chatbot'} onClick={() => setPage('chatbot')} title="Tara" />
        <MobileNavBtn icon={Compass} active={page === 'compass'} onClick={() => setPage('compass')} title="Kompas" />
        <MobileNavBtn icon={Lightbulb} active={false} onClick={onShowTutorial} title="Panduan" />
        <ThemeToggle variant="mobile" />
      </nav>
    </>
  );
}
