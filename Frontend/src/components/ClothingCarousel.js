'use client';

import { useEffect, useRef, useState } from 'react';

/*
 * A floating circular clothing rod. Sharp rectangular item cards hang on thin
 * strings from an elliptical rod and revolve in 3D. No arrows, no base, no hangers:
 * hover left/right of centre to spin the rack (faster toward the edges); drag on touch.
 * Front cards large + crisp, far cards small + faded — continuous, dynamic motion.
 */

const W = 460;
const H = 430;
const CX = W / 2;
const ROD_CY = 128;
const RX = 200;
const RY = 50;
const CARD_W = 104;
const STRING = 26;

const IDLE_VEL = 0.0022;   // slow drift when not interacting
const MAX_VEL = 0.06;      // top hover spin speed

export default function ClothingCarousel({ items = [] }) {
  const N = 11;
  // Real items fill the front of the rack; the rest are clean placeholders (no repeats)
  const slots = Array.from({ length: N }, (_, i) => items[i] || null);

  const [mounted, setMounted] = useState(false);
  const wrapRef = useRef(null);
  const cardRefs = useRef([]);
  const angle = useRef(0);
  const vel = useRef(IDLE_VEL);
  const hover = useRef(false);
  const pointerRel = useRef(0);   // -1 (left) .. 1 (right)
  const drag = useRef(null);
  const reduce = useRef(false);

  useEffect(() => {
    reduce.current = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!mounted) return;
    let raf;
    const tick = () => {
      // target velocity
      let target = IDLE_VEL;
      if (!reduce.current) {
        if (drag.current) {
          target = 0; // dragging drives angle directly
        } else if (hover.current) {
          target = pointerRel.current * MAX_VEL;
        }
      }
      vel.current += (target - vel.current) * 0.08; // ease
      if (!drag.current) angle.current += vel.current;

      const a = angle.current;
      for (let i = 0; i < N; i++) {
        const el = cardRefs.current[i];
        if (!el) continue;
        const phi = a + (i * Math.PI * 2) / N;
        const depth = Math.cos(phi);          // 1 front .. -1 back
        const t = (depth + 1) / 2;
        const x = CX + RX * Math.sin(phi);
        const y = ROD_CY + RY * depth;
        const scale = 0.46 + 0.66 * t;
        el.style.transform = `translate(-50%, 0) translate(${x}px, ${y}px) scale(${scale})`;
        el.style.opacity = (0.16 + 0.84 * t).toFixed(3);
        el.style.zIndex = String(Math.round(t * 100));
        el.style.filter = t < 0.5 ? `blur(${((0.5 - t) * 2.2).toFixed(2)}px)` : 'none';
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [mounted]);

  const rectX = (clientX) => {
    const r = wrapRef.current?.getBoundingClientRect();
    if (!r) return 0;
    return (clientX - (r.left + r.width / 2)) / (r.width / 2); // -1..1
  };

  const onMove = (e) => {
    if (drag.current) {
      const dx = e.clientX - drag.current.x;
      angle.current = drag.current.a - dx * 0.011;
    } else {
      pointerRel.current = Math.max(-1, Math.min(1, rectX(e.clientX)));
    }
  };
  const onEnter = () => (hover.current = true);
  const onLeave = () => { hover.current = false; pointerRel.current = 0; };
  const onDown = (e) => {
    drag.current = { x: e.clientX, a: angle.current };
    e.currentTarget.setPointerCapture?.(e.pointerId);
  };
  const onUp = () => { drag.current = null; };

  return (
    <div
      ref={wrapRef}
      className="relative mx-auto select-none"
      style={{ width: W, height: H, maxWidth: '100%', cursor: 'ew-resize' }}
      onPointerMove={onMove}
      onPointerEnter={onEnter}
      onPointerLeave={onLeave}
      onPointerDown={onDown}
      onPointerUp={onUp}
      onPointerCancel={onUp}
    >
      {/* the floating rod */}
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="absolute inset-0 h-full w-full"
        style={{ zIndex: 1, overflow: 'visible' }}
        aria-hidden="true"
        fill="none"
      >
        <ellipse cx={CX} cy={ROD_CY} rx={RX} ry={RY} style={{ stroke: 'var(--color-ink)' }} strokeWidth="1.5" />
      </svg>

      {/* strung cards */}
      {mounted &&
        slots.map((item, i) => {
          const hasImg = item?.image && item.image !== '/api/placeholder/300';
          return (
            <div
              key={i}
              ref={(el) => (cardRefs.current[i] = el)}
              className="absolute left-0 top-0"
              style={{ width: CARD_W, transformOrigin: 'top center', willChange: 'transform, opacity' }}
            >
              {/* string */}
              <div className="mx-auto" style={{ width: 1, height: STRING, background: 'var(--color-ink)' }} />
              {/* sharp rectangular card */}
              <div className="border border-ink bg-surface overflow-hidden">
                <div className="bg-paper overflow-hidden" style={{ aspectRatio: '3 / 4' }}>
                  {hasImg ? (
                    <img
                      src={item.image}
                      alt=""
                      className="h-full w-full object-cover"
                      draggable="false"
                      onError={(e) => { e.currentTarget.style.visibility = 'hidden'; }}
                    />
                  ) : (
                    <div
                      className="flex h-full w-full items-center justify-center"
                      style={{ background: 'linear-gradient(150deg,#F0EFEA,#FFFFFF)' }}
                    >
                      <svg width="30" height="30" viewBox="0 0 24 24" fill="none" style={{ stroke: 'var(--color-ink-faint)' }} strokeWidth="1.3" aria-hidden="true">
                        <path d="M8 4 L4 7 v13 h16 V7 L16 4 M8 4 c0 2 1.6 3 4 3 s4 -1 4 -3" strokeLinecap="round" strokeLinejoin="round" />
                      </svg>
                    </div>
                  )}
                </div>
                <div className="px-2 py-1.5 border-t border-line">
                  <span className="block truncate text-[10px] font-mono uppercase tracking-wider text-ink-soft">
                    {item?.title || 'Item'}
                  </span>
                </div>
              </div>
            </div>
          );
        })}
    </div>
  );
}
