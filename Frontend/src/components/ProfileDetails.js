'use client';

import { Check } from '@/components/icons';
import { swapMonth } from './ProfileSwapHistory';

/**
 * New-member profile details: facts the app has checked or recorded, so a
 * profile with no swaps yet still says something. Shown under the name on
 * every profile. Only the email is described as verified.
 */

/** "Jan 2027" from joined_at, read from the date as written. */
export function joinedMonth(joinedAt) {
  return swapMonth(joinedAt);
}

function itemsListedText(count) {
  const n = Number(count) || 0;
  return n === 1 ? '1 item listed' : `${n} items listed`;
}

export default function ProfileDetails({ emailVerified = false, joinedAt = null, completedSwaps = 0, itemsListed = 0 }) {
  const swaps = Number(completedSwaps) || 0;
  const joined = joinedMonth(joinedAt);
  return (
    <ul
      aria-label="Member details"
      className="flex flex-wrap items-center gap-x-4 gap-y-1 mb-2 microlabel text-ink-soft"
    >
      {emailVerified && (
        <li className="inline-flex items-center gap-1" data-testid="profile-email-verified">
          <Check className="w-3.5 h-3.5" />
          Email verified
        </li>
      )}
      {joined && <li data-testid="profile-joined">Joined {joined}</li>}
      {swaps > 0 ? (
        <li data-testid="profile-completed-swaps">
          {swaps === 1 ? '1 completed swap' : `${swaps} completed swaps`}
        </li>
      ) : (
        <li data-testid="profile-new-member">New member</li>
      )}
      <li data-testid="profile-items-listed">{itemsListedText(itemsListed)}</li>
    </ul>
  );
}
