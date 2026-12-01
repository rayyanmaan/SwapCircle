/*
 * Studio Mono line-icon set. Inline SVG, currentColor, ~1.5 stroke, no fills
 * (except Star's filled variant). One consistent visual language — no emoji anywhere.
 * Usage: <Check className="w-4 h-4" />
 */

const base = (props) => ({
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.6,
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
  'aria-hidden': 'true',
  ...props,
});

export function Check({ className = 'w-4 h-4', ...p }) {
  return (<svg className={className} {...base(p)}><path d="M20 6L9 17l-5-5" /></svg>);
}

export function Close({ className = 'w-4 h-4', ...p }) {
  return (<svg className={className} {...base(p)}><path d="M18 6L6 18M6 6l12 12" /></svg>);
}

export function Lock({ className = 'w-4 h-4', ...p }) {
  return (<svg className={className} {...base(p)}><rect x="4.5" y="11" width="15" height="9" /><path d="M8 11V8a4 4 0 018 0v3" /></svg>);
}

export function Plus({ className = 'w-4 h-4', ...p }) {
  return (<svg className={className} {...base(p)}><path d="M12 5v14M5 12h14" /></svg>);
}

export function Heart({ className = 'w-4 h-4', ...p }) {
  return (<svg className={className} {...base(p)}><path d="M12 20s-7-4.35-7-9.5A3.5 3.5 0 0112 6a3.5 3.5 0 017 4.5C19 15.65 12 20 12 20z" /></svg>);
}

export function Camera({ className = 'w-6 h-6', ...p }) {
  return (<svg className={className} {...base(p)}><path d="M3 8h4l2-3h6l2 3h4v11H3z" /><circle cx="12" cy="13" r="3.2" /></svg>);
}

export function Star({ className = 'w-4 h-4', filled = false, ...p }) {
  return (<svg className={className} {...base({ ...p, fill: filled ? 'currentColor' : 'none' })}><path d="M12 3.5l2.6 5.3 5.9.9-4.25 4.15 1 5.85L12 17.9l-5.25 2.75 1-5.85L3.5 9.7l5.9-.9z" /></svg>);
}

export function Bell({ className = 'w-6 h-6', ...p }) {
  return (<svg className={className} {...base(p)}><path d="M18 8a6 6 0 10-12 0c0 7-3 8-3 8h18s-3-1-3-8" /><path d="M13.7 21a2 2 0 01-3.4 0" /></svg>);
}

export function Inbox({ className = 'w-6 h-6', ...p }) {
  return (<svg className={className} {...base(p)}><path d="M4 13h4l1.5 3h5L16 13h4" /><path d="M4 13l2-8h12l2 8v6H4z" /></svg>);
}

export function Swap({ className = 'w-4 h-4', ...p }) {
  return (<svg className={className} {...base(p)}><path d="M7 4L4 7l3 3" /><path d="M4 7h13a3 3 0 013 3" /><path d="M17 20l3-3-3-3" /><path d="M20 17H7a3 3 0 01-3-3" /></svg>);
}

export function Bookmark({ className = 'w-4 h-4', ...p }) {
  return (<svg className={className} {...base(p)}><path d="M6 4h12v16l-6-4-6 4z" /></svg>);
}

export function Diamond({ className = 'w-4 h-4', ...p }) {
  return (<svg className={className} {...base(p)}><path d="M6 4h12l3 5-9 11L3 9z" /><path d="M3 9h18M9 4l-3 5 6 11 6-11-3-5" /></svg>);
}

export function Garment({ className = 'w-6 h-6', ...p }) {
  return (<svg className={className} {...base(p)}><path d="M8.5 4L4 7l2 3 2-1v11h8V9l2 1 2-3-4.5-3M8.5 4a3.5 3.5 0 007 0" /></svg>);
}

export function ArrowUpRight({ className = 'w-4 h-4', ...p }) {
  return (<svg className={className} {...base(p)}><path d="M7 17L17 7M8 7h9v9" /></svg>);
}

export function ArrowDownLeft({ className = 'w-4 h-4', ...p }) {
  return (<svg className={className} {...base(p)}><path d="M17 7L7 17M16 17H7V8" /></svg>);
}

// Tier id → icon component
export function TierIcon({ tier, className = 'w-6 h-6' }) {
  const t = (tier || '').toLowerCase().trim();
  if (t === 'curator') return <Bookmark className={className} />;
  if (t === 'circle') return <Diamond className={className} />;
  return <Swap className={className} />;
}

// Small square-cornered loading spinner (never emoji / empty-circle)
export function Spinner({ className = 'w-6 h-6' }) {
  return <span className={`spinner is-round ${className}`} aria-hidden="true" />;
}
