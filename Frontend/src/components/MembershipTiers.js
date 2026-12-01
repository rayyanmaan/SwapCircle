'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/contexts/AuthContext';
import AuthModal from './AuthModal';
import { MEMBERSHIP_TIERS, TIER_SWAPPER, TIER_CURATOR, TIER_CIRCLE } from '@/config/constants';
import { TierIcon, Check, Lock } from '@/components/icons';

export default function MembershipTiers() {
  const router = useRouter();
  const { isAuthenticated } = useAuth();
  const [showAuth, setShowAuth] = useState(false);
  const tiers = Object.values(MEMBERSHIP_TIERS);

  const handleCta = () => {
    if (isAuthenticated) router.push('/membership');
    else setShowAuth(true);
  };

  const featuresFor = (tier) => [
    { label: `${tier.listing_cap || 'Unlimited'} listings`, sub: 'per account', on: true },
    { label: `${tier.monthly_swap_request_cap || 'Unlimited'} swaps`, sub: 'per month', on: true },
    { label: `+${tier.monthly_bonus_credits} bonus credits`, sub: 'every month', on: true },
    {
      label: 'List for money',
      sub: tier.id === TIER_CIRCLE ? 'sell items for cash' : 'Circle tier only',
      on: tier.id === TIER_CIRCLE,
    },
  ];

  return (
    <section id="membership" className="bg-[#F6F5F0] py-20 md:py-28 px-4 sm:px-6 lg:px-8">
      <div className="max-w-6xl mx-auto">
        <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-4 mb-12 md:mb-16">
          <div className="max-w-xl">
            <span className="microlabel text-ink-faint block mb-4">Membership</span>
            <h2 className="text-3xl md:text-5xl tracking-tight text-ink">Pick your plan.</h2>
          </div>
          <p className="text-ink-soft md:text-right md:max-w-xs">
            Start free. Upgrade any time for more listings, monthly bonus credits, and cash sales.
          </p>
        </div>

        {/* Hairline-joined grid of tiers */}
        <div className="grid grid-cols-1 md:grid-cols-3 border border-line bg-line gap-px">
          {tiers.map((tier, idx) => {
            const isFree = tier.id === TIER_SWAPPER;
            const isFeatured = tier.id === TIER_CURATOR;
            const feats = featuresFor(tier);

            // colour helpers for the inverted (featured) card
            const faint = isFeatured ? 'text-paper/55' : 'text-ink-faint';
            const soft = isFeatured ? 'text-paper/80' : 'text-ink-soft';
            const line = isFeatured ? 'border-paper/20' : 'border-line';

            return (
              <div
                key={tier.id}
                className={`relative flex flex-col p-8 md:p-9 ${
                  isFeatured ? 'bg-ink text-paper' : 'bg-surface text-ink'
                }`}
              >
                {/* index + tier icon */}
                <div className="flex items-center justify-between mb-8">
                  <span className={`font-mono text-[11px] uppercase tracking-[0.2em] ${faint}`}>
                    {String(idx + 1).padStart(2, '0')}
                    {isFeatured && <span className="ml-3 text-paper">Most popular</span>}
                  </span>
                  <TierIcon tier={tier.id} className="w-5 h-5" />
                </div>

                {/* name + price */}
                <h3 className={`font-display text-2xl mb-2 ${isFeatured ? 'text-paper' : 'text-ink'}`}>
                  {tier.name}
                </h3>
                <div className="flex items-baseline gap-2 mb-8">
                  <span className="font-display text-5xl tracking-tight">
                    {tier.price_usd === 0 ? '$0' : `$${tier.price_usd.toFixed(2)}`}
                  </span>
                  <span className={`font-mono text-[11px] uppercase tracking-wider ${faint}`}>
                    {isFree ? 'forever' : '/month'}
                  </span>
                </div>

                {/* features */}
                <ul className={`flex-1 border-t ${line}`}>
                  {feats.map((f) => (
                    <li key={f.label} className={`flex items-center gap-3 py-3.5 border-b ${line}`}>
                      {f.on ? (
                        <Check className={`w-4 h-4 shrink-0 ${isFeatured ? 'text-paper' : 'text-ink'}`} />
                      ) : (
                        <Lock className={`w-4 h-4 shrink-0 ${faint}`} />
                      )}
                      <span className={`text-sm ${f.on ? (isFeatured ? 'text-paper' : 'text-ink') : faint}`}>
                        {f.label}
                      </span>
                      <span className={`ml-auto font-mono text-[10px] uppercase tracking-wider ${faint}`}>
                        {f.sub}
                      </span>
                    </li>
                  ))}
                </ul>

                {/* CTA */}
                <button
                  onClick={handleCta}
                  className={`w-full mt-8 inline-flex items-center justify-center min-h-11 px-6 font-mono text-xs uppercase tracking-[0.1em] transition-colors duration-150 ${
                    isFeatured
                      ? 'bg-paper text-ink hover:bg-white'
                      : isFree
                      ? 'border border-ink text-ink hover:bg-ink hover:text-paper'
                      : 'bg-ink text-paper border border-ink hover:bg-accent-deep'
                  }`}
                >
                  {isFree ? 'Get started free' : `Choose ${tier.name}`}
                </button>
              </div>
            );
          })}
        </div>
      </div>

      <AuthModal isOpen={showAuth} onClose={() => setShowAuth(false)} mode="signup" />
    </section>
  );
}
