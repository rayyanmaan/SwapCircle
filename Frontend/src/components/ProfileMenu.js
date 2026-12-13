'use client';

import { useEffect, useId, useRef, useState } from 'react';
import Link from 'next/link';
import { getImageUrl } from '@/utils/itemParser';

/**
 * The account menu in the top right: a square button with the user's photo
 * (or initials) that opens My profile, My swaps, Messages, Credits and
 * membership, Settings and Log out.
 *
 * Keyboard: Enter, Space or the arrow keys open it on an item; the arrow keys,
 * Home and End move between items; Escape closes it; Tab closes it and moves
 * on. Focus returns to the button when it closes, except after a click on
 * something focusable outside, where it stays on what was clicked. Items are
 * never in the page's Tab order; the arrow keys move focus between them.
 */

export const MENU_ITEMS = [
  { label: 'My profile', href: '/profile' },
  { label: 'My swaps', href: '/profile?tab=swap-requests' },
  { label: 'Messages', href: '/messages', unread: true },
  { label: 'Credits and membership', href: '/membership' },
  { label: 'Settings', href: '/settings' },
];

const LOG_OUT = 'Log out';
// What a click can put focus on. Disabled controls can't take focus.
const FOCUSABLE = [
  'a[href]',
  'button:not([disabled])',
  'input:not([disabled])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  'summary',
  '[tabindex]:not([tabindex="-1"])',
  '[contenteditable="true"]',
].join(', ');
const ITEM_COUNT = MENU_ITEMS.length + 1;

/** "TU" for "Test User", "A" for "alice", "?" when there is no name. */
export function initialsFor(user) {
  const words = String(user?.full_name || '').trim().split(/\s+/).filter(Boolean);
  if (words.length) return words.slice(0, 2).map((w) => w[0].toUpperCase()).join('');
  const username = String(user?.username || '').trim();
  return username ? username[0].toUpperCase() : '?';
}

const itemClass =
  'flex w-full items-center justify-between gap-3 px-4 py-3 text-left font-mono text-[13px] uppercase tracking-wider text-ink-soft hover:bg-paper hover:text-ink focus:bg-paper focus:text-ink focus:outline-none';

