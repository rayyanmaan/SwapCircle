'use client';

import { useEffect } from 'react';
import { Check, Close } from '@/components/icons';

/**
 * ToastNotification Component
 *
 * A reusable toast notification component that displays temporary messages.
 * Supports success, error, and info variants with auto-dismiss functionality.
 */
export default function ToastNotification({
  id,
  type = 'info',
  message,
  onClose,
  duration = 5000
}) {
  useEffect(() => {
    if (duration > 0) {
      const timer = setTimeout(() => {
        onClose();
      }, duration);
      return () => clearTimeout(timer);
    }
  }, [duration, onClose]);

  const getTypeStyles = () => {
    switch (type) {
      case 'success':
        return {
          bar: 'border-l-ok',
          iconColor: 'text-ok',
          icon: <Check className="w-5 h-5" />
        };
      case 'error':
        return {
          bar: 'border-l-err',
          iconColor: 'text-err',
          icon: <Close className="w-5 h-5" />
        };
      case 'warning':
        return {
          bar: 'border-l-warn',
          iconColor: 'text-warn',
          icon: '!'
        };
      case 'info':
      default:
        return {
          bar: 'border-l-accent',
          iconColor: 'text-accent',
          icon: 'ℹ'
        };
    }
  };

  const styles = getTypeStyles();

  return (
    <div
      className={`
        bg-surface border border-line ${styles.bar} border-l-[3px]
        rounded-2xl shadow-float-sm p-4 mb-3
        flex items-start justify-between
        min-w-[300px] max-w-[400px]
        animate-slide-in-right
        transition-all duration-300
      `}
      role="alert"
    >
      <div className="flex items-start flex-1">
        <span className={`mr-3 text-lg font-semibold ${styles.iconColor}`}>{styles.icon}</span>
        <p className="text-sm text-ink font-medium flex-1">{message}</p>
      </div>
      <button
        onClick={onClose}
        className="
          ml-4 text-ink-faint
          hover:text-ink
          transition-colors duration-200
          focus:outline-none
        "
        aria-label="Close notification"
      >
        <svg
          className="w-5 h-5"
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
  );
}
