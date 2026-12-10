'use client';

import { useEffect, useState } from 'react';
import { userAPI } from '@/services/api';
import { getImageUrl } from '@/utils/itemParser';
import { Garment } from '@/components/icons';

/** "Jan 2027" from a swap's completed_at. Read from the date as written, so
 * the month never shifts with the viewer's time zone. */
export function swapMonth(completedAt) {
  const match = /^(\d{4})-(\d{2})/.exec(String(completedAt || ''));
  if (!match) return '';
  const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, 1));
  return date.toLocaleDateString('en-US', { month: 'short', year: 'numeric', timeZone: 'UTC' });
}

/** "12 completed swaps" / "1 completed swap". Nothing when there are none. */
export function CompletedSwapsLine({ count }) {
  const n = Number(count) || 0;
  if (n <= 0) return null;
  return (
    <p className="microlabel text-ink-soft mb-2" data-testid="profile-completed-swaps">
      {n === 1 ? '1 completed swap' : `${n} completed swaps`}
    </p>
  );
}

function ItemPhoto({ url }) {
  return (
    <span className="w-12 h-12 flex-shrink-0 border border-line bg-swapcircle-alt flex items-center justify-center overflow-hidden rounded-none">
      {url ? (
        <img src={getImageUrl({ url })} alt="" className="w-full h-full object-cover" />
      ) : (
        <Garment className="w-5 h-5 text-ink-faint" aria-hidden="true" />
      )}
    </span>
  );
}

/**
 * The profile's Swap history section: up to 10 recent completed swaps, each
 * with the item, whether this person gave or got it, and the month. Hidden
 * when they have no completed swaps.
 */
export default function ProfileSwapHistory({ userId, completedSwaps }) {
  const [swaps, setSwaps] = useState([]);
  const [loading, setLoading] = useState(true);
  const count = Number(completedSwaps) || 0;

  useEffect(() => {
    if (!userId || count <= 0) return undefined;
    let cancelled = false;
    setLoading(true);
    userAPI
      .getUserSwapHistory(userId, 10)
      .then((data) => {
        if (!cancelled) setSwaps(Array.isArray(data) ? data : []);
      })
      .catch((err) => {
        console.error('Error fetching swap history:', err);
        if (!cancelled) setSwaps([]);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [userId, count]);

  if (count <= 0) return null;

  return (
    <section
      aria-labelledby="profile-swap-history-heading"
      className="bg-surface border border-line rounded-none p-6 md:p-8 mb-6"
    >
      <h2 id="profile-swap-history-heading" className="font-display uppercase text-xl tracking-tight mb-4">
        Swap history
      </h2>

      {loading ? (
        <p className="text-sm text-ink-soft">Loading swap history...</p>
      ) : swaps.length === 0 ? (
        <p className="text-sm text-ink-soft">Swap history isn&apos;t available right now.</p>
      ) : (
        <ul className="divide-y divide-line border-t border-line">
          {swaps.map((swap) => {
            const title = swap.item_title || 'Removed item';
            const month = swapMonth(swap.completed_at);
            return (
              <li key={swap.id} className="py-3 flex items-center gap-3">
                <ItemPhoto url={swap.item_image_url} />
                <p className="text-sm text-ink min-w-0 break-words">
                  {swap.item_id && swap.item_title ? (
                    <a href={`/product/${swap.item_id}`} className="hover:underline">
                      {title}
                    </a>
                  ) : (
                    title
                  )}
                  , {swap.role === 'gave' ? 'gave' : 'got'}
                  {month ? `, ${month}` : ''}
                </p>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
