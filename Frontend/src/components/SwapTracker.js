'use client';

import Link from 'next/link';
import { declineReasonText } from '@/utils/declineReasons';
import { PICKUP_TIME_PASSED } from '@/utils/pickupDeadline';

/**
 * Swap progress tracker: where a swap stands and who acts next.
 *
 * The backend works out `next_actor` (owner, buyer, either or none) and
 * `next_action`; this only shows them. The buttons call the handlers the
 * swap cards already use (approve and reject, open the conversation, Got it
 * and Doesn't match).
 */

export const STEPS = ['Requested', 'Approved', 'Pickup agreed', 'Completed'];

/** How far the swap got, and whether it is still moving. */
export function trackerState(swap) {
  const status = swap?.status;
  const agreed = Boolean(swap?.pickup_time);
  switch (status) {
    case 'pending':
      return { reached: 0, active: true };
    case 'approved':
      return { reached: agreed ? 2 : 1, active: true };
    case 'completed':
      return { reached: 3, active: false };
    case 'declined_at_pickup':
      return { reached: agreed ? 2 : 1, active: false };
    case 'expired':
      return { reached: 1, active: false };
    default:
      // rejected, cancelled, or anything unknown: it was requested, then ended.
      return { reached: 0, active: false };
  }
}

/** How an ended swap ended, or null while it is still moving. */
export function endedText(swap) {
  switch (swap?.status) {
    case 'completed':
      return 'Swap complete.';
    case 'rejected':
      return 'Declined by the owner.';
    case 'cancelled':
      return 'Cancelled.';
    case 'declined_at_pickup':
      return `Declined at pickup. Reason: ${declineReasonText(swap.decline_reason)}.`;
    case 'expired':
      return 'Expired, no pickup agreed.';
    default:
      return null;
  }
}

/** Whether it's this person's turn ("either" means both). */
export function isMyTurn(swap, viewerRole) {
  return swap?.next_actor === viewerRole || swap?.next_actor === 'either';
}

/** The one line under the steps: whose turn it is. */
export function nextLine(swap, viewerRole, otherName = 'the other person') {
  const mine = isMyTurn(swap, viewerRole);
  switch (swap?.next_action) {
    case 'approve_or_decline':
      return mine
        ? 'Your turn. Approve or decline this request.'
        : `Waiting on ${otherName} to approve or decline.`;
    case 'suggest_pickup':
      return 'Your turn. Suggest a pickup time and place.';
    case 'respond_to_pickup':
      return mine
        ? 'Your turn. Accept or suggest another time.'
        : `Waiting on ${otherName} to answer your pickup suggestion.`;
    case 'confirm_or_decline_item':
      return mine
        ? "Your turn. Tap Got it when you have the item, or Doesn't match."
        : `Waiting on ${otherName} to confirm after pickup.`;
    default:
      return null;
  }
}

function stepClass(state) {
  if (state === 'done') return 'bg-ink border-ink';
  if (state === 'current') return 'bg-white border-ink border-2';
  return 'bg-white border-line';
}

function stepStates(swap) {
  const { reached, active } = trackerState(swap);
  return STEPS.map((_, i) => {
    if (i < reached) return 'done';
    if (i === reached) return active ? 'current' : 'done';
    return 'later';
  });
}

function Steps({ swap }) {
  const states = stepStates(swap);
  return (
    <ol className="grid grid-cols-4 gap-2" aria-label="Swap progress">
      {STEPS.map((label, i) => (
        <li
          key={label}
          className="flex flex-col gap-1.5"
          data-step-state={states[i]}
          aria-current={states[i] === 'current' ? 'step' : undefined}
        >
          <span className={`block h-2 w-full border rounded-none ${stepClass(states[i])}`} aria-hidden="true" />
          <span
            className={`microlabel ${states[i] === 'later' ? 'text-ink-faint' : 'text-ink'}`}
          >
            {label}
            <span className="sr-only">
              {states[i] === 'done' ? ', done' : states[i] === 'current' ? ', current step' : ''}
            </span>
          </span>
        </li>
      ))}
    </ol>
  );
}

