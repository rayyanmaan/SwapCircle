/**
 * Reasons a buyer can give for turning an item down at pickup.
 * `value` is what the backend stores; `label` is the option text;
 * `inSentence` reads after "Reason: " ("Reason: wrong size.").
 */
export const DECLINE_REASONS = [
  { value: 'damaged', label: 'Stained or damaged', inSentence: 'stained or damaged' },
  { value: 'wrong_size', label: 'Wrong size', inSentence: 'wrong size' },
  { value: 'not_as_pictured', label: 'Not as pictured', inSentence: 'not as pictured' },
  { value: 'other', label: 'Something else', inSentence: 'something else' },
];

export const DECLINE_NOTE_MAX_LENGTH = 300;

export function declineReasonText(value) {
  return DECLINE_REASONS.find((r) => r.value === value)?.inSentence || 'not given';
}
