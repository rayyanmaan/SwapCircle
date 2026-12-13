'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { conversationsAPI } from '@/services/api';
import { useAuth } from '@/contexts/AuthContext';
import { useUnreadMessages } from '@/contexts/NotificationContext';
import { displayName } from '@/utils/credits';
import { formatChatTime } from '@/utils/chatTime';
import ReportModal from './ReportModal';
import { Avatar, ItemThumb, DELETED_ITEM_TEXT } from './MessagesInbox';

export const MESSAGE_MAX_LENGTH = 1000;
const POLL_MS = 5000;

function newClientMessageId() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) return crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

/** Append messages we don't already have, keeping oldest-to-newest order. */
function mergeMessages(current, incoming) {
  if (!incoming?.length) return current;
  const seen = new Set(current.map((m) => m.id));
  const fresh = incoming.filter((m) => !seen.has(m.id));
  if (!fresh.length) return current;
  return [...current, ...fresh].sort((a, b) =>
    String(a.created_at).localeCompare(String(b.created_at))
  );
}

export default function ConversationView({ conversationId }) {
  const { user } = useAuth();
  const { refresh: refreshUnread } = useUnreadMessages();
  const [conversation, setConversation] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [loadError, setLoadError] = useState(null);
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState(null);
  const [showReport, setShowReport] = useState(false);
  const [reported, setReported] = useState(false);
  // Where the next check for new messages starts: the newest message fetched
  // from the server. A message we just sent is shown straight away but does
  // not move this, so a message that arrived before it still gets fetched.
  const lastFetchedRef = useRef(null);
  // The id of the message being sent; reused if Send is retried after an error
  const pendingSendRef = useRef({ text: null, id: null });
  const endRef = useRef(null);
  // The header refresh changes identity on each render; keep the latest in a
  // ref so the 5-second poll below isn't restarted by it.
  const refreshUnreadRef = useRef(refreshUnread);
  refreshUnreadRef.current = refreshUnread;

  // Read only up to the newest message fetched, never past it
  const markRead = useCallback(async () => {
    if (!lastFetchedRef.current) return;
    try {
      await conversationsAPI.markRead(conversationId, lastFetchedRef.current);
      await refreshUnreadRef.current();
    } catch (err) {
      console.error('Error marking conversation read:', err);
    }
  }, [conversationId]);

  // Initial load: the conversation, its messages, then mark it read
  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      setNotFound(false);
      setLoadError(null);
      try {
        const [conv, msgs] = await Promise.all([
          conversationsAPI.get(conversationId),
          conversationsAPI.getMessages(conversationId),
        ]);
        if (cancelled) return;
        if (!conv) {
          setNotFound(true);
          return;
        }
        const list = Array.isArray(msgs) ? msgs : [];
        setConversation(conv);
        setMessages(list);
        lastFetchedRef.current = list.length ? list[list.length - 1].created_at : null;
        markRead();
      } catch (err) {
        if (cancelled) return;
        if (/not found/i.test(err.message || '')) {
          setNotFound(true);
        } else {
          setLoadError(err.message || 'Could not load this conversation');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    load();
    return () => {
      cancelled = true;
    };
  }, [conversationId, markRead]);

  // While open, check for new messages every 5 seconds
  useEffect(() => {
    if (!conversation) return undefined;
    const interval = setInterval(async () => {
      try {
        const fresh = await conversationsAPI.getMessages(conversationId, lastFetchedRef.current);
        if (Array.isArray(fresh) && fresh.length) {
          lastFetchedRef.current = fresh[fresh.length - 1].created_at;
          setMessages((prev) => mergeMessages(prev, fresh));
          if (fresh.some((m) => m.sender_id !== user?.id)) {
            markRead();
          }
        }
      } catch (err) {
        console.error('Error checking for new messages:', err);
      }
    }, POLL_MS);
    return () => clearInterval(interval);
  }, [conversation, conversationId, user?.id, markRead]);

  // Keep the newest message in view
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: 'end' });
  }, [messages.length]);

  const canSend = draft.trim().length > 0 && !sending;

  const send = async () => {
    if (!canSend) return;
    setSending(true);
    setSendError(null);
    const text = draft.trim();
    // Retrying the same text reuses its id, so it can't be stored twice
    if (pendingSendRef.current.text !== text) {
      pendingSendRef.current = { text, id: newClientMessageId() };
    }
    try {
      const message = await conversationsAPI.send(conversationId, text, pendingSendRef.current.id);
      setMessages((prev) => mergeMessages(prev, [message]));
      pendingSendRef.current = { text: null, id: null };
      setDraft('');
    } catch (err) {
      setSendError(err.message || 'Could not send your message. Please try again.');
    } finally {
      setSending(false);
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    send();
  };

  const handleKeyDown = (e) => {
    // Enter sends; Shift+Enter adds a new line
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  };

  if (loading) {
    return (
      <section className="max-w-3xl mx-auto px-4 sm:px-6 py-10">
        <p className="microlabel text-ink-faint">Loading conversation...</p>
      </section>
    );
  }

  if (notFound || loadError) {
    return (
      <section className="max-w-3xl mx-auto px-4 sm:px-6 py-10 space-y-4">
        <p role="alert" className="text-ink">
          {notFound ? 'This conversation could not be found.' : loadError}
        </p>
        <Link href="/messages" className="microlabel text-ink underline">
          Back to messages
        </Link>
      </section>
    );
  }

  const other = conversation.other_user;
  const otherName = displayName(other, 'Unknown');
  const item = conversation.item;

  return (
    <section className="max-w-3xl mx-auto px-4 sm:px-6 py-8 md:py-10">
      <Link href="/messages" className="microlabel text-ink-soft hover:text-ink">
        &larr; Messages
      </Link>

      <div className="mt-4 border border-line bg-white">
        {/* Conversation header: who, which item, report */}
        <header className="flex items-start gap-4 p-4 border-b border-line">
          <ItemThumb item={item} size="w-12 h-12" />
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2">
              <Avatar user={other} />
              <h1 className="font-display uppercase text-lg tracking-tight text-ink truncate">
                {otherName}
              </h1>
            </div>
            {item ? (
              <Link
                href={`/product/${item.id}`}
                className="mt-1 block text-sm text-ink-soft hover:text-ink truncate"
              >
                {item.title}
              </Link>
            ) : (
              <p className="mt-1 text-sm text-ink-soft">{DELETED_ITEM_TEXT}</p>
            )}
          </div>
          <button
            type="button"
            onClick={() => setShowReport(true)}
            className="microlabel text-ink-soft hover:text-err"
          >
            {reported ? 'Reported' : 'Report'}
          </button>
        </header>

        {/* Messages, oldest to newest */}
        <ol aria-label="Messages" className="p-4 space-y-3 min-h-[240px] max-h-[60vh] overflow-y-auto">
          {messages.length === 0 && (
            <li className="text-sm text-ink-faint">
              No messages yet. Say hello and ask about the item.
            </li>
          )}
          {messages.map((m) => {
            const mine = m.sender_id === user?.id;
            return (
              <li key={m.id} className={`flex ${mine ? 'justify-end' : 'justify-start'}`}>
                <div
                  className={`max-w-[80%] px-3 py-2 border ${
                    mine ? 'bg-ink text-paper border-ink' : 'bg-white text-ink border-line'
                  }`}
                >
                  {/* Plain text only: React escapes it, never rendered as HTML */}
                  <p className="text-sm whitespace-pre-wrap break-words">{m.body}</p>
                  <p className={`microlabel mt-1 ${mine ? 'text-paper/70' : 'text-ink-faint'}`}>
                    <span className="sr-only">{mine ? 'You, ' : `${otherName}, `}</span>
                    {formatChatTime(m.created_at)}
                  </p>
                </div>
              </li>
            );
          })}
          <li ref={endRef} aria-hidden="true" />
        </ol>

        {/* Compose */}
        <form onSubmit={handleSubmit} className="border-t border-line p-4">
          <label htmlFor="message-body" className="sr-only">
            Message
          </label>
          <textarea
            id="message-body"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={handleKeyDown}
            maxLength={MESSAGE_MAX_LENGTH}
            rows={2}
            placeholder="Write a message"
            className="w-full rounded-none border border-line bg-white px-3 py-2 text-sm text-ink focus:outline-none focus:border-ink resize-none"
          />
          {sendError && (
            <p role="alert" className="mt-2 text-sm text-err">
              {sendError}
            </p>
          )}
          <div className="mt-2 flex items-center justify-between gap-4">
            <span className="microlabel text-ink-faint">
              {draft.length}/{MESSAGE_MAX_LENGTH}
            </span>
            <button type="submit" disabled={!canSend} className="btn-primary px-6 py-2 disabled:opacity-50">
              {sending ? 'Sending...' : 'Send'}
            </button>
          </div>
        </form>
      </div>

      <ReportModal
        isOpen={showReport}
        targetType="user"
        targetId={other?.id}
        onClose={(info) => {
          setShowReport(false);
          if (info?.success) setReported(true);
        }}
      />
    </section>
  );
}
