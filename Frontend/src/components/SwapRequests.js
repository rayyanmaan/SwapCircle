'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { itemsAPI } from '@/services/api';
import { getImageUrl } from '@/utils/itemParser';
import { creditsPhrase, displayName } from '@/utils/credits';
import { declineReasonText } from '@/utils/declineReasons';
import {
  agreePickupByText,
  countdownText,
  expiredText,
  needsPickupAgreed,
  pickupAgreedText,
  PICKUP_TIME_PASSED,
} from '@/utils/pickupDeadline';
import { useAuth } from '@/contexts/AuthContext';
import { Check } from '@/components/icons';
import ConfirmationModal from './ConfirmationModal';
import SwapProcessingModal from './SwapProcessingModal';
import DeclineAtPickupModal from './DeclineAtPickupModal';
import ReviewModal from './ReviewModal';

// Status labels for the swap cards. Monochrome per Studio Mono; only the
// end states use the reserved ok / err colours.
const STATUS_LABELS = {
  pending: { label: 'Pending', className: 'text-ink-soft border-line' },
  approved: { label: 'Awaiting pickup', className: 'text-ink border-ink' },
  completed: { label: 'Completed', className: 'text-ok border-ok' },
  declined_at_pickup: { label: 'Declined at pickup', className: 'text-err border-err' },
  rejected: { label: 'Rejected', className: 'text-err border-err' },
  cancelled: { label: 'Cancelled', className: 'text-ink-faint border-line' },
  expired: { label: 'Expired', className: 'text-ink-faint border-line' },
};

// Pickup deadline on an approved swap: the date to agree a pickup by and how
// long is left, or that an agreed pickup's time has passed.
function PickupDeadline({ request }) {
  if (request.status !== 'approved') return null;
  const agreed = pickupAgreedText(request);
  if (agreed || request.overdue) {
    return (
      <div className="mt-3 border-l-2 border-ink pl-3">
        {agreed && (
          <p className="text-sm text-ink" data-testid="pickup-agreed">
            {agreed}
          </p>
        )}
        {request.overdue && (
          <p className="microlabel text-ink mt-1" data-testid="pickup-overdue">
            {PICKUP_TIME_PASSED}
          </p>
        )}
      </div>
    );
  }
  if (!needsPickupAgreed(request)) return null;
  const countdown = countdownText(request.pickup_by);
  return (
    <div className="mt-3 border-l-2 border-ink pl-3" data-testid="pickup-deadline">
      <p className="text-sm text-ink">{agreePickupByText(request.pickup_by)}</p>
      {countdown && <p className="microlabel text-ink-soft mt-1">{countdown}</p>}
    </div>
  );
}

function StatusLabel({ status }) {
  const info = STATUS_LABELS[status] || STATUS_LABELS.pending;
  return (
    <span className={`microlabel border px-2 py-1 whitespace-nowrap ${info.className}`}>
      {info.label}
    </span>
  );
}

