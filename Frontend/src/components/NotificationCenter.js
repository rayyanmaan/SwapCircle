'use client';

import { useState, useRef, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { useNotifications } from '@/contexts/NotificationContext';
import { Check, Close, Bell } from '@/components/icons';

/**
 * NotificationCenter Component
 * 
 * A notification bell icon with dropdown showing all notifications.
 * Displays unread count badge and allows marking notifications as read.
 */
export default function NotificationCenter() {
  const { notifications, unreadCount, markAsRead, markAllAsRead, clearNotification } = useNotifications();
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef(null);
  const router = useRouter();

  const getProfileTabForEvent = (eventType) => {
    switch (eventType) {
      case 'new_request':
        return 'swap-requests';
      case 'approved':
        // Credit hold: an approved swap waits for the buyer's Got it on the
        // Swap requests tab; it only reaches History once completed.
        return 'swap-requests';
      case 'swap_completed':
        return 'history';
      case 'review_prompt':
        return 'history';
      case 'declined_at_pickup':
        // The decline and its reason are kept in History for both people.
        return 'history';
      case 'rejected':
        return 'swap-requests';
      case 'swap_expired':
        // Pickup deadline: an expired swap and how it ended are in History.
        return 'history';
      case 'pickup_overdue':
        // The buyer finishes an overdue pickup with Got it or Doesn't match.
        return 'swap-requests';
      default:
        return 'listings';
    }
  };

  // Pickup card and pickup reminder notifications open the conversation they're about.
  const PICKUP_CONVERSATION_EVENTS = ['pickup_suggested', 'pickup_accepted', 'pickup_reminder'];

  const handleNotificationClick = (notification) => {
    markAsRead(notification.id);
    setIsOpen(false);
    if (
      PICKUP_CONVERSATION_EVENTS.includes(notification.event_type) &&
      notification.conversation_id
    ) {
      router.push(`/messages/${notification.conversation_id}`);
      return;
    }
    // Size migration notices open the item's edit page to pick a listed size.
    if (notification.event_type === 'size_update_needed' && notification.item_id) {
      router.push(`/product/${notification.item_id}/edit`);
      return;
    }
    // A review prompt opens History with that swap's review prompt open.
    if (notification.event_type === 'review_prompt' && notification.request_id) {
      router.push(`/profile?tab=history&review=${encodeURIComponent(notification.request_id)}`);
      return;
    }
    const tab = getProfileTabForEvent(notification.event_type);
    router.push(`/profile?tab=${tab}`);
  };

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target)) {
        setIsOpen(false);
      }
    };

    if (isOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }

    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [isOpen]);

  const formatTime = (timestamp) => {
    if (!timestamp) return 'Just now';
    
    const date = new Date(timestamp);
    const now = new Date();
    const diffMs = now - date;
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);

    if (diffMins < 1) return 'Just now';
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays < 7) return `${diffDays}d ago`;
    
    return date.toLocaleDateString();
  };

  const getNotificationIcon = (type) => {
    switch (type) {
      case 'success':
        return <Check className="w-5 h-5" />;
      case 'error':
        return <Close className="w-5 h-5" />;
      case 'info':
      default:
        return 'ℹ';
    }
  };

  const getNotificationColor = (type) => {
    switch (type) {
      case 'success':
        return 'text-ok';
      case 'error':
        return 'text-err';
      case 'info':
      default:
        return 'text-accent';
    }
  };

  return (
    <div className="relative" ref={dropdownRef}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="relative p-2 rounded-full text-ink-soft hover:text-ink hover:bg-paper transition-colors cursor-pointer"
        aria-label="Notifications"
      >
        <svg
          className="w-6 h-6"
          fill="none"
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeWidth="2"
          viewBox="0 0 24 24"
          stroke="currentColor"
        >
          <path d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9" />
        </svg>
        {unreadCount > 0 && (
          <span className="absolute top-0.5 right-0.5 flex items-center justify-center min-w-4 h-4 px-1 font-mono text-[10px] font-medium text-white bg-accent rounded-full">
            {unreadCount > 9 ? '9+' : unreadCount}
          </span>
        )}
      </button>

      {isOpen && (
        <div className="absolute right-0 mt-2 w-80 bg-surface border border-line rounded-2xl shadow-float z-50 max-h-96 overflow-hidden flex flex-col">
          {/* Header */}
          <div className="px-4 py-3 border-b border-line flex items-center justify-between">
            <h3 className="text-base tracking-tight text-ink">
              Notifications
            </h3>
            {unreadCount > 0 && (
              <button
                onClick={markAllAsRead}
                className="text-xs font-medium text-accent hover:text-accent-deep hover:underline transition-colors"
              >
                Mark all as read
              </button>
            )}
          </div>

          {/* Notifications List */}
          <div className="overflow-y-auto flex-1">
            {notifications.length === 0 ? (
              <div className="px-4 py-8 text-center text-sm text-ink-faint">
                <div aria-hidden="true" className="flex items-center justify-center mb-2"><Bell className="w-8 h-8 text-ink-faint" /></div>
                No notifications
              </div>
            ) : (
              <div className="divide-y divide-line">
                {notifications.map((notification) => (
                  <div
                    key={notification.id}
                    onClick={() => handleNotificationClick(notification)}
                    className={`px-4 py-3 hover:bg-paper transition-colors cursor-pointer ${
                      !notification.read ? 'bg-accent-wash/50' : 'bg-surface'
                    }`}
                  >
                    <div className="flex items-start justify-between">
                      <div className="flex-1 min-w-0">
                        <div className="flex items-start gap-2">
                          <span className={`text-lg ${getNotificationColor(notification.type)}`}>
                            {getNotificationIcon(notification.type)}
                          </span>
                          <div className="flex-1 min-w-0">
                            <p className="text-sm text-ink">
                              {notification.message}
                            </p>
                            <p className="microlabel text-ink-faint mt-1">
                              {formatTime(notification.timestamp)}
                            </p>
                          </div>
                        </div>
                      </div>
                      <div className="flex items-center gap-2 ml-2">
                        {!notification.read && (
                          <div className="w-2 h-2 bg-accent rounded-full"></div>
                        )}
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            clearNotification(notification.id);
                          }}
                          className="text-ink-faint hover:text-ink transition-colors"
                          aria-label="Remove notification"
                        >
                          <svg
                            className="w-4 h-4"
                            fill="none"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            strokeWidth="2"
                            viewBox="0 0 24 24"
                            stroke="currentColor"
                          >
                            <path d="M6 18L18 6M6 6l12 12" />
                          </svg>
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