export default function ProfileMenu({ user, unreadCount = 0, onLogout, onOpen }) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [photoFailed, setPhotoFailed] = useState(false);
  const [menuTop, setMenuTop] = useState(80);
  const wrapperRef = useRef(null);
  const buttonRef = useRef(null);
  const itemRefs = useRef([]);
  const refocusTimer = useRef(null);
  const menuId = useId();

  const unread = Number(unreadCount) || 0;
  const photo = !photoFailed && user?.profile_pic ? getImageUrl({ url: user.profile_pic }) : null;

  useEffect(() => setPhotoFailed(false), [user?.profile_pic]);

  // Focus the active item whenever the menu is open.
  useEffect(() => {
    if (open) itemRefs.current[active]?.focus();
  }, [open, active]);

  // A click outside closes it. A click on something focusable keeps focus
  // there; a click on blank space or text puts focus back on the button, so
  // the next Tab carries on from here instead of the top of the page.
  useEffect(() => {
    if (!open) return undefined;
    const onPointer = (event) => {
      if (!wrapperRef.current || wrapperRef.current.contains(event.target)) return;
      setOpen(false);
      const target = event.target instanceof Element ? event.target : null;
      if (target?.closest(FOCUSABLE)) return;
      buttonRef.current?.focus();
      // The browser moves focus to the page after mousedown; take it back.
      clearTimeout(refocusTimer.current);
      refocusTimer.current = setTimeout(() => {
        refocusTimer.current = null;
        const button = buttonRef.current;
        const onPage = !document.activeElement || document.activeElement === document.body;
        if (button?.isConnected && onPage) button.focus();
      }, 0);
    };
    document.addEventListener('mousedown', onPointer);
    return () => document.removeEventListener('mousedown', onPointer);
  }, [open]);

  // Don't leave a pending focus change behind when the menu goes away.
  useEffect(() => () => clearTimeout(refocusTimer.current), []);

  const openAt = (index) => {
    clearTimeout(refocusTimer.current);
    refocusTimer.current = null;
    // On small screens the menu sits under the whole header, at full width.
    const header = buttonRef.current?.closest('header');
    if (header) setMenuTop(Math.round(header.getBoundingClientRect().bottom));
    setActive(index);
    setOpen(true);
    onOpen?.();
  };

  const close = ({ refocus = true } = {}) => {
    setOpen(false);
    if (refocus) buttonRef.current?.focus();
  };

  const onButtonKeyDown = (event) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      openAt(0);
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      openAt(ITEM_COUNT - 1);
    }
  };

  const onMenuKeyDown = (event) => {
    switch (event.key) {
      case 'ArrowDown':
        event.preventDefault();
        setActive((i) => (i + 1) % ITEM_COUNT);
        break;
      case 'ArrowUp':
        event.preventDefault();
        setActive((i) => (i - 1 + ITEM_COUNT) % ITEM_COUNT);
        break;
      case 'Home':
        event.preventDefault();
        setActive(0);
        break;
      case 'End':
        event.preventDefault();
        setActive(ITEM_COUNT - 1);
        break;
      case 'Escape':
        event.preventDefault();
        close();
        break;
      case 'Tab':
        // Back to the button first, so Tab carries on from there.
        close();
        break;
      default:
        break;
    }
  };

  const label = unread > 0 ? `Account menu, ${unread} unread messages` : 'Account menu';

  return (
    <div className="relative" ref={wrapperRef}>
      <button
        ref={buttonRef}
        type="button"
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => (open ? close() : openAt(0))}
        onKeyDown={onButtonKeyDown}
        className="relative flex h-10 w-10 items-center justify-center overflow-visible rounded-none border border-ink bg-ink text-paper cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-offset-2"
      >
        {photo ? (
          <img
            src={photo}
            alt=""
            className="h-full w-full object-cover"
            onError={() => setPhotoFailed(true)}
          />
        ) : (
          <span aria-hidden="true" className="font-mono text-xs tracking-wider">
            {initialsFor(user)}
          </span>
        )}
        {unread > 0 && (
          <span
            data-testid="profile-menu-unread"
            aria-hidden="true"
            className="absolute -right-1 -top-1 h-2.5 w-2.5 rounded-none border border-paper bg-ink"
          />
        )}
      </button>

      {open && (
        <div
          id={menuId}
          role="menu"
          aria-label="Account"
          onKeyDown={onMenuKeyDown}
          style={{ '--menu-top': `${menuTop}px` }}
          className="fixed inset-x-0 top-(--menu-top) z-50 max-h-[calc(100dvh-var(--menu-top))] overflow-y-auto border-y border-line bg-surface shadow-float-sm md:absolute md:inset-x-auto md:right-0 md:top-full md:mt-2 md:w-64 md:border"
        >
          {MENU_ITEMS.map((item, index) => (
            <Link
              key={item.href}
              href={item.href}
              role="menuitem"
              tabIndex={-1}
              ref={(el) => {
                itemRefs.current[index] = el;
              }}
              onClick={() => close()}
              onMouseEnter={() => setActive(index)}
              className={itemClass}
            >
              {item.label}
              {item.unread && unread > 0 && (
                <>
                  <span
                    aria-hidden="true"
                    className="inline-flex h-[18px] min-w-[18px] items-center justify-center bg-ink px-1 font-mono text-[10px] leading-none text-paper"
                  >
                    {unread > 99 ? '99+' : unread}
                  </span>
                  <span className="sr-only"> ({unread} unread)</span>
                </>
              )}
            </Link>
          ))}
          <button
            type="button"
            role="menuitem"
            tabIndex={-1}
            ref={(el) => {
              itemRefs.current[ITEM_COUNT - 1] = el;
            }}
            onClick={() => {
              close();
              onLogout?.();
            }}
            onMouseEnter={() => setActive(ITEM_COUNT - 1)}
            className={`${itemClass} border-t border-line`}
          >
            {LOG_OUT}
          </button>
        </div>
      )}
    </div>
  );
}
