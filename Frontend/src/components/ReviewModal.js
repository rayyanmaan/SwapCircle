'use client';

import { useEffect, useId, useState } from 'react';
import { ratingAPI } from '@/services/api';
import { Star } from '@/components/icons';

export const REVIEW_TEXT_MAX_LENGTH = 300;

const STAR_VALUES = [1, 2, 3, 4, 5];

/**
 * The review prompt after a completed swap: 1 to 5 stars and an optional
 * comment of up to 300 characters. Follows the ConfirmationModal pattern:
 * backdrop, title, body, two buttons.
 *
 * onReviewed(review) runs once the review is posted. If the swap was already
 * reviewed (409), it runs with { alreadyReviewed: true } so the caller can
 * stop offering it.
 */
export default function ReviewModal({ isOpen, swapRequestId, otherName, onClose, onReviewed }) {
  const [stars, setStars] = useState(0);
  const [text, setText] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const titleId = useId();
  const textId = useId();
  const countId = useId();

  // Start fresh each time the prompt opens
  useEffect(() => {
    if (isOpen) {
      setStars(0);
      setText('');
      setError(null);
      setLoading(false);
    }
  }, [isOpen, swapRequestId]);

  if (!isOpen) return null;

  const canSubmit = stars >= 1 && !loading;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!canSubmit) return;
    setLoading(true);
    setError(null);
    try {
      const review = await ratingAPI.createReview({ swapRequestId, stars, text });
      onReviewed?.(review);
    } catch (err) {
      if (err?.status === 409) {
        onReviewed?.({ alreadyReviewed: true });
        return;
      }
      setError(err?.message || 'Could not post your review. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="modal-backdrop fixed inset-0 flex items-center justify-center z-50 p-4">
      <form
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onSubmit={handleSubmit}
        className="bg-surface rounded-none border border-line shadow-float animate-fade-in p-6 md:p-8 max-w-md w-full"
      >
        <h2 id={titleId} className="font-display uppercase text-xl tracking-tight mb-6">
          How was your swap with {otherName || 'them'}?
        </h2>

        <div role="radiogroup" aria-label="Stars" className="flex gap-1 mb-6">
          {STAR_VALUES.map((value) => (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={stars === value}
              aria-label={value === 1 ? '1 star' : `${value} stars`}
              onClick={() => setStars(value)}
              className="p-1 text-ink rounded-none focus:outline-none focus-visible:ring-1 focus-visible:ring-ink"
            >
              <Star filled={value <= stars} className="w-8 h-8" />
            </button>
          ))}
        </div>

        <label htmlFor={textId} className="sr-only">
          Comment
        </label>
        <textarea
          id={textId}
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={REVIEW_TEXT_MAX_LENGTH}
          rows={3}
          aria-describedby={countId}
          placeholder="Anything others should know? (optional)"
          className="w-full rounded-none border border-line bg-white px-3 py-2 text-sm text-ink focus:outline-none focus:border-ink"
        />
        <p id={countId} className="microlabel text-ink-faint mt-1 mb-6 text-right">
          {text.length}/{REVIEW_TEXT_MAX_LENGTH}
        </p>

        {error && (
          <p role="alert" className="mb-4 p-3 bg-err-wash border border-err/30 text-err text-sm">
            {error}
          </p>
        )}

        <div className="flex gap-3">
          <button
            type="button"
            onClick={onClose}
            disabled={loading}
            className="btn-secondary flex-1 py-2.5 px-4 disabled:opacity-50"
          >
            Not now
          </button>
          <button
            type="submit"
            disabled={!canSubmit}
            className="btn-primary flex-1 py-2.5 px-4 disabled:opacity-50"
          >
            {loading ? 'Posting...' : 'Post review'}
          </button>
        </div>
      </form>
    </div>
  );
}
