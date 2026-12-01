'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import Footer from '@/components/Footer';
import ProtectedRoute from '@/components/ProtectedRoute';
import { useAuth } from '@/contexts/AuthContext';
import { membershipAPI } from '@/services/api';
import { MEMBERSHIP_TIERS, TIER_SWAPPER, TIER_CURATOR, TIER_CIRCLE } from '@/config/constants';
import UpgradeModal from '@/components/UpgradeModal';
import { TierIcon, Check, Lock, Plus, Swap, Bookmark, Diamond } from '@/components/icons';

export default function MembershipPage() {
  const router = useRouter();
  const { user, refreshUser } = useAuth();
  const [membership, setMembership] = useState(null);
  const [tiers, setTiers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [upgrading, setUpgrading] = useState(false);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);
  const [selectedTier, setSelectedTier] = useState(null);
  const [showUpgradeModal, setShowUpgradeModal] = useState(false);

  useEffect(() => {
    // Don't call the authed endpoint until we actually have a user — avoids the
    // "session expired" error flashing for guests before ProtectedRoute redirects.
    if (!user) return;

    const loadMembership = async () => {
      try {
        setLoading(true);
        setError(null);
        const data = await membershipAPI.getMine();
        setMembership(data);
        setTiers(Object.values(MEMBERSHIP_TIERS));
      } catch (err) {
        console.error('Failed to load membership:', err);
        setError('Failed to load membership information');
      } finally {
        setLoading(false);
      }
    };

    loadMembership();
  }, [user]);

  const handleUpgradeClick = (tier) => {
    setSelectedTier(tier);
    setShowUpgradeModal(true);
  };

  const handleUpgradeConfirm = async (tierId, cardData) => {
    try {
      setUpgrading(true);
      setError(null);
      setSuccess(null);
      await membershipAPI.upgrade(tierId, cardData);
      setSuccess(`Successfully upgraded to ${MEMBERSHIP_TIERS[tierId].name}!`);
      await refreshUser();
      const updated = await membershipAPI.getMine();
      setMembership(updated);
      setShowUpgradeModal(false);
    } catch (err) {
      console.error('Upgrade failed:', err);
      setError(err.message || 'Failed to upgrade membership');
    } finally {
      setUpgrading(false);
    }
  };

  const handleCancel = async () => {
    if (!confirm('Downgrade to free tier?')) return;

    try {
      setUpgrading(true);
      setError(null);
      setSuccess(null);
      await membershipAPI.cancel();
      setSuccess('Downgraded to free tier');
      await refreshUser();
      const updated = await membershipAPI.getMine();
      setMembership(updated);
    } catch (err) {
      console.error('Downgrade failed:', err);
      setError(err.message || 'Failed to downgrade membership');
    } finally {
      setUpgrading(false);
    }
  };

  const normalizeTierId = (tierId) => {
    if (!tierId) return TIER_SWAPPER;
    return tierId.toLowerCase().trim();
  };

  const getTierIcon = (tierId) => {
    const normalized = normalizeTierId(tierId);
    switch (normalized) {
      case TIER_SWAPPER:
        return <TierIcon tier={TIER_SWAPPER} className="w-7 h-7" />;
      case TIER_CURATOR:
        return <TierIcon tier={TIER_CURATOR} className="w-7 h-7" />;
      case TIER_CIRCLE:
        return <TierIcon tier={TIER_CIRCLE} className="w-7 h-7" />;
      default:
        return <TierIcon tier={TIER_SWAPPER} className="w-7 h-7" />;
    }
  };

  return (
    <ProtectedRoute>
      <main className="min-h-screen bg-paper">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12 md:py-16">
          {/* Header */}
          <div className="mb-12">
            <button
              onClick={() => router.push('/profile')}
              className="microlabel text-ink-soft hover:text-accent transition-colors duration-200 mb-6 inline-block bg-none border-none p-0 cursor-pointer"
            >
              ← Back to Profile
            </button>
            <h1 className="text-4xl md:text-5xl tracking-tight mb-3">Membership Tiers</h1>
            <p className="text-ink-soft text-lg">
              Choose the tier that works best for you
            </p>
          </div>

          {/* Current Credits */}
          {membership && (
            <div className="bg-surface rounded-[20px] p-8 mb-12 border border-line">
              <div className="flex justify-between items-center flex-wrap gap-6">
                <div>
                  <p className="microlabel text-ink-faint mb-2">Current Credits</p>
                  <p className="font-display text-5xl tracking-tight text-ink">{Math.floor(membership.credits)}</p>
                </div>
                <div>
                  <p className="microlabel text-ink-faint mb-2">Current Tier</p>
                  <div className="flex items-center gap-2">
                    <span className="text-ink" aria-hidden="true">{getTierIcon(membership.membership_tier)}</span>
                    <p className="font-display text-2xl tracking-tight text-ink">
                      {MEMBERSHIP_TIERS[normalizeTierId(membership.membership_tier)]?.name || MEMBERSHIP_TIERS[TIER_SWAPPER].name}
                    </p>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Messages */}
          {error && (
            <div className="mb-6 p-4 bg-err-wash border border-err/30 rounded-2xl text-err">
              {error}
            </div>
          )}
          {success && (
            <div className="mb-6 p-4 bg-ok-wash border border-ok/30 rounded-2xl text-ok">
              {success}
            </div>
          )}

          {/* Tier Cards */}
          {loading ? (
            <div className="text-center py-12">
              <div className="w-8 h-8 is-round rounded-full border-2 border-line border-t-ink animate-spin mx-auto mb-4" aria-hidden="true"></div>
              <p className="text-ink-soft">Loading membership tiers...</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              {tiers.map((tier) => {
                const isCurrentTier = normalizeTierId(membership?.membership_tier) === tier.id;
                const isFree = tier.id === TIER_SWAPPER;
                const isFeatured = tier.id === TIER_CURATOR;

                return (
                  <div
                    key={tier.id}
                    className={`relative bg-surface rounded-[20px] p-8 transition-colors duration-200 flex flex-col ${
                      isFeatured
                        ? 'border-2 border-accent'
                        : isCurrentTier
                        ? 'border border-ink'
                        : 'border border-line hover:border-ink'
                    }`}
                  >
                    {isFeatured && (
                      <span className="microlabel absolute -top-3 left-8 bg-accent text-white px-3 py-1 rounded-full">
                        Most popular
                      </span>
                    )}

                    {/* Tier Header */}
                    <div className="mb-6">
                      <div className="mb-3 text-ink" aria-hidden="true">{getTierIcon(tier.id)}</div>
                      <h3 className="text-2xl tracking-tight mb-3">{tier.name}</h3>
                      <div className="flex items-baseline gap-2">
                        <span className="font-display text-5xl tracking-tight text-ink">
                          ${tier.price_usd.toFixed(2)}
                        </span>
                        {!isFree && <span className="microlabel text-ink-faint">/month</span>}
                        {isFree && <span className="microlabel text-ink-faint">forever</span>}
                      </div>
                    </div>

                    {/* Features */}
                    <div className="mb-8 flex-1 divide-y divide-line border-t border-line">
                      <div className="flex items-start gap-3 py-3">
                        <span className="text-ink mt-0.5" aria-hidden="true"><Check className="w-4 h-4" /></span>
                        <div>
                          <p className="font-medium text-ink">
                            {tier.listing_cap ? tier.listing_cap : 'Unlimited'} listings
                          </p>
                          <p className="microlabel text-ink-faint mt-1">items you can list</p>
                        </div>
                      </div>

                      <div className="flex items-start gap-3 py-3">
                        <span className="text-ink mt-0.5" aria-hidden="true"><Check className="w-4 h-4" /></span>
                        <div>
                          <p className="font-medium text-ink">
                            {tier.monthly_swap_request_cap ? tier.monthly_swap_request_cap : 'Unlimited'} swaps
                          </p>
                          <p className="microlabel text-ink-faint mt-1">swap requests per month</p>
                        </div>
                      </div>

                      <div className="flex items-start gap-3 py-3">
                        <span className="text-ink mt-0.5" aria-hidden="true"><Check className="w-4 h-4" /></span>
                        <div>
                          <p className="font-medium text-ink">
                            +{tier.monthly_bonus_credits} bonus credits
                          </p>
                          <p className="microlabel text-ink-faint mt-1">every month</p>
                        </div>
                      </div>

                      {tier.id !== TIER_SWAPPER && (
                        <div className="flex items-start gap-3 py-3">
                          {tier.id === TIER_CIRCLE ? (
                            <>
                              <span className="text-ink mt-0.5" aria-hidden="true"><Check className="w-4 h-4" /></span>
                              <div>
                                <p className="font-medium text-ink">List for money</p>
                                <p className="microlabel text-ink-faint mt-1">sell items for cash</p>
                              </div>
                            </>
                          ) : (
                            <>
                              <span className="text-ink-faint mt-0.5" aria-hidden="true"><Lock className="w-4 h-4" /></span>
                              <div>
                                <p className="font-medium text-ink-faint">List for money</p>
                                <p className="microlabel text-ink-faint mt-1">unlock on Circle tier</p>
                              </div>
                            </>
                          )}
                        </div>
                      )}

                      {isFree && (
                        <div className="py-3">
                          <div className="flex items-start gap-3 p-4 bg-accent-wash rounded-2xl">
                            <span className="text-accent-deep mt-0.5" aria-hidden="true"><Plus className="w-4 h-4" /></span>
                            <div>
                              <p className="font-medium text-accent-deep">Upgrade to unlock more</p>
                              <p className="text-xs text-accent-deep/80 mt-1">Get unlimited listings, more credits, and cash sales</p>
                            </div>
                          </div>
                        </div>
                      )}
                    </div>

                    {/* Action Button */}
                    <div className="mt-auto pt-6 border-t border-line space-y-3">
                      {isCurrentTier ? (
                        <div className="py-3 px-4 bg-accent-wash rounded-full text-center">
                          <p className="microlabel text-accent-deep">Current tier</p>
                        </div>
                      ) : isFree ? (
                        <button
                          onClick={() => handleCancel()}
                          disabled={upgrading || membership?.membership_tier === TIER_SWAPPER}
                          className="w-full btn-secondary disabled:opacity-50 disabled:cursor-not-allowed"
                        >
                          Already on free tier
                        </button>
                      ) : (
                        <button
                          onClick={() => handleUpgradeClick(tier)}
                          disabled={upgrading}
                          className={`w-full ${isFeatured ? 'btn-accent' : 'btn-primary'} disabled:opacity-50 disabled:cursor-not-allowed`}
                        >
                          {upgrading ? 'Processing...' : `Upgrade to ${tier.name}`}
                        </button>
                      )}

                      {!isFree && isCurrentTier && (
                        <button
                          onClick={handleCancel}
                          disabled={upgrading}
                          className="w-full btn-secondary disabled:opacity-50 disabled:cursor-not-allowed"
                        >
                          Downgrade to Free
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* FAQ Section */}
          <div className="mt-16 md:mt-24 grid grid-cols-1 md:grid-cols-2 gap-8">
            <div className="bg-surface rounded-[20px] p-8 border border-line">
              <h3 className="text-xl tracking-tight mb-4">How credits work</h3>
              <ul className="divide-y divide-line text-ink-soft text-sm">
                <li className="flex gap-3 py-3">
                  <span className="text-ink" aria-hidden="true">•</span>
                  <span><strong className="text-ink font-medium">Get 1 credit</strong> when you list an item</span>
                </li>
                <li className="flex gap-3 py-3">
                  <span className="text-ink" aria-hidden="true">•</span>
                  <span><strong className="text-ink font-medium">Get 1 credit</strong> when a swap completes</span>
                </li>
                <li className="flex gap-3 py-3">
                  <span className="text-ink" aria-hidden="true">•</span>
                  <span><strong className="text-ink font-medium">Spend credits</strong> to claim items from others</span>
                </li>
                <li className="flex gap-3 py-3">
                  <span className="text-ink" aria-hidden="true">•</span>
                  <span><strong className="text-ink font-medium">Monthly bonus</strong> from your tier</span>
                </li>
              </ul>
            </div>

            <div className="bg-surface rounded-[20px] p-8 border border-line">
              <h3 className="text-xl tracking-tight mb-4">Tier benefits</h3>
              <ul className="divide-y divide-line text-ink-soft text-sm">
                <li className="flex gap-3 py-3">
                  <span aria-hidden="true"><Swap className="w-4 h-4" /></span>
                  <span><strong className="text-ink font-medium">Swapper:</strong> Great for getting started</span>
                </li>
                <li className="flex gap-3 py-3">
                  <span aria-hidden="true"><Bookmark className="w-4 h-4" /></span>
                  <span><strong className="text-ink font-medium">Curator:</strong> More listings + monthly bonus</span>
                </li>
                <li className="flex gap-3 py-3">
                  <span aria-hidden="true"><Diamond className="w-4 h-4" /></span>
                  <span><strong className="text-ink font-medium">Circle:</strong> Unlimited listings + sell for cash</span>
                </li>
              </ul>
            </div>
          </div>
        </div>

        <Footer />
      </main>

      {/* Upgrade Modal */}
      {showUpgradeModal && selectedTier && (
        <UpgradeModal
          tier={selectedTier}
          currentTier={membership?.membership_tier}
          onClose={() => setShowUpgradeModal(false)}
          onConfirm={handleUpgradeConfirm}
          isLoading={upgrading}
        />
      )}
    </ProtectedRoute>
  );
}
