'use client';

import { useState, useEffect, useRef } from 'react';

export default function SortDropdown({ value, onChange }) {
  const sortOptions = [
    { value: 'newest', label: 'Newest First' },
    { value: 'oldest', label: 'Oldest First' },
    { value: 'title-asc', label: 'Title: A to Z' },
    { value: 'title-desc', label: 'Title: Z to A' },
  ];

  const [isOpen, setIsOpen] = useState(false);
  const containerRef = useRef(null);

  const selectedOption = sortOptions.find((option) => option.value === value) || sortOptions[0];

  // Close on outside click / Escape
  useEffect(() => {
    if (!isOpen) return;

    const handleClickOutside = (e) => {
      if (containerRef.current && !containerRef.current.contains(e.target)) {
        setIsOpen(false);
      }
    };
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') {
        setIsOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [isOpen]);

  const handleSelect = (optionValue) => {
    onChange(optionValue);
    setIsOpen(false);
  };

  return (
    <div className="relative" ref={containerRef}>
      <button
        type="button"
        onClick={() => setIsOpen((open) => !open)}
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        aria-label="Sort listings"
        className="w-full flex items-center justify-between gap-2 px-4 py-2.5 rounded-full border border-line bg-surface text-sm font-medium text-ink cursor-pointer hover:border-ink transition-colors duration-200 focus:outline-none focus-visible:border-ink focus-visible:ring-[3px] focus-visible:ring-accent-wash"
      >
        <span className="truncate">{selectedOption.label}</span>
        <svg
          className={`w-4 h-4 shrink-0 text-ink-soft transition-transform duration-200 ${isOpen ? 'rotate-180' : ''}`}
          fill="none"
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeWidth="2"
          viewBox="0 0 24 24"
          stroke="currentColor"
        >
          <path d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {isOpen && (
        <ul
          role="listbox"
          aria-label="Sort options"
          className="absolute right-0 z-20 mt-2 w-full min-w-44 bg-surface border border-line rounded-2xl shadow-float-sm py-2 overflow-hidden"
        >
          {sortOptions.map((option) => (
            <li key={option.value} role="option" aria-selected={option.value === value}>
              <button
                type="button"
                onClick={() => handleSelect(option.value)}
                className={`w-full text-left px-4 py-2 text-sm transition-colors duration-200 hover:bg-paper ${
                  option.value === value ? 'text-accent font-medium' : 'text-ink-soft'
                }`}
              >
                {option.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
