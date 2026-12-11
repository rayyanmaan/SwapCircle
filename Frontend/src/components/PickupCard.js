'use client';

import { pickupLine } from '@/utils/pickupDeadline';

const STATUS_LABELS = {
  suggested: 'Suggested',
  accepted: 'Accepted',
  replaced: 'Replaced',
};

/**
 * The card's status. The swap is the source of truth for which card is open
 * or accepted; the status stored on the message follows it, and covers cards
 * from an earlier swap.
 */
export function pickupCardStatus(message, swap) {
  const stored = message?.pickup?.status || 'suggested';
  const sameSwap = swap && (!message?.pickup?.swap_id || message.pickup.swap_id === swap.id);
  if (!sameSwap) return stored;
  if (swap.accepted_pickup_message_id === message.id) return 'accepted';
  if (swap.open_pickup_proposal?.message_id === message.id) return 'suggested';
  return stored === 'suggested' ? 'replaced' : stored;
}

/** Whether this card can still be accepted. */
export function isOpenSuggestion(message, swap) {
  return (
    swap?.status === 'approved' &&
    swap.open_pickup_proposal?.message_id === message?.id &&
    pickupCardStatus(message, swap) === 'suggested'
  );
}

/**
 * A pickup suggestion in the conversation: "Pickup: Thu 14 Jan, 2:00 PM,
 * Library entrance", the note, and its status. The other person can Accept
 * or Suggest another time.
 */
export default function PickupCard({
  message,
  swap,
  mine,
  senderLabel,
  timeLabel,
  onAccept,
  onSuggestAnother,
  accepting = false,
  error = null,
}) {
  const pickup = message.pickup || {};
  const status = pickupCardStatus(message, swap);
  const canRespond = !mine && isOpenSuggestion(message, swap);
  // The server says whether the open suggestion can still be accepted (its
  // time hasn't passed): once it asks for something else, only Suggest
  // another time is offered.
  const canAccept = canRespond && (!swap?.next_action || swap.next_action === 'respond_to_pickup');

  return (
    <div
      data-testid="pickup-card"
      className={`w-full max-w-sm border bg-white text-ink ${
        status === 'suggested' ? 'border-ink' : 'border-line'
      }`}
    >
      <div className="flex items-center justify-between gap-3 border-b border-line px-3 py-2">
        <span className="microlabel text-ink-soft">Pickup</span>
        <span
          className={`microlabel border px-2 py-0.5 ${
            status === 'accepted'
              ? 'text-ok border-ok'
              : status === 'replaced'
                ? 'text-ink-faint border-line'
                : 'text-ink border-ink'
          }`}
        >
          {STATUS_LABELS[status] || STATUS_LABELS.suggested}
        </span>
      </div>
      <div className={`px-3 py-3 ${status === 'replaced' ? 'text-ink-faint' : ''}`}>
        <p className="text-sm">Pickup: {pickupLine(pickup.time, pickup.spot)}</p>
        {pickup.note && (
          <p className="text-sm text-ink-soft mt-1 whitespace-pre-wrap break-words">{pickup.note}</p>
        )}
        <p className="microlabel text-ink-faint mt-2">
          <span className="sr-only">{senderLabel}</span>
          {timeLabel}
        </p>
      </div>
      {canRespond && (
        <div className="border-t border-line px-3 py-3">
          <div className="flex flex-wrap gap-2">
            {canAccept && (
              <button
                type="button"
                onClick={() => onAccept?.(message)}
                disabled={accepting}
                className="btn-primary px-4 py-2 disabled:opacity-50"
              >
                {accepting ? 'Accepting...' : 'Accept'}
              </button>
            )}
            <button
              type="button"
              onClick={() => onSuggestAnother?.()}
              disabled={accepting}
              className="btn-secondary px-4 py-2 disabled:opacity-50"
            >
              Suggest another time
            </button>
          </div>
          {error && (
            <p role="alert" className="mt-2 text-sm text-err">
              {error}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
