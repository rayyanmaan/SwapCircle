'use client';

import { useState } from 'react';

const FAQS = [
  {
    q: 'How do credits work?',
    a: 'You earn one credit for every item you list. Spend credits to claim pieces from other students — no cash changes hands.',
  },
  {
    q: 'Does it cost anything?',
    a: 'Swapping is free. You only ever trade credits, which you earn by listing your own clothes. Optional membership tiers add extra perks.',
  },
  {
    q: 'How do I get an item after a swap?',
    a: 'Once a swap is confirmed, you arrange pickup or delivery directly with the other student — usually somewhere on campus.',
  },
  {
    q: 'What condition should items be in?',
    a: 'Anything clean and wearable. Just describe the condition honestly when you list — from like-new to gently used.',
  },
  {
    q: 'Is SwapCircle only for my campus?',
    a: 'You can browse everything, but swaps work best within your own campus community where pickup is easy.',
  },
];

function FaqItem({ item, isOpen, onToggle }) {
  return (
    <div className="border-b border-line">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={isOpen}
        className="w-full flex items-center justify-between gap-6 py-5 text-left group"
      >
        <span className="text-lg text-ink group-hover:text-accent transition-colors duration-200">
          {item.q}
        </span>
        <span
          className={`shrink-0 flex items-center justify-center w-8 h-8 rounded-full border border-line text-ink transition-transform duration-200 ${
            isOpen ? 'rotate-45 border-ink' : ''
          }`}
          aria-hidden="true"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
            <path d="M12 5v14M5 12h14" />
          </svg>
        </span>
      </button>
      <div
        className="overflow-hidden transition-all duration-300 ease-out"
        style={{ maxHeight: isOpen ? '200px' : '0', opacity: isOpen ? 1 : 0 }}
      >
        <p className="text-ink-soft leading-relaxed pb-5 pr-14 max-w-2xl">{item.a}</p>
      </div>
    </div>
  );
}

export default function FaqSection() {
  const [open, setOpen] = useState(0);

  return (
    <section id="faq" className="bg-paper py-16 md:py-24 px-4 sm:px-6 lg:px-8">
      <div className="max-w-3xl mx-auto">
        <div className="mb-10 md:mb-12">
          <span className="microlabel text-ink-faint block mb-4">FAQ</span>
          <h2 className="text-3xl md:text-4xl tracking-tight text-ink">
            Questions, answered.
          </h2>
        </div>
        <div>
          {FAQS.map((item, i) => (
            <FaqItem
              key={item.q}
              item={item}
              isOpen={open === i}
              onToggle={() => setOpen(open === i ? -1 : i)}
            />
          ))}
        </div>
      </div>
    </section>
  );
}