function stop(handler, ...args) {
  return (e) => {
    e.stopPropagation();
    handler?.(...args);
  };
}

/** The button for the next action, when it's this person's turn. */
function NextButtons({ swap, viewerRole, handlers }) {
  if (!isMyTurn(swap, viewerRole)) return null;
  switch (swap.next_action) {
    case 'approve_or_decline':
      if (viewerRole !== 'owner') return null;
      return (
        <>
          <button type="button" onClick={stop(handlers.onApprove)} className="btn-primary px-6 py-2">
            Approve
          </button>
          <button type="button" onClick={stop(handlers.onReject)} className="btn-secondary px-6 py-2">
            Reject
          </button>
        </>
      );
    case 'suggest_pickup':
    case 'respond_to_pickup':
      if (!handlers.onOpenConversation) return null;
      return (
        <button
          type="button"
          onClick={stop(handlers.onOpenConversation)}
          disabled={handlers.openingConversation}
          className="btn-primary px-6 py-2 disabled:opacity-50"
        >
          {swap.next_action === 'suggest_pickup' ? 'Suggest pickup' : 'Answer suggestion'}
        </button>
      );
    case 'confirm_or_decline_item':
      if (viewerRole !== 'buyer') return null;
      return (
        <>
          <button type="button" onClick={stop(handlers.onGotIt)} className="btn-primary px-6 py-2">
            Got it
          </button>
          <button type="button" onClick={stop(handlers.onDoesntMatch)} className="btn-secondary px-6 py-2">
            Doesn&apos;t match
          </button>
        </>
      );
    default:
      return null;
  }
}

/**
 * The full tracker on a swap card. `details` sits between the steps and the
 * line (the pickup deadline and "Pickup time passed").
 */
export default function SwapTracker({ swap, viewerRole, otherName, details = null, ...handlers }) {
  if (!swap) return null;
  const ended = endedText(swap);
  const line = ended ? null : nextLine(swap, viewerRole, otherName);
  const buttons = ended ? null : <NextButtons swap={swap} viewerRole={viewerRole} handlers={handlers} />;
  return (
    <div className="mt-4 border-t border-line pt-4" data-testid="swap-tracker">
      <Steps swap={swap} />
      {details}
      {ended ? (
        <p className="mt-3 text-sm text-ink" data-testid="swap-tracker-ended">
          {ended}
        </p>
      ) : (
        line && (
          <p className="mt-3 text-sm text-ink" data-testid="swap-tracker-next">
            {line}
          </p>
        )
      )}
      {buttons && <div className="mt-3 flex flex-wrap gap-3">{buttons}</div>}
    </div>
  );
}

/** The one-line form, for the top of a conversation about an approved swap. */
export function CompactSwapTracker({ swap, viewerRole, otherName }) {
  if (!swap) return null;
  const states = stepStates(swap);
  const { reached } = trackerState(swap);
  const line = endedText(swap) || nextLine(swap, viewerRole, otherName);
  return (
    <div
      className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3 border-b border-line"
      data-testid="swap-tracker-compact"
    >
      <span className="inline-flex items-center gap-1" aria-hidden="true">
        {states.map((state, i) => (
          <span key={STEPS[i]} className={`block w-2.5 h-2.5 border rounded-none ${stepClass(state)}`} />
        ))}
      </span>
      <span className="microlabel text-ink">
        {STEPS[reached]}
        <span className="sr-only">, step {reached + 1} of {STEPS.length}</span>
      </span>
      {swap.overdue && <span className="microlabel text-ink">{PICKUP_TIME_PASSED}</span>}
      {line && <span className="text-sm text-ink-soft">{line}</span>}
      {/* Got it and Doesn't match are on the swap in My swaps, not in the chat */}
      {swap.next_action === 'confirm_or_decline_item' && isMyTurn(swap, viewerRole) && (
        <Link href="/profile?tab=swap-requests" className="microlabel text-ink underline underline-offset-4">
          Open My swaps
        </Link>
      )}
    </div>
  );
}
