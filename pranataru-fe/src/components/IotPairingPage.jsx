import { useState, useEffect, useRef, useCallback } from 'react';
import {
  Wifi, Link2, Link2Off, Loader2, Power,
  Radio, X, ChevronRight,
} from 'lucide-react';

/* ── CodeInput — 6 kotak karakter (Hidden Input Pattern for Mobile) ── */
function CodeInput({ value, onChange }) {
  const inputRef = useRef(null);

  const handleClick = () => {
    inputRef.current?.focus();
  };

  return (
    <div className="relative flex gap-2 justify-center my-4" onClick={handleClick}>
      <input
        ref={inputRef}
        type="text"
        inputMode="text"
        autoComplete="off"
        autoCorrect="off"
        spellCheck="false"
        maxLength={6}
        value={value}
        onChange={e => onChange(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))}
        className="absolute inset-0 w-full h-full opacity-0 cursor-pointer text-[16px]"
        style={{ zIndex: 10, touchAction: 'none' }}
      />
      {Array.from({ length: 6 }).map((_, i) => {
        const isActive = value.length === i || (value.length === 6 && i === 5);
        const isFilled = !!value[i];
        return (
          <div
            key={i}
            className="w-11 h-12 flex items-center justify-center text-lg font-black rounded-xl border-2 transition-all duration-150"
            style={{
              background: 'var(--bg-surface)',
              color: isFilled ? 'var(--accent-fg)' : 'var(--fg-5)',
              borderColor: isActive ? 'var(--accent)' : isFilled ? 'var(--accent)' : 'var(--line-strong)',
              boxShadow: isActive ? '0 0 0 3px rgba(16,185,129,0.15)' : 'none',
            }}
          >
            {value[i] || ''}
          </div>
        );
      })}
    </div>
  );
}

