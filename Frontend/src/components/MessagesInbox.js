'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { conversationsAPI } from '@/services/api';
import { getImageUrl } from '@/utils/itemParser';
import { displayName } from '@/utils/credits';
import { formatChatTime } from '@/utils/chatTime';
import { Garment } from '@/components/icons';

export const DELETED_ITEM_TEXT = 'This item is no longer listed.';

/** Square avatar: the person's photo, or their initial. */
export function Avatar({ user, size = 'w-6 h-6', textSize = 'text-[11px]' }) {
  const name = displayName(user, '?');
  if (user?.profile_pic) {
    return (
      <img
        src={getImageUrl({ url: user.profile_pic })}
        alt=""
        className={`${size} object-cover border border-line flex-shrink-0`}
      />
    );
  }
  return (
    <span
      aria-hidden="true"
      className={`${size} ${textSize} inline-flex items-center justify-center bg-ink text-paper font-mono uppercase flex-shrink-0`}
    >
      {name.charAt(0)}
    </span>
  );
}

/** The item's photo, or a garment glyph when there is none (or it was deleted). */
export function ItemThumb({ item, size = 'w-14 h-14' }) {
  if (item?.image) {
    return (
      <img
        src={getImageUrl(item.image)}
        alt={item.title || 'Item'}
        className={`${size} object-cover border border-line flex-shrink-0`}
      />
    );
  }
  return (
    <span
      aria-hidden="true"
      className={`${size} inline-flex items-center justify-center border border-line bg-white text-ink-faint flex-shrink-0`}
    >
      <Garment className="w-6 h-6" />
    </span>
  );
}

export default function MessagesInbox() {
  const [conversations, setConversations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    const load = async (initial) => {
      try {
        const data = await conversationsAPI.list();
        if (!cancelled) {
          setConversations(Array.isArray(data) ? data : []);
          setError(null);
        }
      } catch (err) {
        if (!cancelled && initial) setError(err.message || 'Could not load your messages');
      } finally {
        if (!cancelled && initial) setLoading(false);
      }
    };
    load(true);
    // Keep the list fresh on the same 5-second rhythm as the header count
    const interval = setInterval(() => load(false), 5000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  return (
    <section className="max-w-3xl mx-auto px-4 sm:px-6 py-10 md:py-14">
      <h1 className="font-display uppercase text-3xl md:text-4xl tracking-tight text-ink mb-8">
        Messages
      </h1>

      {loading ? (
        <p className="microlabel text-ink-faint">Loading messages...</p>
      ) : error ? (
        <p role="alert" className="p-4 bg-err-wash border border-err/30 text-err text-sm">
          {error}
        </p>
      ) : conversations.length === 0 ? (
        <p className="border border-line bg-white p-8 text-ink-soft text-sm">
          No messages yet. Ask an owner about an item to start a chat.
        </p>
      ) : (
        <ul className="border border-line bg-white divide-y divide-line">
          {conversations.map((c) => {
            const unread = c.unread_count > 0;
            const name = displayName(c.other_user, 'Unknown');
            return (
              <li key={c.id}>
                <Link
                  href={`/messages/${c.id}`}
                  className="flex items-start gap-4 p-4 hover:bg-paper transition-colors"
                >
                  <ItemThumb item={c.item} />
                  <div className="flex-1 min-w-0">
                    <div className="flex items-baseline justify-between gap-3">
                      <p className={`truncate text-sm ${unread ? 'font-semibold text-ink' : 'text-ink'}`}>
                        {c.item?.title || DELETED_ITEM_TEXT}
                      </p>
                      <span className="microlabel text-ink-faint whitespace-nowrap">
                        {formatChatTime(c.last_message_at || c.created_at)}
                      </span>
                    </div>
                    <div className="mt-1 flex items-center gap-2">
                      <Avatar user={c.other_user} size="w-5 h-5" textSize="text-[10px]" />
                      <span className="microlabel text-ink-soft truncate">{name}</span>
                    </div>
                    <div className="mt-2 flex items-center justify-between gap-3">
                      <p className={`truncate text-sm ${unread ? 'text-ink' : 'text-ink-soft'}`}>
                        {c.last_message_preview || 'No messages yet'}
                      </p>
                      {unread && (
                        <span className="inline-flex items-center gap-1.5 flex-shrink-0">
                          <span aria-hidden="true" className="w-2 h-2 bg-ink" />
                          <span className="microlabel text-ink">Unread</span>
                        </span>
                      )}
                    </div>
                  </div>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
