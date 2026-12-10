'use client';

import { useState, useEffect } from 'react';
import { itemsAPI } from '@/services/api';
import { getImageUrl } from '@/utils/itemParser';
import { useAuth } from '@/contexts/AuthContext';
import { ArrowUpRight, ArrowDownLeft, Check } from '@/components/icons';
import { declineReasonText } from '@/utils/declineReasons';
import { expiredText } from '@/utils/pickupDeadline';
import ReviewModal from './ReviewModal';

const ownerIdOfSwap = (s) => s.owner_id || s.item?.owner_id;

/** A completed swap I haven't reviewed yet. */
function needsReview(swap) {
  return swap.status === 'completed' && swap.reviewed_by_me !== true;
}

export default function SwapHistory() {
  const { user } = useAuth();
  const [swapHistory, setSwapHistory] = useState([]);
  const [activeTab, setActiveTab] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  // The review prompt for one completed swap: { requestId, otherName }
  const [reviewing, setReviewing] = useState(null);
  const [notice, setNotice] = useState(null);

  // The other person in the swap, as the review prompt names them.
  const otherPersonName = (swap) => {
    const isGiven = ownerIdOfSwap(swap) === user?.id;
    const other = isGiven ? swap.requester : swap.owner;
    return other?.full_name || other?.username || (isGiven ? 'the buyer' : 'the owner');
  };

  useEffect(() => {
    const fetchSwapHistory = async () => {
      try {
        setLoading(true);
        setError(null);
        const data = await itemsAPI.getSwapHistory();
        setSwapHistory(Array.isArray(data) ? data : []);
      } catch (err) {
        console.error('Error fetching swap history:', err);
        setError(err.message || 'Failed to load swap history');
      } finally {
        setLoading(false);
      }
    };

    if (user) {
      fetchSwapHistory();
    }
  }, [user]);

  // A review_prompt notification opens History with ?review=<swap id>: open
  // that swap's prompt once History has loaded, if it still needs a review.
  useEffect(() => {
    if (loading || typeof window === 'undefined') return;
    const params = new URLSearchParams(window.location.search);
    const requestId = params.get('review');
    if (!requestId) return;
    const swap = swapHistory.find((s) => s.id === requestId);
    if (swap && needsReview(swap)) {
      setReviewing({ requestId, otherName: otherPersonName(swap) });
    }
    // Opened once; a refresh shouldn't open it again.
    params.delete('review');
    const query = params.toString();
    window.history.replaceState(null, '', `${window.location.pathname}${query ? `?${query}` : ''}`);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading]);

  const markReviewed = (requestId) => {
    setSwapHistory((swaps) =>
      swaps.map((s) => (s.id === requestId ? { ...s, reviewed_by_me: true } : s))
    );
  };

  if (loading) {
    return (
      <div className="text-center py-12">
        <p className="text-swapcircle-secondary">Loading swap history...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="mb-4 p-4 bg-err-wash border border-err/30 rounded-lg text-err">
        {error}
      </div>
    );
  }

  if (swapHistory.length === 0) {
    return (
      <div className="text-center py-16">
        <p className="text-swapcircle-secondary text-lg">No swap history yet.</p>
        <p className="text-swapcircle-secondary text-sm mt-2">
          Your completed swaps will appear here.
        </p>
      </div>
    );
  }

  // Classify swaps based on user's role
  // "Given Away" = user is the item owner (they posted the item that was swapped)
  // "Received" = user is the requester (they requested the item and confirmed pickup)
  // owner_id comes from the swap itself, so it still works if the item was deleted.
  const ownerIdOf = ownerIdOfSwap;
  const givenSwaps = swapHistory.filter(s => ownerIdOf(s) === user?.id);
  const receivedSwaps = swapHistory.filter(s => s.requester_id === user?.id);

  const filteredSwaps = swapHistory.filter((s) => {
    if (activeTab === 'received') return s.requester_id === user?.id;
    if (activeTab === 'given') return ownerIdOf(s) === user?.id;
    return true;
  });

  return (
    <div className="space-y-4">
      {notice && (
        <div
          role="status"
          className="flex items-center justify-between gap-4 p-4 bg-ok-wash border border-ok/30 text-ok"
        >
          <span className="inline-flex items-center gap-2">
            <Check className="w-4 h-4" /> {notice}
          </span>
          <button
            type="button"
            onClick={() => setNotice(null)}
            className="microlabel text-ok hover:opacity-70"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Tabs */}
      <div className="swap-history-tabs inline-flex rounded-md overflow-hidden bg-white border border-swapcircle mb-4" role="tablist" aria-label="Swap history tabs">
        <button
          onClick={() => setActiveTab('all')}
          aria-selected={activeTab === 'all'}
          role="tab"
          className={`px-4 py-2 text-sm font-medium ${activeTab === 'all' ? 'bg-swapcircle-alt text-swapcircle-primary' : 'text-swapcircle-secondary hover:text-swapcircle-primary'}`}
        >
          All
        </button>
        <button
          onClick={() => setActiveTab('received')}
          aria-selected={activeTab === 'received'}
          role="tab"
          className={`px-4 py-2 text-sm font-medium flex items-center gap-2 ${activeTab === 'received' ? 'bg-swapcircle-alt text-swapcircle-primary' : 'text-swapcircle-secondary hover:text-swapcircle-primary'}`}
        >
          <ArrowDownLeft className="w-4 h-4" />
          <span>Received</span>
          <span className="ml-1 text-xs text-swapcircle-tertiary">({receivedSwaps.length})</span>
        </button>
        <button
          onClick={() => setActiveTab('given')}
          aria-selected={activeTab === 'given'}
          role="tab"
          className={`px-4 py-2 text-sm font-medium flex items-center gap-2 ${activeTab === 'given' ? 'bg-swapcircle-alt text-swapcircle-primary' : 'text-swapcircle-secondary hover:text-swapcircle-primary'}`}
        >
          <ArrowUpRight className="w-4 h-4" />
          <span>Given Away</span>
          <span className="ml-1 text-xs text-swapcircle-tertiary">({givenSwaps.length})</span>
        </button>
      </div>

      {filteredSwaps.map((swap) => {
        const itemImage = swap.item?.images?.[0]
          ? getImageUrl(swap.item.images[0])
          : '/api/placeholder/300';
        const isGiven = ownerIdOf(swap) === user?.id;
        const declined = swap.status === 'declined_at_pickup';
        const expired = swap.status === 'expired';
        const buyerName = swap.requester?.full_name || swap.requester?.username || 'The buyer';

        return (
          <div
            key={swap.id}
            className="border rounded-lg p-6 bg-white"
          >
            <div className="flex items-start gap-4">
              {/* Item Image */}
              <div className="w-24 h-24 rounded-lg overflow-hidden bg-swapcircle-alt flex-shrink-0">
                <img
                  src={itemImage}
                  alt={swap.item?.title || 'Item'}
                  className="w-full h-full object-cover"
                />
              </div>

              {/* Swap Details */}
              <div className="flex-1">
                <div className="flex items-center justify-between mb-2">
                  <h3 className="heading-primary text-lg font-semibold">
                    {swap.item?.title || 'Unknown Item'}
                  </h3>
                  {declined ? (
                    <span className="microlabel border border-err px-2 py-1 text-err">
                      Declined at pickup
                    </span>
                  ) : expired ? (
                    <span className="microlabel border border-line px-2 py-1 text-ink-faint">
                      Expired
                    </span>
                  ) : (
                    <span className="microlabel border border-ok px-2 py-1 text-ok">
                      Completed
                    </span>
                  )}
                </div>
                
                <div className="space-y-1 text-sm text-swapcircle-secondary mb-4">
                  <p>
                    <strong>
                      {declined || expired ? (isGiven ? 'Buyer' : 'Owner') : isGiven ? 'Swapped with' : 'Received from'}:
                    </strong>{' '}
                    {isGiven ? (
                      // Given away - show the requester
                      swap.requester?.username ? (
                        <a
                          href={`/profile/${swap.requester.username}`}
                          className="text-swapcircle-primary hover:underline"
                        >
                          {swap.requester?.full_name || swap.requester?.username || 'Unknown'}
                        </a>
                      ) : (
                        swap.requester?.full_name || swap.requester?.username || 'Unknown'
                      )
                    ) : (
                      // Received - show the owner
                      swap.owner?.username ? (
                        <a
                          href={`/profile/${swap.owner.username}`}
                          className="text-swapcircle-primary hover:underline"
                        >
                          {swap.owner?.full_name || swap.owner?.username || 'Unknown'}
                        </a>
                      ) : (
                        swap.owner?.full_name || swap.owner?.username || 'Unknown'
                      )
                    )}
                  </p>
                  <p>
                    <strong>Credits:</strong> {swap.credits_required}
                  </p>
                  <p>
                    <strong>Date:</strong>{' '}
                    {new Date(swap.completed_at || swap.declined_at || swap.expired_at || swap.updated_at || swap.created_at).toLocaleDateString()}
                  </p>
                  {expired && (
                    <p className="pt-2 text-ink">{expiredText(swap, isGiven)}</p>
                  )}
                  {declined && (
                    <div className="pt-2 text-ink">
                      <p>
                        {isGiven ? buyerName : 'You'} declined this item at pickup. Reason:{' '}
                        {declineReasonText(swap.decline_reason)}.
                      </p>
                      {swap.decline_note && (
                        <p className="mt-1 text-ink-soft">Note: {swap.decline_note}</p>
                      )}
                    </div>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-4">
                  {/* View Item Link */}
                  {swap.item?.id && (
                    <a
                      href={`/product/${swap.item.id}`}
                      className="text-swapcircle-primary hover:underline text-sm"
                    >
                      View Item →
                    </a>
                  )}
                  {needsReview(swap) && (
                    <button
                      type="button"
                      onClick={() =>
                        setReviewing({ requestId: swap.id, otherName: otherPersonName(swap) })
                      }
                      className="btn-secondary text-sm py-1.5 px-3"
                    >
                      Leave a review
                    </button>
                  )}
                </div>
              </div>
            </div>
          </div>
        );
      })}

      <ReviewModal
        isOpen={!!reviewing}
        swapRequestId={reviewing?.requestId}
        otherName={reviewing?.otherName}
        onClose={() => setReviewing(null)}
        onReviewed={(review) => {
          markReviewed(reviewing.requestId);
          setReviewing(null);
          if (!review?.alreadyReviewed) setNotice('Thanks, your review is posted.');
        }}
      />
    </div>
  );
}

