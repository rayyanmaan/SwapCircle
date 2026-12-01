'use client';

import { Star } from '@/components/icons';

/**
 * RatingDisplay Component
 * 
 * Displays average rating and total count for a user.
 * Format: "X.X ⭐ (N ratings)" or "X.X ⭐ (1 rating)"
 */
export default function RatingDisplay({ averageRating, totalRatings }) {
  if (!averageRating || totalRatings === 0) {
    return (
      <span className="text-swapcircle-secondary text-sm">
        No ratings yet
      </span>
    );
  }

  const countText = totalRatings === 1
    ? '(1 rating)'
    : `(${totalRatings} ratings)`;

  return (
    <span className="text-swapcircle-secondary text-sm flex items-center gap-1">
      <span>{averageRating.toFixed(1)}</span>
      <Star filled className="w-3.5 h-3.5 inline-block" />
      <span>{countText}</span>
    </span>
  );
}