export default function SwapRequests() {
  const router = useRouter();
  const { user, refreshUser } = useAuth();
  const [swapRequests, setSwapRequests] = useState({ as_owner: [], as_requester: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Modal states for approve
  const [showApproveConfirm, setShowApproveConfirm] = useState(false);
  const [approvingItemId, setApprovingItemId] = useState(null);
  const [approvingRequestId, setApprovingRequestId] = useState(null);
  const [approveLoading, setApproveLoading] = useState(false);
  const [showApproveSuccess, setShowApproveSuccess] = useState(false);

  // Modal states for reject
  const [showRejectConfirm, setShowRejectConfirm] = useState(false);
  const [rejectingItemId, setRejectingItemId] = useState(null);
  const [rejectingRequestId, setRejectingRequestId] = useState(null);
  const [rejectLoading, setRejectLoading] = useState(false);
  const [showRejectSuccess, setShowRejectSuccess] = useState(false);

  // Modal states for cancel
  const [showCancelConfirm, setShowCancelConfirm] = useState(false);
  const [cancelingRequestId, setCancelingRequestId] = useState(null);
  const [cancelingItemId, setCancelingItemId] = useState(null);
  const [cancelLoading, setCancelLoading] = useState(false);
  const [showCancelSuccess, setShowCancelSuccess] = useState(false);

  // Got it (buyer confirms pickup)
  const [confirmingRequest, setConfirmingRequest] = useState(null);
  const [confirmLoading, setConfirmLoading] = useState(false);
  const [notice, setNotice] = useState(null);
  // The review prompt the buyer sees straight after Got it
  const [reviewing, setReviewing] = useState(null);

  // Doesn't match (buyer declines at pickup)
  const [decliningRequest, setDecliningRequest] = useState(null);
  const [declineLoading, setDeclineLoading] = useState(false);
  const [declineError, setDeclineError] = useState(null);
  // Finishing a decline whose refund or relisting didn't go through
  const [retryingDeclineId, setRetryingDeclineId] = useState(null);
  const [retryDeclineError, setRetryDeclineError] = useState(null);

  const reloadRequests = async () => {
    const data = await itemsAPI.getSwapRequests();
    setSwapRequests(data);
  };

  useEffect(() => {
    const fetchSwapRequests = async () => {
      try {
        setLoading(true);
        setError(null);
        const data = await itemsAPI.getSwapRequests();
        setSwapRequests(data);
      } catch (err) {
        console.error('Error fetching swap requests:', err);
        setError(err.message || 'Failed to load swap requests');
      } finally {
        setLoading(false);
      }
    };

    if (user?.id) {
      fetchSwapRequests();
    }
    // Reload when the signed-in account changes, not on every user refresh
    // (Got it refreshes the user to update held credits).
  }, [user?.id]);

  // ===== APPROVE HANDLERS =====
  const openApproveConfirm = (itemId, requestId) => {
    setApprovingItemId(itemId);
    setApprovingRequestId(requestId);
    setShowApproveConfirm(true);
  };

  const handleApproveConfirm = async () => {
    if (!approvingItemId || !approvingRequestId) return;

    setApproveLoading(true);
    try {
      await itemsAPI.approveSwapRequest(approvingItemId, approvingRequestId);

      setShowApproveConfirm(false);
      setShowApproveSuccess(true);

      await reloadRequests();
    } catch (err) {
      console.error('Error approving swap request:', err);
      alert(err.message || 'Failed to approve swap request');
      setShowApproveConfirm(false);
    } finally {
      setApproveLoading(false);
      setApprovingItemId(null);
      setApprovingRequestId(null);
    }
  };

  // ===== REJECT HANDLERS =====
  const openRejectConfirm = (itemId, requestId) => {
    setRejectingItemId(itemId);
    setRejectingRequestId(requestId);
    setShowRejectConfirm(true);
  };

  const handleRejectConfirm = async () => {
    if (!rejectingItemId || !rejectingRequestId) return;

    setRejectLoading(true);
    try {
      await itemsAPI.rejectSwapRequest(rejectingItemId, rejectingRequestId);

      setShowRejectConfirm(false);
      setShowRejectSuccess(true);

      await reloadRequests();
    } catch (err) {
      console.error('Error rejecting swap request:', err);
      alert(err.message || 'Failed to reject swap request');
      setShowRejectConfirm(false);
    } finally {
      setRejectLoading(false);
      setRejectingItemId(null);
      setRejectingRequestId(null);
    }
  };

  // ===== CANCEL HANDLERS =====
  const openCancelConfirm = (itemId, requestId) => {
    setCancelingItemId(itemId);
    setCancelingRequestId(requestId);
    setShowCancelConfirm(true);
  };

  const handleCancelConfirm = async () => {
    if (!cancelingItemId || !cancelingRequestId) return;

    setCancelLoading(true);
    try {
      await itemsAPI.cancelSwapRequest(cancelingItemId);

      setShowCancelConfirm(false);
      setShowCancelSuccess(true);

      await reloadRequests();
    } catch (err) {
      console.error('Error cancelling swap request:', err);
      alert(err.message || 'Failed to cancel swap request');
      setShowCancelConfirm(false);
    } finally {
      setCancelLoading(false);
      setCancelingItemId(null);
      setCancelingRequestId(null);
    }
  };

  // ===== GOT IT (CONFIRM PICKUP) HANDLERS =====
  const handleGotItConfirm = async () => {
    if (!confirmingRequest) return;

    setConfirmLoading(true);
    try {
      const confirmed = confirmingRequest;
      const result = await itemsAPI.confirmSwap(confirmed.id);
      setConfirmingRequest(null);
      setNotice(result?.message || 'Swap complete.');
      setReviewing({
        requestId: confirmed.id,
        otherName: displayName(confirmed.owner, 'the owner'),
      });
      await reloadRequests();
      // Held credits on the profile change once the swap completes
      if (refreshUser) {
        await refreshUser();
      }
    } catch (err) {
      console.error('Error confirming swap:', err);
      alert(err.message || 'Failed to confirm the swap');
      setConfirmingRequest(null);
    } finally {
      setConfirmLoading(false);
    }
  };

  // ===== DOESN'T MATCH (DECLINE AT PICKUP) HANDLERS =====
  const openDecline = (request) => {
    setDeclineError(null);
    setDecliningRequest(request);
  };

  const handleDeclineConfirm = async (reason, note) => {
    if (!decliningRequest) return;

    setDeclineLoading(true);
    setDeclineError(null);
    try {
      const result = await itemsAPI.declineAtPickup(decliningRequest.id, reason, note);
      const credits = decliningRequest.credits_required;
      setDecliningRequest(null);
      setNotice(
        result?.message ||
          `Your ${creditsPhrase(credits)} ${Number(credits) === 1 ? 'is' : 'are'} back.`
      );
      await reloadRequests();
      // The refund changes the balance and held credits on the profile
      if (refreshUser) {
        await refreshUser();
      }
    } catch (err) {
      console.error('Error declining swap at pickup:', err);
      // Keep the sheet open so the buyer can try again
      setDeclineError(err.message || 'Could not decline the swap. Please try again.');
    } finally {
      setDeclineLoading(false);
    }
  };

  const handleDeclineRetry = async (request) => {
    setRetryingDeclineId(request.id);
    setRetryDeclineError(null);
    try {
      // The server keeps the reason given the first time
      const result = await itemsAPI.declineAtPickup(
        request.id,
        request.decline_reason,
        request.decline_note
      );
      setNotice(result?.message || 'Your credits are back.');
      await reloadRequests();
      if (refreshUser) {
        await refreshUser();
      }
    } catch (err) {
      console.error('Error finishing decline:', err);
      setRetryDeclineError({
        id: request.id,
        message: err.message || 'Could not finish the decline. Please try again.',
      });
    } finally {
      setRetryingDeclineId(null);
    }
  };

  const handleApproveSuccess = () => {
    setShowApproveSuccess(false);
    // Optionally refresh the page to update item statuses
    window.location.reload();
  };

  const handleRejectSuccess = () => {
    setShowRejectSuccess(false);
    // Optionally refresh the page to update item statuses
    window.location.reload();
  };

  const handleCancelSuccess = () => {
    setShowCancelSuccess(false);
    // Optionally refresh the page to update item statuses
    window.location.reload();
  };

  if (loading) {
    return (
      <div className="text-center py-12">
        <p className="text-swapcircle-secondary">Loading swap requests...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="mb-4 p-4 bg-err-wash border border-err/30 text-err">
        {error}
      </div>
    );
  }

  return (
    <div className="space-y-8">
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

      {/* Requests for my items (as owner) */}
      <div>
        <h2 className="heading-primary text-2xl font-bold mb-4">
          Swap Requests for My Items
        </h2>
        {swapRequests.as_owner.length === 0 ? (
          <p className="text-swapcircle-secondary">No pending swap requests for your items.</p>
        ) : (
          <div className="space-y-4">
            {swapRequests.as_owner.map((request) => {
              const itemImage = request.item?.images?.[0]
                ? getImageUrl(request.item.images[0])
                : '/api/placeholder/300';

              const handleItemClick = (e) => {
                // Prevent click if it came from a button
                if (e.target.closest('button')) return;
                router.push(`/product/${request.item?.id}`);
              };

              return (
                <div
                  key={request.id}
                  className="border border-line p-6 bg-white cursor-pointer hover:border-ink transition-colors"
                  onClick={handleItemClick}
                >
                  <div className="flex items-start gap-4">
                    {/* Item Image - Clickable */}
                    <div
                      className="w-24 h-24 overflow-hidden bg-swapcircle-alt flex-shrink-0"
                    >
                      <img
                        src={itemImage}
                        alt={request.item?.title || 'Item'}
                        className="w-full h-full object-cover"
                      />
                    </div>

                    {/* Request Details */}
                    <div className="flex-1">
                      <div className="flex items-start justify-between gap-3 mb-2">
                        <h3
                          className="heading-primary text-lg font-semibold"
                        >
                          {request.item?.title || 'Unknown Item'}
                        </h3>
                        <StatusLabel status={request.status} />
                      </div>
                      <div className="space-y-1 text-sm text-swapcircle-secondary mb-4">
                        <p>
                          <strong>Requested by:</strong>{' '}
                          {displayName(request.requester, 'Unknown')}
                        </p>
                        <p>
                          <strong>Credits required:</strong> {request.credits_required}
                        </p>
                        <p>
                          <strong>Requested:</strong>{' '}
                          {new Date(request.created_at).toLocaleDateString()}
                        </p>
                      </div>

                      {request.status === 'approved' ? (
                        <div>
                          <p className="text-sm text-ink">
                            {creditsPhrase(request.credits_required)}{' '}
                            {Number(request.credits_required) === 1 ? 'is' : 'are'} reserved for you.
                            {' '}You&apos;ll get {Number(request.credits_required) === 1 ? 'it' : 'them'} when{' '}
                            {displayName(request.requester)} confirms.
                          </p>
                          <PickupDeadline request={request} />
                        </div>
                      ) : (
                        /* Action Buttons */
                        <div className="flex gap-3">
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              openApproveConfirm(request.item_id, request.id);
                            }}
                            className="btn-primary px-6 py-2"
                          >
                            Approve
                          </button>
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              openRejectConfirm(request.item_id, request.id);
                            }}
                            className="btn-secondary px-6 py-2"
                          >
                            Reject
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* My requests (as requester) */}
      <div>
        <h2 className="heading-primary text-2xl font-bold mb-4">
          My Swap Requests
        </h2>
        {swapRequests.as_requester.length === 0 ? (
          <p className="text-swapcircle-secondary">You haven&apos;t made any swap requests yet.</p>
        ) : (
          <div className="space-y-4">
            {swapRequests.as_requester.map((request) => {
              const itemImage = request.item?.images?.[0]
                ? getImageUrl(request.item.images[0])
                : '/api/placeholder/300';

              const handleItemClick = (e) => {
                // Prevent click if it came from a button
                if (e.target.closest('button')) return;
                router.push(`/product/${request.item?.id}`);
              };

              return (
                <div
                  key={request.id}
                  className="border border-line p-6 bg-white cursor-pointer hover:border-ink transition-colors"
                  onClick={handleItemClick}
                >
                  <div className="flex items-start gap-4">
                    {/* Item Image - Clickable */}
                    <div
                      className="w-24 h-24 overflow-hidden bg-swapcircle-alt flex-shrink-0"
                    >
                      <img
                        src={itemImage}
                        alt={request.item?.title || 'Item'}
                        className="w-full h-full object-cover"
                      />
                    </div>

                    {/* Request Details */}
                    <div className="flex-1">
                      <div className="flex items-start justify-between gap-3 mb-2">
                        <h3
                          className="heading-primary text-lg font-semibold"
                        >
                          {request.item?.title || 'Unknown Item'}
                        </h3>
                        <StatusLabel status={request.status} />
                      </div>
                      <div className="space-y-1 text-sm text-swapcircle-secondary">
                        <p>
                          <strong>Credits required:</strong> {request.credits_required}
                        </p>
                        <p>
                          <strong>Requested:</strong>{' '}
                          {new Date(request.created_at).toLocaleDateString()}
                        </p>
                        {request.status === 'pending' && (
                          <p className="text-swapcircle-primary mt-2">
                            Waiting for owner approval...
                          </p>
                        )}
                        {request.status === 'approved' && (
                          <p className="text-ink mt-2">
                            Your {creditsPhrase(request.credits_required)}{' '}
                            {Number(request.credits_required) === 1 ? 'is' : 'are'} on hold until you have the item.
                          </p>
                        )}
                        <PickupDeadline request={request} />
                        {request.status === 'expired' && (
                          <p className="text-ink mt-2">{expiredText(request, false)}</p>
                        )}
                        {request.status === 'completed' && (
                          <p className="text-ok mt-2 inline-flex items-center gap-1.5">
                            <Check className="w-4 h-4" /> Swap complete.
                          </p>
                        )}
                        {request.status === 'declined_at_pickup' &&
                          request.decline_settled === false && (
                            <p className="text-ink mt-2">
                              You declined this item at pickup.{' '}
                              {request.refunded_at
                                ? `Your ${creditsPhrase(request.credits_required)} ${
                                    Number(request.credits_required) === 1 ? 'is' : 'are'
                                  } back, but the item isn't back on the app yet.`
                                : "Your refund hasn't gone through yet."}
                            </p>
                          )}
                        {request.status === 'declined_at_pickup' &&
                          request.decline_settled !== false && (
                          <p className="text-ink mt-2">
                            You declined this item at pickup. Reason:{' '}
                            {declineReasonText(request.decline_reason)}. Your{' '}
                            {creditsPhrase(request.credits_required)}{' '}
                            {Number(request.credits_required) === 1 ? 'was' : 'were'} refunded.
                          </p>
                        )}
                        {request.status === 'rejected' && (
                          <p className="text-err mt-2">
                            Swap request was rejected by the owner.
                          </p>
                        )}
                        {request.status === 'cancelled' && (
                          <p className="text-ink-faint mt-2">
                            Swap request was cancelled.
                          </p>
                        )}
                      </div>

                      {/* Cancel Button - Only for pending requests */}
                      {request.status === 'pending' && (
                        <div className="mt-4">
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              openCancelConfirm(request.item_id, request.id);
                            }}
                            className="text-err hover:opacity-70 text-sm font-medium underline"
                          >
                            Cancel Request
                          </button>
                        </div>
                      )}

                      {/* Finish a decline that didn't complete */}
                      {request.status === 'declined_at_pickup' &&
                        request.decline_settled === false && (
                          <div className="mt-4">
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                handleDeclineRetry(request);
                              }}
                              disabled={retryingDeclineId === request.id}
                              className="btn-primary px-6 py-2 disabled:opacity-50"
                            >
                              {retryingDeclineId === request.id ? 'Processing...' : 'Try again'}
                            </button>
                            {retryDeclineError?.id === request.id && (
                              <p role="alert" className="mt-2 text-sm text-err">
                                {retryDeclineError.message}
                              </p>
                            )}
                          </div>
                        )}

                      {/* Got it - buyer confirms they have the item */}
                      {request.status === 'approved' && (
                        <div className="mt-4 flex gap-3">
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              setConfirmingRequest(request);
                            }}
                            className="btn-primary px-6 py-2"
                          >
                            Got it
                          </button>
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              openDecline(request);
                            }}
                            className="btn-secondary px-6 py-2"
                          >
                            Doesn&apos;t match
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* ===== MODALS ===== */}

      {/* Got it Confirmation Modal */}
      <ConfirmationModal
        isOpen={!!confirmingRequest}
        title="Confirm you have the item?"
        message={
          confirmingRequest
            ? `Your ${creditsPhrase(confirmingRequest.credits_required)} will go to ${displayName(confirmingRequest.owner, 'the owner')}.`
            : ''
        }
        confirmText="Got it"
        cancelText="Not yet"
        onConfirm={handleGotItConfirm}
        onCancel={() => setConfirmingRequest(null)}
        isLoading={confirmLoading}
        variant="default"
      />

      {/* Review prompt after Got it */}
      <ReviewModal
        isOpen={!!reviewing}
        swapRequestId={reviewing?.requestId}
        otherName={reviewing?.otherName}
        onClose={() => setReviewing(null)}
        onReviewed={(review) => {
          setReviewing(null);
          if (!review?.alreadyReviewed) setNotice('Thanks, your review is posted.');
        }}
      />

      {/* Doesn't match reason sheet */}
      <DeclineAtPickupModal
        isOpen={!!decliningRequest}
        onConfirm={handleDeclineConfirm}
        onCancel={() => setDecliningRequest(null)}
        isLoading={declineLoading}
        error={declineError}
      />

      {/* Approve Confirmation Modal */}
      <ConfirmationModal
        isOpen={showApproveConfirm}
        title="Approve Swap Request?"
        message="The buyer's credits stay on hold. You'll get them when they confirm they have the item."
        confirmText="Approve"
        cancelText="Cancel"
        onConfirm={handleApproveConfirm}
        onCancel={() => setShowApproveConfirm(false)}
        isLoading={approveLoading}
        variant="default"
      />

      {/* Approve Success Modal */}
      <SwapProcessingModal
        isOpen={showApproveSuccess}
        status="success"
        actionType="request"
        onClose={handleApproveSuccess}
      />

      {/* Reject Confirmation Modal */}
      <ConfirmationModal
        isOpen={showRejectConfirm}
        title="Reject Swap Request?"
        message="Are you sure you want to reject this swap request? The requester will be notified."
        confirmText="Reject"
        cancelText="Cancel"
        onConfirm={handleRejectConfirm}
        onCancel={() => setShowRejectConfirm(false)}
        isLoading={rejectLoading}
        variant="danger"
      />

      {/* Reject Success Modal */}
      <SwapProcessingModal
        isOpen={showRejectSuccess}
        status="success"
        actionType="cancel"
        onClose={handleRejectSuccess}
      />

      {/* Cancel Confirmation Modal */}
      <ConfirmationModal
        isOpen={showCancelConfirm}
        title="Cancel Swap Request?"
        message="Are you sure you want to cancel this swap request? This action cannot be undone."
        confirmText="Cancel Request"
        cancelText="Keep It"
        onConfirm={handleCancelConfirm}
        onCancel={() => setShowCancelConfirm(false)}
        isLoading={cancelLoading}
        variant="danger"
      />

      {/* Cancel Success Modal */}
      <SwapProcessingModal
        isOpen={showCancelSuccess}
        status="success"
        actionType="cancel"
        onClose={handleCancelSuccess}
      />
    </div>
  );
}
