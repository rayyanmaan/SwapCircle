'use client';

import { Star } from '@/components/icons';

/**
 * RatingDisplay Component
 * 
 * Displays a user's average stars and how many swap reviews it comes from.
 * Format: "X.X (N reviews)" or "X.X (1 review)"
 */
export default function RatingDisplay({ averageRating, totalRatings }) {
  if (!averageRating || totalRatings === 0) {
    return (
      <span className="text-swapcircle-secondary text-sm">
        No reviews yet
      </span>
    );
  }

  const countText = totalRatings === 1
    ? '(1 review)'
    : `(${totalRatings} reviews)`;

  return (
    <span className="text-swapcircle-secondary text-sm flex items-center gap-1">
      <span>{averageRating.toFixed(1)}</span>
      <Star filled className="w-3.5 h-3.5 inline-block" />
      <span>{countText}</span>
    </span>
  );
}

