/**
 * Pickup deadline wording. An approved swap must have a pickup agreed by
 * `pickup_by`, or it expires and the buyer is refunded.
 */
import { creditsPhrase } from '@/utils/credits';

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const DAY_MS = 24 * 60 * 60 * 1000;

/** Parse a server time. Extra fraction digits (microseconds) are trimmed. */
export function parseServerTime(value) {
  if (!value) return null;
  const date = new Date(String(value).replace(/(\.\d{3})\d+/, '$1'));
  return Number.isNaN(date.getTime()) ? null : date;
}

/** "Thu 14 Jan" */
export function formatPickupDate(value) {
  const date = value instanceof Date ? value : parseServerTime(value);
  if (!date) return '';
  return `${WEEKDAYS[date.getDay()]} ${date.getDate()} ${MONTHS[date.getMonth()]}`;
}

/** "Thu 14 Jan, 2:00 PM" */
export function formatPickupTime(value) {
  const date = value instanceof Date ? value : parseServerTime(value);
  if (!date) return '';
  const hours = date.getHours();
  const hour12 = hours % 12 || 12;
  const minutes = String(date.getMinutes()).padStart(2, '0');
  return `${formatPickupDate(date)}, ${hour12}:${minutes} ${hours < 12 ? 'AM' : 'PM'}`;
}

/** "Thu 14 Jan, 2:00 PM, Library entrance" */
export function pickupLine(time, spot) {
  return `${formatPickupTime(time)}, ${spot}`;
}

/** "Pickup agreed: Thu 14 Jan, 2:00 PM, Library entrance" once a pickup is accepted. */
export function pickupAgreedText(swap) {
  if (!swap?.pickup_time || !swap?.pickup_spot) return null;
  return `Pickup agreed: ${pickupLine(swap.pickup_time, swap.pickup_spot)}`;
}

/** Whole days left, rounded up, so anything under 24 hours is 1 day. */
export function daysLeft(pickupBy, now = new Date()) {
  const date = parseServerTime(pickupBy);
  if (!date) return null;
  const ms = date.getTime() - now.getTime();
  return ms <= 0 ? 0 : Math.ceil(ms / DAY_MS);
}

/** "Agree a pickup by Thu 14 Jan" */
export function agreePickupByText(pickupBy) {
  return `Agree a pickup by ${formatPickupDate(pickupBy)}`;
}

/** "1 day left to agree a pickup", "3 days left to agree a pickup" */
export function countdownText(pickupBy, now = new Date()) {
  const days = daysLeft(pickupBy, now);
  if (days === null || days <= 0) return null;
  return `${days} ${days === 1 ? 'day' : 'days'} left to agree a pickup`;
}

/** Whether an approved swap still needs a pickup agreed before its deadline. */
export function needsPickupAgreed(swap) {
  return swap?.status === 'approved' && !swap.pickup_time && Boolean(swap.pickup_by);
}

export const PICKUP_TIME_PASSED = 'Pickup time passed';

/** How an expired swap ended, for the buyer or the owner. */
export function expiredText(swap, isOwner) {
  if (isOwner) {
    return 'This swap expired because no pickup was agreed. Your item is listed again.';
  }
  const amount = swap?.credits_required;
  return `This swap expired because no pickup was agreed. Your ${creditsPhrase(amount)} ${
    Number(amount) === 1 ? 'is' : 'are'
  } back.`;
}
