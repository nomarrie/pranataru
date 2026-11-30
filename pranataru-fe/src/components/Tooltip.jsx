import { useState, useEffect, useRef, useCallback } from 'react';
import { createPortal } from 'react-dom';
import { Info } from 'lucide-react';

export default function Tooltip({ text, children, content }) {
  const [show, setShow] = useState(false);
  const [pos, setPos] = useState({ top: 0, left: 0 });
  const triggerRef = useRef(null);

  const calcPos = useCallback(() => {
    if (!triggerRef.current) return;
    const rect = triggerRef.current.getBoundingClientRect();
    setPos({
      top: rect.top - 8,
      left: Math.max(12, Math.min(rect.left + rect.width / 2, window.innerWidth - 140)),
    });
  }, []);

  useEffect(() => {
    if (show) {
      calcPos();
      window.addEventListener('scroll', calcPos, true);
      window.addEventListener('resize', calcPos);
      return () => {
        window.removeEventListener('scroll', calcPos, true);
        window.removeEventListener('resize', calcPos);
      };
    }
  }, [show, calcPos]);

  // Close on outside click (mobile)
  useEffect(() => {
    if (!show) return;
    function handleClick(e) {
      if (triggerRef.current && !triggerRef.current.contains(e.target)) {
        setShow(false);
      }
    }
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, [show]);

  return (
    <span
      ref={triggerRef}
      className="relative inline-flex items-center gap-1 cursor-help"
      onMouseEnter={() => setShow(true)}
      onMouseLeave={() => setShow(false)}
      onClick={() => setShow(s => !s)}
    >
      <span className="border-b border-dashed border-fg-4 hover:border-accent transition-colors">{children}</span>
      <Info size={11} className="text-fg-4 shrink-0" />

      {show && createPortal(
        <div
          className="fixed z-[99999] pointer-events-none animate-[fadeIn_0.15s_ease-out]"
          style={{ top: pos.top, left: pos.left, transform: 'translate(-50%, -100%)' }}
        >
          <div className="bg-elevated text-fg-1 text-xs p-3 rounded-xl w-max max-w-[260px] pointer-events-auto" style={{ boxShadow: 'var(--shadow-pop)' }}>
            <div className="font-bold text-accent-fg mb-1 text-[11px] normal-case tracking-normal">{text}</div>
            <div className="font-medium leading-relaxed normal-case tracking-normal">{content}</div>
            <div className="absolute -bottom-1 left-1/2 -translate-x-1/2 w-2 h-2 bg-elevated rotate-45" />
          </div>
        </div>,
        document.body
      )}
    </span>
  );
}
