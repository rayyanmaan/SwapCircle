'use client';

/**
 * SwapCircle logo — the bespoke "swoocircle" wordmark (Canva Sans), where the
 * "ap" of swap becomes two overlapping rings. Rendered from the source PNG asset
 * (trimmed, transparent) so it always matches the brand exactly.
 *
 * `className` controls the logo height (e.g. "h-7", "h-8").
 * showText=true  → wordmark + accessible "SwapCircle" text (for a11y + tests)
 * showText=false → wordmark only (no text node)
 */
export default function Logo({ className = '', showText = true }) {
  return (
    <span className="inline-flex items-center">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src="/swoocircle-logo.png"
        alt="SwapCircle"
        className={`${className || 'h-14'} w-auto`}
        draggable="false"
      />
      {showText && <span className="sr-only">SwapCircle</span>}
    </span>
  );
}