/* ══════════════════════════════════════════════════════
   IotPairingPage
   Semua komunikasi ke /api/v1/iot/* di server — tidak
   perlu IP Pi, tidak perlu port khusus.
══════════════════════════════════════════════════════ */
export default function IotPairingPage({ onClose, session, onSessionChange }) {
  /* step: 'pair' | 'live' */
  const [step, setStep]   = useState(() => session ? 'live' : 'pair');
  const [code, setCode]   = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError]     = useState('');
  const [pairStatus, setPairStatus] = useState(null);
  const [shutdownLoading, setShutdownLoading] = useState(false);
  const [notice, setNotice] = useState('');

  /* ── Poll status when code has 6 chars ──────────── */
  useEffect(() => {
    const trimmed = code.replace(/\s/g, '');
    if (trimmed.length < 6) { setPairStatus(null); return; }

    const check = async () => {
      try {
        const res  = await fetch(`/api/v1/iot/pair/status?code=${trimmed}`);
        const json = await res.json();
        if (json.success) setPairStatus(json.data);
      } catch {}
    };
    check();
    const id = setInterval(check, 5000);
    return () => clearInterval(id);
  }, [code]);

  /* ── Submit pairing code ─────────────────────────── */
  const submitCode = useCallback(async () => {
    const trimmed = code.replace(/\s/g, '');
    if (trimmed.length < 6) { setError('Masukkan 6 karakter kode dari LCD perangkat.'); return; }
    setLoading(true);
    setError('');
    try {
      const res  = await fetch('/api/v1/iot/pair', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code: trimmed, label: 'PranaTaru HP' }),
      });
      const json = await res.json();
      if (json.success && json.data?.session_token) {
        onSessionChange({ sessionToken: json.data.session_token });
        setStep('live');
      } else {
        setError(json.error?.message || 'Kode salah atau expired. Cek kode terbaru di LCD.');
        setCode('');
      }
    } catch {
      setError('Gagal terhubung ke server. Pastikan koneksi internet aktif.');
    } finally {
      setLoading(false);
    }
  }, [code, onSessionChange]);

  /* ── Unpair ──────────────────────────────────────── */
  const unpair = useCallback(async () => {
    if (!session) return;
    try {
      await fetch('/api/v1/iot/pair', {
        method: 'DELETE',
        headers: { 'X-Session-Token': session.sessionToken },
      });
    } catch {}
    onSessionChange(null);
    setCode('');
    setStep('pair');
  }, [session, onSessionChange]);

  /* ── Unpair and safely shut down the paired Pi ───── */
  const unpairAndShutdown = useCallback(async () => {
    if (!session || shutdownLoading) return;
    setShutdownLoading(true);
    setError('');
    setNotice('');
    try {
      const res = await fetch('/api/v1/iot/shutdown', {
        method: 'POST',
        headers: { 'X-Session-Token': session.sessionToken },
      });
      const json = await res.json();
      if (!res.ok || !json.success) {
        throw new Error(json.error?.message || 'Perintah shutdown gagal dikirim.');
      }
      onSessionChange(null);
      setCode('');
      setStep('pair');
      setNotice('Pairing dibatalkan dan perintah shutdown telah dikirim ke Raspberry Pi.');
    } catch (err) {
      setError(err.message || 'Gagal membatalkan pairing dan mematikan perangkat.');
    } finally {
      setShutdownLoading(false);
    }
  }, [session, shutdownLoading, onSessionChange]);

  return (
    <div className="absolute inset-x-3 top-16 z-[2000] rounded-3xl overflow-hidden shadow-2xl"
      style={{
        background: 'linear-gradient(160deg, rgb(var(--overlay-alt-rgb) / 0.98) 0%, rgb(var(--overlay-rgb) / 0.99) 100%)',
        backdropFilter: 'blur(32px)',
        border: '1px solid rgb(var(--glass-rgb) / 0.07)',
        maxHeight: 'calc(100dvh - 8rem)',
        overflowY: 'auto',
      }}>

      {/* Header */}
      <div className="flex items-center justify-between px-5 pt-5 pb-4">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-xl flex items-center justify-center"
            style={{ background: step === 'live' ? 'rgba(16,185,129,0.15)' : 'rgba(99,102,241,0.15)' }}>
            {step === 'live'
              ? <Radio size={16} className="text-accent-fg" />
              : <Link2 size={16} className="text-info-fg" />}
          </div>
          <div>
            <p className="text-sm font-bold text-fg">
              {step === 'live' ? 'Perangkat Terhubung' : 'Hubungkan Perangkat IoT'}
            </p>
            <p className="text-[10px] text-fg-5">PranaTaru × Hardware Pi</p>
          </div>
        </div>
        <button onClick={onClose}
          aria-label="Tutup pairing IoT"
          className="w-8 h-8 rounded-xl flex items-center justify-center text-fg-5 hover:text-fg hover:bg-glass/[0.06] transition-all cursor-pointer">
          <X size={16} />
        </button>
      </div>

      <div className="px-5 pb-6 space-y-4">

        {/* ── STEP: PAIR ───────────────────────────── */}
        {step === 'pair' && (
          <>
            {notice && (
              <div className="flex items-start gap-2 px-3 py-2.5 rounded-xl bg-accent/10 border border-accent/20">
                <Power size={13} className="text-accent-fg shrink-0 mt-0.5" />
                <p className="text-[11px] text-accent-100 leading-relaxed">{notice}</p>
              </div>
            )}
            {/* Info box — tidak perlu IP */}
            <div className="flex items-start gap-3 px-4 py-3 rounded-2xl bg-indigo-500/10 border border-indigo-500/20">
              <Wifi size={14} className="text-info-fg shrink-0 mt-0.5" />
              <div>
                <p className="text-[11px] font-bold text-info-fg-soft mb-0.5">Tidak perlu IP atau port</p>
                <p className="text-[10px] text-fg-4 leading-relaxed">
                  Ketik saja kode 6 karakter yang muncul di layar LCD perangkat Pi Anda.
                  Koneksi berjalan melalui server PranaTaru.
                </p>
              </div>
            </div>

            <div className="text-center">
              <p className="text-xs text-fg-3 leading-relaxed">
                Lihat layar LCD perangkat → ketikkan kode 6 karakter.
              </p>
              {pairStatus?.expires_in != null && pairStatus.code_valid && (
                <p className="text-[10px] text-warning-fg mt-1">
                  Kode valid — expire dalam {Math.floor(pairStatus.expires_in / 60)}:{String(pairStatus.expires_in % 60).padStart(2, '0')}
                </p>
              )}
              {pairStatus && !pairStatus.code_valid && !pairStatus.paired && (
                <p className="text-[10px] text-danger-fg mt-1">Kode sudah expired. Lihat kode baru di LCD.</p>
              )}
            </div>

            <CodeInput value={code} onChange={setCode} />

            {error && (
              <div className="flex items-start gap-2 px-3 py-2.5 rounded-xl bg-red-500/10 border border-red-500/20">
                <Link2Off size={13} className="text-danger-fg shrink-0 mt-0.5" />
                <p className="text-[11px] text-danger-fg-soft leading-relaxed">{error}</p>
              </div>
            )}

            <button
              onClick={submitCode}
              disabled={loading || code.replace(/\s/g,'').length < 6}
              className="btn-primary-action w-full py-3.5 rounded-2xl font-bold text-sm flex items-center justify-center gap-2 transition-all active:scale-95 cursor-pointer disabled:opacity-50"
              style={{ background: 'linear-gradient(135deg,#10B981,#059669)', color: 'white', boxShadow: '0 4px 20px rgba(16,185,129,0.3)' }}>
              {loading ? <Loader2 size={16} className="animate-spin" /> : <ChevronRight size={16} />}
              {loading ? 'Memverifikasi...' : 'Hubungkan Perangkat'}
            </button>
          </>
        )}

        {/* ── STEP: LIVE ───────────────────────────── */}
        {step === 'live' && (
          <div className="flex flex-col items-center justify-center py-6 text-center animate-[slideUp_0.4s_ease-out]">
            <div className="w-16 h-16 rounded-full bg-[#047857]/20 flex items-center justify-center mb-4">
              <div className="w-8 h-8 bg-accent rounded-full flex items-center justify-center">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" className="text-white">
                  <polyline points="20 6 9 17 4 12"></polyline>
                </svg>
              </div>
            </div>
            
            <h3 className="text-xl font-bold text-fg mb-2">Perangkat Terhubung</h3>
            <p className="text-fg-3 text-sm mb-6 max-w-[280px]">
              Data sensor real-time tersedia di panel bawah Kompas.
            </p>
            <div className="w-full space-y-2">
              <button
                onClick={unpair}
                disabled={shutdownLoading}
                className="w-full bg-glass/[0.04] hover:bg-glass/[0.08] border border-glass/[0.10] text-fg-2 rounded-xl py-3.5 font-bold transition-colors shadow-lg active:scale-95 flex items-center justify-center gap-2 disabled:opacity-50"
              >
                <Link2Off size={18} />
                Batalkan Pairing
              </button>
              <button
                onClick={unpairAndShutdown}
                disabled={shutdownLoading}
                className="w-full bg-danger/10 hover:bg-danger/20 border border-danger/30 text-danger-fg-soft rounded-xl py-3.5 font-bold transition-colors shadow-lg active:scale-95 flex items-center justify-center gap-2 disabled:opacity-50"
              >
                {shutdownLoading ? <Loader2 size={18} className="animate-spin" /> : <Power size={18} />}
                {shutdownLoading ? 'Mengirim perintah shutdown...' : 'Batalkan Pairing & Shutdown'}
              </button>
              {error && <p className="text-[11px] text-danger-fg-soft leading-relaxed px-1">{error}</p>}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
