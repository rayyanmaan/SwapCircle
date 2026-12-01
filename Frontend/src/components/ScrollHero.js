'use client';

import { useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/contexts/AuthContext';
import AuthModal from './AuthModal';

/*
 * Scroll-choreographed hero. Through a pinned stage:
 *   1. you land zoomed INTO the rotating rack (garments up close)
 *   2. scrolling zooms it out, centred and spinning
 *   3. the sentence rolls in — curved, hugging the rod's rim, in Fraunces italic —
 *      rotating into place along with the rack. "swap" stays black with a fun coral
 *      highlight swept along the curve beneath it.
 * One rAF loop drives scroll progress, the spin, and the text roll-in.
 */

const SENTENCE = 'the best way to swap clothes on campus';
const SWAP_START = 16; // "…to |swap| clothes…"
const SWAP_LEN = 4;
const FUN = '#FF6F5E'; // playful coral highlight

const N = 11;                 // cards on the rack
const RX = 232, RY = 58;      // rod radii
const CARD_W = 96;
const STRING = 22;

// text arc — the UPPER rim of an ellipse just outside the rod (sweep 1 = domes up)
const ARX = 240, ARY = 66;
const ARC_D = `M ${-ARX} 0 A ${ARX} ${ARY} 0 0 1 ${ARX} 0`;
const SVG_W = ARX * 2 + 240;
const SVG_H = ARY * 2 + 300;

const lerp = (a, b, t) => a + (b - a) * t;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const easeOut = (t) => 1 - Math.pow(1 - t, 3);
const easeInOut = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

export default function ScrollHero({ items = [] }) {
  const router = useRouter();
  const { isAuthenticated } = useAuth();
  const [showAuth, setShowAuth] = useState(false);
  const [mounted, setMounted] = useState(false);
  const [hlDash, setHlDash] = useState(null); // stroke-dasharray for the swap highlight

  const sectionRef = useRef(null);
  const rackRef = useRef(null);
  const textGroupRef = useRef(null);
  const textRef = useRef(null);
  const pathRef = useRef(null);
  const ctaRef = useRef(null);
  const cardRefs = useRef([]);
  const angle = useRef(0);
  const vel = useRef(0.003);
  const hover = useRef(false);
  const pointerRel = useRef(0);
  const reduce = useRef(false);

  const slots = Array.from({ length: N }, (_, i) => items[i] || null);

  const handleListItem = () => {
    if (!isAuthenticated) setShowAuth(true);
    else router.push('/upload');
  };

  useEffect(() => {
    reduce.current = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
    setMounted(true);
  }, []);

  // Measure where "swap" sits along the path → draw the coral highlight only there
  useEffect(() => {
    if (!mounted) return;
    let cancelled = false;
    const measure = () => {
      const textEl = textRef.current;
      const pathEl = pathRef.current;
      if (!textEl || !pathEl || cancelled) return;
      try {
        const pathLen = pathEl.getTotalLength();
        const total = textEl.getComputedTextLength();
        const pre = textEl.getSubStringLength(0, SWAP_START);
        const swapLen = textEl.getSubStringLength(SWAP_START, SWAP_LEN);
        const startAlong = pathLen / 2 - total / 2 + pre;
        setHlDash(`0 ${startAlong.toFixed(1)} ${swapLen.toFixed(1)} ${pathLen.toFixed(1)}`);
      } catch {
        /* getSubStringLength unsupported — skip highlight */
      }
    };
    (document.fonts?.ready || Promise.resolve()).then(() => { if (!cancelled) measure(); });
    const t = setTimeout(measure, 400);
    window.addEventListener('resize', measure);
    return () => { cancelled = true; clearTimeout(t); window.removeEventListener('resize', measure); };
  }, [mounted]);

  useEffect(() => {
    if (!mounted) return;
    let raf;
    const tick = () => {
      let p = reduce.current ? 1 : 0;
      const sec = sectionRef.current;
      if (sec && !reduce.current) {
        const rect = sec.getBoundingClientRect();
        const scrollable = rect.height - window.innerHeight;
        p = clamp(-rect.top / Math.max(1, scrollable), 0, 1);
      }

      // rack zoom-out (land zoomed in → settle centred)
      const zoomP = easeInOut(clamp(p / 0.5, 0, 1));
      const zoom = lerp(2.9, 1, zoomP);
      const yLift = lerp(30, 0, zoomP);
      if (rackRef.current) {
        rackRef.current.style.transform = `translate(-50%, -50%) translateY(${yLift}px) scale(${zoom})`;
      }

      // continuous spin (hover-accelerated once settled)
      let target = 0.003;
      if (!reduce.current && p > 0.5 && hover.current) target = pointerRel.current * 0.055;
      vel.current += (target - vel.current) * 0.08;
      angle.current += vel.current;
      const a = angle.current;
      for (let i = 0; i < N; i++) {
        const el = cardRefs.current[i];
        if (!el) continue;
        const phi = a + (i * Math.PI * 2) / N;
        const depth = Math.cos(phi);
        const t = (depth + 1) / 2;
        el.style.transform = `translate(-50%, 0) translate(${(RX * Math.sin(phi)).toFixed(1)}px, ${(RY * depth).toFixed(1)}px) scale(${(0.42 + 0.66 * t).toFixed(3)})`;
        el.style.opacity = (0.14 + 0.86 * t).toFixed(3);
        el.style.zIndex = String(Math.round(t * 100));
        el.style.filter = t < 0.5 ? `blur(${((0.5 - t) * 2).toFixed(2)}px)` : 'none';
      }

      // curved text rolls into place along the rim, as one piece
      if (textGroupRef.current) {
        const wp = easeOut(clamp((p - 0.5) / 0.4, 0, 1));
        const roll = lerp(16, 0, wp);       // rotate into place, echoing the spin
        textGroupRef.current.style.transform = `rotate(${roll.toFixed(2)}deg)`;
        textGroupRef.current.style.opacity = wp.toFixed(3);
      }

      if (ctaRef.current) {
        ctaRef.current.style.opacity = easeOut(clamp((p - 0.8) / 0.16, 0, 1)).toFixed(3);
      }

      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [mounted]);

  const onMove = (e) => {
    const r = sectionRef.current?.getBoundingClientRect();
    if (!r) return;
    pointerRel.current = clamp((e.clientX - (r.left + r.width / 2)) / (r.width / 2), -1, 1);
  };

  return (
    <>
      {/* ---------- desktop: pinned scroll stage ---------- */}
      <section ref={sectionRef} className="relative hidden md:block" style={{ height: '320vh' }}>
        <div
          className="sticky top-0 h-screen overflow-hidden"
          onPointerMove={onMove}
          onPointerEnter={() => (hover.current = true)}
          onPointerLeave={() => { hover.current = false; pointerRel.current = 0; }}
          style={{ cursor: 'ew-resize' }}
        >
          {/* rack group (zoom/spin) */}
          <div
            ref={rackRef}
            className="absolute"
            style={{ left: '50%', top: '46%', transform: 'translate(-50%, -50%) translateY(30px) scale(2.9)', willChange: 'transform' }}
          >
            <svg
              width={RX * 2 + 40}
              height={RY * 2 + 40}
              viewBox={`${-RX - 20} ${-RY - 20} ${RX * 2 + 40} ${RY * 2 + 40}`}
              className="absolute"
              style={{ left: -RX - 20, top: -RY - 20, overflow: 'visible' }}
              fill="none"
              aria-hidden="true"
            >
              <ellipse cx="0" cy="0" rx={RX} ry={RY} style={{ stroke: 'var(--color-ink)' }} strokeWidth="1.4" />
            </svg>

            {mounted && slots.map((item, i) => {
              const hasImg = item?.image && item.image !== '/api/placeholder/300';
              return (
                <div
                  key={i}
                  ref={(el) => (cardRefs.current[i] = el)}
                  className="absolute left-0 top-0"
                  style={{ width: CARD_W, transformOrigin: 'top center', willChange: 'transform, opacity' }}
                >
                  <div className="mx-auto" style={{ width: 1, height: STRING, background: 'var(--color-ink)' }} />
                  <div className="border border-ink bg-surface overflow-hidden">
                    <div className="bg-paper overflow-hidden" style={{ aspectRatio: '3 / 4' }}>
                      {hasImg ? (
                        <img src={item.image} alt="" className="h-full w-full object-cover" draggable="false"
                          onError={(e) => { e.currentTarget.style.visibility = 'hidden'; }} />
                      ) : (
                        <div className="flex h-full w-full items-center justify-center" style={{ background: 'linear-gradient(150deg,#F3F2ED,#FFFFFF)' }}>
                          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" style={{ stroke: 'var(--color-ink-faint)' }} strokeWidth="1.3" aria-hidden="true">
                            <path d="M8 4 L4 7 v13 h16 V7 L16 4 M8 4 c0 2 1.6 3 4 3 s4 -1 4 -3" strokeLinecap="round" strokeLinejoin="round" />
                          </svg>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* curved sentence hugging the rim */}
          <svg
            className="absolute"
            width={SVG_W}
            height={SVG_H}
            viewBox={`${-SVG_W / 2} ${-SVG_H / 2} ${SVG_W} ${SVG_H}`}
            style={{ left: '50%', top: '46%', transform: 'translate(-50%, -50%)', overflow: 'visible', zIndex: 40 }}
            aria-hidden="true"
          >
            <defs>
              <path id="hero-arc" ref={pathRef} d={ARC_D} fill="none" />
            </defs>
            <g ref={textGroupRef} style={{ opacity: 0, willChange: 'transform, opacity' }}>
              {/* coral highlight swept under "swap" */}
              {hlDash && (
                <use
                  href="#hero-arc"
                  transform="translate(0,-7)"
                  stroke={FUN}
                  strokeWidth="22"
                  strokeLinecap="butt"
                  fill="none"
                  strokeDasharray={hlDash}
                  style={{ opacity: 0.85 }}
                />
              )}
              <text
                ref={textRef}
                textAnchor="middle"
                style={{
                  fontFamily: 'var(--font-fraunces)',
                  fontStyle: 'italic',
                  fontSize: '23px',
                  fill: 'var(--color-ink)',
                  letterSpacing: '0.01em',
                }}
              >
                <textPath href="#hero-arc" startOffset="50%">{SENTENCE}</textPath>
              </text>
            </g>
          </svg>
          <h1 className="sr-only">The best way to swap clothes on campus</h1>

          {/* CTAs */}
          <div ref={ctaRef} className="absolute left-1/2 -translate-x-1/2 bottom-24 z-30 flex gap-4" style={{ opacity: 0 }}>
            <a href="/browse" className="btn-primary">Swap now</a>
            <button onClick={handleListItem} className="btn-secondary">List an item</button>
          </div>

          <span className="microlabel text-ink-faint absolute left-1/2 -translate-x-1/2 bottom-8 z-30 animate-float-slow">Scroll</span>
        </div>
      </section>

      {/* ---------- mobile: simple static hero ---------- */}
      <section className="md:hidden bg-paper px-4 py-16 text-center">
        <h1 className="text-4xl tracking-tight text-ink mb-5">
          The best way to{' '}
          <span style={{ fontFamily: 'var(--font-fraunces)', fontStyle: 'italic', textTransform: 'none', background: FUN, padding: '0 0.15em' }}>swap</span>{' '}
          clothes on campus.
        </h1>
        <p className="text-ink-soft mb-8">Exchange your wardrobe with other students. No money, just credits.</p>
        <div className="flex flex-col gap-3">
          <a href="/browse" className="btn-primary">Swap now</a>
          <button onClick={handleListItem} className="btn-secondary">List an item</button>
        </div>
      </section>

      <AuthModal isOpen={showAuth} onClose={() => setShowAuth(false)} mode="signup" />
    </>
  );
}
