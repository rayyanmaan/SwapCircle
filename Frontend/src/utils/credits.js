/**
 * Credit wording helpers, so swap copy reads "3 credits" / "1 credit"
 * rather than "3.0 credits".
 */

export function formatCredits(amount) {
  const value = Number(amount);
  if (!Number.isFinite(value)) return String(amount ?? 0);
  return Number.isInteger(value) ? String(value) : String(Number(value.toFixed(2)));
}

/** "3 credits", "1 credit" */
export function creditsPhrase(amount) {
  const text = formatCredits(amount);
  return `${text} ${Number(amount) === 1 ? 'credit' : 'credits'}`;
}

/** The name we show for a user: full name, then username. */
export function displayName(user, fallback = 'Someone') {
  return user?.full_name || user?.username || fallback;
}
