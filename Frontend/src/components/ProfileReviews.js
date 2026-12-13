'use client';

import { useEffect, useState } from 'react';
import { ratingAPI } from '@/services/api';
import { getImageUrl } from '@/utils/itemParser';
import { Star } from '@/components/icons';

/** "Dec 2026" from a review's created_at (stored in UTC). */
export function reviewMonth(createdAt) {
  if (!createdAt) return '';
  const iso = /[zZ]|[+-]\d\d:?\d\d$/.test(createdAt) ? createdAt : `${createdAt}Z`;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleDateString('en-US', { month: 'short', year: 'numeric', timeZone: 'UTC' });
}

function Stars({ value, className = 'w-4 h-4' }) {
  return (
    <span className="inline-flex text-ink" role="img" aria-label={`${value} out of 5 stars`}>
      {[1, 2, 3, 4, 5].map((n) => (
        <Star key={n} filled={n <= Math.round(value)} className={className} />
      ))}
    </span>
  );
}

function ReviewerPhoto({ reviewer }) {
  const name = reviewer?.full_name || reviewer?.username || '?';
  const src = reviewer?.profile_pic ? getImageUrl({ url: reviewer.profile_pic }) : null;
  return (
    <span className="w-10 h-10 flex-shrink-0 border border-line bg-swapcircle-alt flex items-center justify-center overflow-hidden rounded-none">
      {src ? (
        <img src={src} alt="" className="w-full h-full object-cover" />
      ) : (
        <span className="font-display text-ink" aria-hidden="true">
          {name[0].toUpperCase()}
        </span>
      )}
    </span>
  );
}

/**
 * The profile's Reviews section: average stars and number of reviews (from
 * swap reviews only), then the 10 most recent reviews, newest first.
 */
export default function ProfileReviews({ userId, averageRating, totalRatings }) {
  const [reviews, setReviews] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!userId) return undefined;
    let cancelled = false;
    setLoading(true);
    ratingAPI
      .getUserReviews(userId, 10)
      .then((data) => {
        if (!cancelled) setReviews(Array.isArray(data) ? data : []);
      })
      .catch((err) => {
        console.error('Error fetching reviews:', err);
        if (!cancelled) setReviews([]);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [userId]);

  const count = Number(totalRatings) || 0;

  return (
    <section aria-labelledby="profile-reviews-heading" className="bg-surface border border-line rounded-none p-6 md:p-8 mb-6">
      <div className="flex flex-wrap items-baseline justify-between gap-3 mb-4">
        <h2 id="profile-reviews-heading" className="font-display uppercase text-xl tracking-tight">
          Reviews
        </h2>
        {count > 0 && averageRating ? (
          <p className="flex items-center gap-2 text-sm text-ink" data-testid="reviews-summary">
            <span className="font-display text-lg">{Number(averageRating).toFixed(1)}</span>
            <Stars value={averageRating} />
            <span className="microlabel text-ink-faint">
              {count === 1 ? '1 review' : `${count} reviews`}
            </span>
          </p>
        ) : null}
      </div>

      {loading ? (
        <p className="text-sm text-ink-soft">Loading reviews...</p>
      ) : reviews.length === 0 ? (
        <p className="text-sm text-ink-soft">No reviews yet.</p>
      ) : (
        <ul className="divide-y divide-line border-t border-line">
          {reviews.map((review) => {
            const name = review.reviewer?.full_name || review.reviewer?.username || 'Someone';
            return (
              <li key={review.id} className="py-4 flex gap-3">
                <ReviewerPhoto reviewer={review.reviewer} />
                <div className="flex-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mb-1">
                    {review.reviewer?.username ? (
                      <a href={`/profile/${review.reviewer.username}`} className="text-sm text-ink hover:underline">
                        {name}
                      </a>
                    ) : (
                      <span className="text-sm text-ink">{name}</span>
                    )}
                    <Stars value={review.stars} className="w-3.5 h-3.5" />
                    <span className="microlabel text-ink-faint">{reviewMonth(review.created_at)}</span>
                  </div>
                  {review.text && (
                    // Plain text: React escapes it, and line breaks are kept.
                    <p className="text-sm text-ink-soft whitespace-pre-line break-words">{review.text}</p>
                  )}
                  {review.item_title && (
                    <p className="microlabel text-ink-faint mt-1">{review.item_title}</p>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
