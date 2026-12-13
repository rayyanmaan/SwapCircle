'use client';

import { useState } from 'react';

const FAQS = [
  {
    q: 'How do credits work?',
    a: 'You get 1 credit for every item you list. Each listing costs between 1 and 15 credits, set by the person who listed it. When you get an item, its credits go to the person who gave it.',
  },
  {
    q: 'What happens to my credits when I request an item?',
    a: 'They are held, not spent. The owner only gets them when you tap Got it at pickup. If the owner declines, you cancel before they approve, the swap expires, or you turn the item down at pickup, you get them back.',
  },
  {
    q: 'How does pickup work?',
    a: 'Once the owner approves, either of you suggests a time and place in chat, up to 7 days after approval, and the other accepts or suggests another. If no pickup is agreed within 3 days, the swap expires and the credits go back. My swaps shows where every swap is up to.',
  },
  {
    q: "What if the item isn't what I expected?",
    a: "Check it at pickup. If it's the wrong size, damaged, not as pictured, or something else is off, tap Doesn't match and pick a reason. You get your credits back and the item is listed again.",
  },
  {
    q: 'Does it cost anything?',
    a: 'Swapping is free on the Swapper plan, with up to 10 listings and 10 swap requests a month. Curator and Circle raise those limits and add bonus credits every month, and Circle members can also sell for cash. If you run low, you can top up with a credit pack.',
  },
  {
    q: 'Why do I have to verify my email?',
    a: 'You can log in once your email is verified. It keeps accounts real, so you know who you are meeting at pickup.',
  },
  {
    q: 'What condition should items be in?',
    a: 'Anything clean and wearable. Describe the condition honestly when you list, from like new to gently used. Buyers can turn an item down at pickup if it is not as described.',
  },
  {
    q: 'Is SwapCircle only for my campus?',
    a: 'You can browse everything, but pickup happens in person, so swaps work best with students on your own campus.',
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
        style={{ maxHeight: isOpen ? '320px' : '0', opacity: isOpen ? 1 : 0 }}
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
