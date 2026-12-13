'use client';

import { useState, useEffect, useMemo, Suspense } from 'react';
import { useSearchParams } from 'next/navigation';
import Link from 'next/link';
import ScrollHero from '@/components/ScrollHero';
import ListingsGrid from '@/components/ListingsGrid';
import ValueProposition from '@/components/ValueProposition';
import MembershipTiers from '@/components/MembershipTiers';
import FaqSection from '@/components/FaqSection';
import Footer from '@/components/Footer';
import { itemsAPI } from '@/services/api';
import { getImageUrl } from '@/utils/itemParser';
import { toListingCardData } from '@/utils/itemTransforms';
import { useAuth } from '@/contexts/AuthContext';
import { Garment, Spinner } from '@/components/icons';

function HomeContent() {
  const { user, isAuthenticated } = useAuth();
  const searchParams = useSearchParams();
  const isFirstVisit = searchParams?.get('welcome') === '1';
  const [featuredListings, setFeaturedListings] = useState([]);
  const [swapHistory, setSwapHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [swapLoading, setSwapLoading] = useState(false);
  const [error, setError] = useState(null);

  // Fetch featured items — the most recent available listings from the community
  useEffect(() => {
    const fetchFeaturedItems = async () => {
      try {
        setLoading(true);
        setError(null);
        const data = await itemsAPI.getItems();
        const availableItems = Array.isArray(data)
          ? data.filter((item) => item.status === 'available')
          : [];

        const transformed = availableItems
          .map((item) => {
            const base = toListingCardData(item);
            if (!base) return null;
            const isOwner = Boolean(user && item.owner_id && user.id === item.owner_id);
            return { ...base, isOwner };
          })
          .filter(Boolean)
          .filter((item) => !item.isOwner);

        setFeaturedListings(transformed);
      } catch (err) {
        console.error('Error fetching featured items:', err);
        setError(err.message || 'Failed to load featured items');
        setFeaturedListings([]);
      } finally {
        setLoading(false);
      }
    };

    fetchFeaturedItems();
  }, [user]);

  // Fetch swap history for logged-in users
  useEffect(() => {
    if (!isAuthenticated) return;

    const fetchSwapHistory = async () => {
      try {
        setSwapLoading(true);
        const swaps = await itemsAPI.getSwapHistory();
        // Declined and expired swaps never moved an item or paid credits
        setSwapHistory((swaps || []).filter((swap) => swap.status === 'completed'));
      } catch (err) {
        console.error('Error fetching swap history:', err);
        setSwapHistory([]);
      } finally {
        setSwapLoading(false);
      }
    };

    fetchSwapHistory();
  }, [isAuthenticated]);

  return (
    <main className="min-h-screen bg-paper">

      {isAuthenticated ? (
        // LOGGED-IN VIEW
        <>
          {/* Welcome Section */}
          <section className="bg-paper border-b border-line py-12 md:py-16 px-4 sm:px-6 lg:px-8">
            <div className="max-w-7xl mx-auto">
              <div className="flex flex-col md:flex-row md:items-center md:justify-between md:gap-12">
                <div className="mb-6 md:mb-0">
                  <h1 className="text-4xl md:text-5xl tracking-tight text-ink mb-3">
                    {isFirstVisit ? 'Welcome' : 'Welcome back'}, {user?.full_name || user?.username || 'there'}!
                  </h1>
                  <p className="text-ink-soft text-lg">
                    Ready to swap? Start exploring or list more items to earn credits.
                  </p>
                </div>
                <div className="bg-surface border border-line rounded-[20px] p-6 md:min-w-[260px]">
                  <p className="microlabel text-ink-faint mb-2">Your Credits</p>
                  <p className="font-display text-5xl text-ink mb-4">
                    {user?.credits || 0}
                  </p>
                  <Link
                    href="/upload"
                    className="btn-primary w-full text-center block"
                  >
                    List Item to Earn More
                  </Link>
                </div>
              </div>
            </div>
          </section>

          {/* Swap History Section */}
          <section className="py-16 md:py-24 px-4 sm:px-6 lg:px-8">
            <div className="max-w-7xl mx-auto">
              <h2 className="text-3xl md:text-4xl tracking-tight text-ink mb-2">
                Your Swap History
              </h2>
              <p className="text-ink-soft mb-8">
                Here are your completed swaps
              </p>

              {swapLoading ? (
                <div className="text-center py-12">
                  <Spinner className="w-8 h-8 mx-auto mb-3" />
                  <p className="text-ink-soft">Loading your swaps...</p>
                </div>
              ) : swapHistory.length === 0 ? (
                <div className="bg-surface border border-line rounded-[20px] p-12 text-center">
                  <div aria-hidden="true" className="flex justify-center mb-4"><Garment className="w-10 h-10 text-ink-faint" /></div>
                  <h3 className="text-2xl text-ink mb-3">
                    No swaps yet!
                  </h3>
                  <p className="text-ink-soft mb-6">
                    Start browsing items and make your first swap to get going!
                  </p>
                  <Link 
                    href="/browse"
                    className="btn-primary inline-block"
                  >
                    Browse Items
                  </Link>
                </div>
              ) : (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
                  {/* Given Away Section */}
                  <div>
                    <h3 className="text-2xl text-ink mb-6">
                      Given Away
                    </h3>
                    <div className="space-y-4">
                      {swapHistory
                        .filter((swap) => swap.owner?.id === user?.id)
                        .slice(0, 5)
                        .map((swap) => (
                          <Link
                            key={swap.id}
                            href={`/product/${swap.item?.id}`}
                            className="flex gap-4 bg-surface border border-line rounded-[20px] p-4 hover:border-ink transition-colors duration-200 cursor-pointer"
                          >
                            {/* Item Image */}
                            <div className="flex-shrink-0 w-24 h-24 rounded-[14px] overflow-hidden border border-line">
                              {swap.item?.images && swap.item.images.length > 0 ? (
                                <img
                                  src={getImageUrl(swap.item.images[0])}
                                  alt={swap.item?.title}
                                  className="w-full h-full object-cover"
                                />
                              ) : (
                                <div className="w-full h-full bg-paper flex items-center justify-center">
                                  <span className="microlabel text-ink-faint">No image</span>
                                </div>
                              )}
                            </div>

                            {/* Item Info */}
                            <div className="flex-1 min-w-0">
                              <h4 className="font-medium text-ink mb-1 truncate">
                                {swap.item?.title || 'Item'}
                              </h4>
                              <p className="text-sm text-ink-faint mb-2">
                                Swapped with: <span className="font-medium text-ink-soft">{swap.requester?.username || 'Unknown'}</span>
                              </p>
                              <p className="microlabel text-ink-faint">
                                {new Date(swap.updated_at).toLocaleDateString()}
                              </p>
                            </div>

                            {/* Credits */}
                            <div className="flex-shrink-0 text-right">
                              <p className="font-mono text-lg text-ok">
                                +{swap.credits_required}
                              </p>
                              <p className="microlabel text-ink-faint">credits</p>
                            </div>
                          </Link>
                        ))}
                      {swapHistory.filter((swap) => swap.owner?.id === user?.id).length === 0 && (
                        <p className="text-ink-soft text-center py-6">
                          No items given away yet
                        </p>
                      )}
                    </div>
                    {swapHistory.filter((swap) => swap.owner?.id === user?.id).length > 5 && (
                      <div className="mt-6 text-center">
                        <Link
                          href="/profile"
                          className="text-accent font-medium hover:text-accent-deep transition-colors duration-200 inline-block"
                        >
                          See More
                        </Link>
                      </div>
                    )}
                  </div>

                  {/* Received Section */}
                  <div>
                    <h3 className="text-2xl text-ink mb-6">
                      Received
                    </h3>
                    <div className="space-y-4">
                      {swapHistory
                        .filter((swap) => swap.requester?.id === user?.id)
                        .slice(0, 5)
                        .map((swap) => (
                          <Link
                            key={swap.id}
                            href={`/product/${swap.item?.id}`}
                            className="flex gap-4 bg-surface border border-line rounded-[20px] p-4 hover:border-ink transition-colors duration-200 cursor-pointer"
                          >
                            {/* Item Image */}
                            <div className="flex-shrink-0 w-24 h-24 rounded-[14px] overflow-hidden border border-line">
                              {swap.item?.images && swap.item.images.length > 0 ? (
                                <img
                                  src={getImageUrl(swap.item.images[0])}
                                  alt={swap.item?.title}
                                  className="w-full h-full object-cover"
                                />
                              ) : (
                                <div className="w-full h-full bg-paper flex items-center justify-center">
                                  <span className="microlabel text-ink-faint">No image</span>
                                </div>
                              )}
                            </div>

                            {/* Item Info */}
                            <div className="flex-1 min-w-0">
                              <h4 className="font-medium text-ink mb-1 truncate">
                                {swap.item?.title || 'Item'}
                              </h4>
                              <p className="text-sm text-ink-faint mb-2">
                                From: <span className="font-medium text-ink-soft">{swap.owner?.username || 'Unknown'}</span>
                              </p>
                              <p className="microlabel text-ink-faint">
                                {new Date(swap.updated_at).toLocaleDateString()}
                              </p>
                            </div>

                            {/* Credits */}
                            <div className="flex-shrink-0 text-right">
                              <p className="font-mono text-lg text-err">
                                -{swap.credits_required}
                              </p>
                              <p className="microlabel text-ink-faint">credits</p>
                            </div>
                          </Link>
                        ))}
                      {swapHistory.filter((swap) => swap.requester?.id === user?.id).length === 0 && (
                        <p className="text-ink-soft text-center py-6">
                          No items received yet
                        </p>
                      )}
                    </div>
                    {swapHistory.filter((swap) => swap.requester?.id === user?.id).length > 5 && (
                      <div className="mt-6 text-center">
                        <Link
                          href="/profile"
                          className="text-accent font-medium hover:text-accent-deep transition-colors duration-200 inline-block"
                        >
                          See More
                        </Link>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          </section>

          {/* Featured Items Section */}
          <section className="py-16 md:py-24 px-4 sm:px-6 lg:px-8 bg-[#F6F5F0]">
            <div className="max-w-7xl mx-auto">
              <div className="text-center mb-12">
                <h2 className="text-3xl md:text-4xl tracking-tight text-ink mb-4">
                  Featured Items
                </h2>
                <p className="text-ink-soft text-lg max-w-2xl mx-auto">
                  Discover amazing items from your campus community
                </p>
              </div>

              {loading && (
                <div className="text-center py-12">
                  <Spinner className="w-8 h-8 mx-auto mb-3" />
                  <p className="text-ink-soft">Loading featured items...</p>
                </div>
              )}

              {error && (
                <div className="mb-4 p-4 bg-err-wash border border-err rounded-[14px] text-err">
                  {error}
                </div>
              )}

              {!loading && !error && (
                <>
                  {featuredListings.length === 0 ? (
                    <div className="text-center py-12">
                      <div aria-hidden="true" className="flex justify-center mb-4"><Garment className="w-10 h-10 text-ink-faint" /></div>
                      <p className="text-ink-soft text-lg">
                        No items available yet. Be the first to list an item!
                      </p>
                    </div>
                  ) : (
                    <ListingsGrid title="" listings={featuredListings.slice(0, 8)} />
                  )}
                </>
              )}
            </div>
          </section>

          {/* How It Works Section */}
          <ValueProposition />

          {/* Membership Tiers */}
          <MembershipTiers />

          {/* FAQ Section */}
          <FaqSection />

          <Footer />
        </>
      ) : (
        // NON-LOGGED-IN VIEW (landing)
        <>
          <ScrollHero items={featuredListings} />

          {/* Featured Products Section */}
          <section className="py-16 md:py-24 px-4 sm:px-6 lg:px-8 bg-[#F6F5F0]">
            <div className="max-w-7xl mx-auto">
              <div className="text-center mb-12">
                <h2 className="text-3xl md:text-4xl tracking-tight text-ink mb-4">
                  Featured Items
                </h2>
                <p className="text-ink-soft text-lg max-w-2xl mx-auto">
                  Discover the most popular items from your campus community
                </p>
              </div>

              {loading && (
                <div className="text-center py-12">
                  <Spinner className="w-8 h-8 mx-auto mb-3" />
                  <p className="text-ink-soft">Loading featured items...</p>
                </div>
              )}

              {error && (
                <div className="mb-4 p-4 bg-err-wash border border-err rounded-[14px] text-err">
                  {error}
                </div>
              )}

              {!loading && !error && (
                <>
                  {featuredListings.length === 0 ? (
                    <div className="text-center py-12">
                      <div aria-hidden="true" className="flex justify-center mb-4"><Garment className="w-10 h-10 text-ink-faint" /></div>
                      <p className="text-ink-soft text-lg">
                        No items available yet. Be the first to list an item!
                      </p>
                    </div>
                  ) : (
                    <ListingsGrid title="" listings={featuredListings.slice(0, 8)} />
                  )}
                </>
              )}
            </div>
          </section>

          {/* How It Works Section */}
          <ValueProposition />

          {/* Membership Tiers */}
          <MembershipTiers />

          {/* FAQ Section */}
          <FaqSection />

          <Footer />
        </>
      )}
    </main>
  );
}

export default function Home() {
  return (
    <Suspense fallback={null}>
      <HomeContent />
    </Suspense>
  );
}