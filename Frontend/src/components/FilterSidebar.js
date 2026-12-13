'use client';

import { useState, useEffect } from 'react';
import { CATEGORIES, SIZE_FILTER_GROUPS, getSizeGroup } from '@/config/constants';

// Size filter groups that fit the selected categories (all groups when none is selected).
const FILTER_GROUP_FOR = { tops: 'Clothing', bottoms: 'Clothing', shoes: 'Shoes', accessories: 'Accessories' };

export const sizeGroupsForCategories = (categories = []) => {
  if (!categories.length) return SIZE_FILTER_GROUPS;
  const wanted = new Set(categories.map((c) => FILTER_GROUP_FOR[getSizeGroup(c)]));
  return SIZE_FILTER_GROUPS.filter((group) => wanted.has(group.label));
};

const LOCATIONS = [
  'San Francisco',
  'Berlin',
  'Buenos Aires',
  'Hyderabad',
  'Seoul',
  'Taipei',
  'Tokyo',
  'Other',
];

const CONDITIONS = [
  'Like New',
  'Excellent',
  'Good',
  'Gently Used',
];

const PILL_BASE =
  'inline-flex items-center px-3 py-1.5 border text-[11px] font-mono uppercase tracking-wider cursor-pointer select-none transition-colors duration-150 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-accent-wash';
const PILL_SELECTED = `${PILL_BASE} bg-ink text-paper border-ink`;
const PILL_UNSELECTED = `${PILL_BASE} border-line text-ink-soft hover:border-ink hover:text-ink`;

export default function FilterSidebar({ filters, onChange, onClose }) {
  const [localFilters, setLocalFilters] = useState(filters);

  // Sync local filters with props when they change externally
  useEffect(() => {
    setLocalFilters(filters);
  }, [filters]);

  const updateFilter = (filterType, value, checked) => {
    const newFilters = { ...localFilters };

    if (filterType === 'categories' || filterType === 'conditions' || filterType === 'locations' || filterType === 'sizes') {
      const current = newFilters[filterType] || [];
      if (checked) {
        newFilters[filterType] = [...current, value];
      } else {
        newFilters[filterType] = current.filter((item) => item !== value);
      }
      if (filterType === 'categories') {
        // Drop sizes that no longer fit the selected categories.
        const fitting = new Set(sizeGroupsForCategories(newFilters.categories).flatMap((g) => g.sizes));
        newFilters.sizes = (newFilters.sizes || []).filter((size) => fitting.has(size));
      }
    } else if (filterType === 'availability') {
      // Single-select availability: 'all' | 'available' | 'unavailable' | 'pending'
      newFilters.availability = value;
    } else if (filterType === 'minCredits') {
      newFilters.minCredits = checked ? value : null;
    } else if (filterType === 'maxCredits') {
      newFilters.maxCredits = checked ? value : null;
    }

    setLocalFilters(newFilters);
    onChange(newFilters);
  };

  const handleCategoryChange = (category, checked) => {
    updateFilter('categories', category, checked);
  };

  const handleLocationChange = (location, checked) => {
    updateFilter('locations', location, checked);
  };

  const handleConditionChange = (condition, checked) => {
    updateFilter('conditions', condition, checked);
  };

  const handleAvailabilityChange = (value) => {
    updateFilter('availability', value, true);
  };

  const handleCreditsChange = (type, value) => {
    const numValue = value === '' ? null : (isNaN(parseInt(value, 10)) ? null : parseInt(value, 10));
    const newFilters = { ...localFilters, [type]: numValue };
    setLocalFilters(newFilters);
    onChange(newFilters);
  };

  const clearAllFilters = () => {
    const clearedFilters = {
      categories: [],
      locations: [],
      conditions: [],
      sizes: [],
      minCredits: null,
      maxCredits: null,
      availability: 'available',
    };
    setLocalFilters(clearedFilters);
    onChange(clearedFilters);
  };

  return (
    <div className="bg-transparent">
      {/* Mobile Close Button */}
      <div className="lg:hidden flex items-center justify-between mb-4">
        <h2 className="text-xl tracking-tight">
          Filters
        </h2>
        <button
          onClick={onClose}
          className="p-2 hover:bg-line/60 rounded-full transition-colors duration-200 text-ink-soft"
          aria-label="Close filters"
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

      {/* Desktop Title */}
      <h2 className="hidden lg:block text-xl tracking-tight mb-4">
        Filters
      </h2>

      {/* Clear All Button */}
      <button
        onClick={clearAllFilters}
        className="font-mono text-[11px] uppercase tracking-wider text-ink-soft underline underline-offset-4 decoration-line hover:decoration-ink hover:text-ink transition-colors duration-150 mb-2"
      >
        Clear all filters
      </button>

      <div className="divide-y divide-line">
        {/* Availability */}
        <div className="py-5">
          <h3 className="microlabel text-ink-faint mb-3">
            Availability
          </h3>
          <div className="flex flex-wrap gap-2">
            <label className={(localFilters.availability || 'all') === 'all' ? PILL_SELECTED : PILL_UNSELECTED}>
              <input
                type="radio"
                name="availability"
                checked={(localFilters.availability || 'all') === 'all'}
                onChange={() => handleAvailabilityChange('all')}
                className="sr-only"
              />
              <span>
                All
              </span>
            </label>
            <label className={(localFilters.availability || 'all') === 'available' ? PILL_SELECTED : PILL_UNSELECTED}>
              <input
                type="radio"
                name="availability"
                checked={(localFilters.availability || 'all') === 'available'}
                onChange={() => handleAvailabilityChange('available')}
                className="sr-only"
              />
              <span>
                Available
              </span>
            </label>
            <label className={(localFilters.availability || 'all') === 'unavailable' ? PILL_SELECTED : PILL_UNSELECTED}>
              <input
                type="radio"
                name="availability"
                checked={(localFilters.availability || 'all') === 'unavailable'}
                onChange={() => handleAvailabilityChange('unavailable')}
                className="sr-only"
              />
              <span>
                Unavailable
              </span>
            </label>
            <label className={(localFilters.availability || 'all') === 'pending' ? PILL_SELECTED : PILL_UNSELECTED}>
              <input
                type="radio"
                name="availability"
                checked={(localFilters.availability || 'all') === 'pending'}
                onChange={() => handleAvailabilityChange('pending')}
                className="sr-only"
              />
              <span>
                Pending
              </span>
            </label>
          </div>
        </div>

        {/* Categories */}
        <div className="py-5">
          <h3 className="microlabel text-ink-faint mb-3">
            Category
          </h3>
          <div className="flex flex-wrap gap-2">
            {CATEGORIES.map((category) => (
              <label
                key={category}
                className={localFilters.categories.includes(category) ? PILL_SELECTED : PILL_UNSELECTED}
              >
                <input
                  type="checkbox"
                  checked={localFilters.categories.includes(category)}
                  onChange={(e) => handleCategoryChange(category, e.target.checked)}
                  className="sr-only"
                />
                <span>
                  {category}
                </span>
              </label>
            ))}
          </div>
        </div>

        {/* Size */}
        <div className="py-5" data-testid="size-filter">
          <h3 className="microlabel text-ink-faint mb-3">
            Size
          </h3>
          {(() => {
            const groups = sizeGroupsForCategories(localFilters.categories);
            const selected = localFilters.sizes || [];
            return groups.map((group) => (
              <div key={group.label} className="mb-3 last:mb-0">
                {groups.length > 1 && (
                  <p className="font-mono text-[10px] uppercase tracking-wider text-ink-faint mb-2">
                    {group.label}
                  </p>
                )}
                <div className="flex flex-wrap gap-2">
                  {group.sizes.map((size) => (
                    <label
                      key={size}
                      className={selected.includes(size) ? PILL_SELECTED : PILL_UNSELECTED}
                    >
                      <input
                        type="checkbox"
                        checked={selected.includes(size)}
                        onChange={(e) => updateFilter('sizes', size, e.target.checked)}
                        className="sr-only"
                      />
                      <span>
                        {size}
                      </span>
                    </label>
                  ))}
                </div>
              </div>
            ));
          })()}
        </div>

        {/* Location */}
        <div className="py-5">
          <h3 className="microlabel text-ink-faint mb-3">
            Location
          </h3>
          <div className="flex flex-wrap gap-2">
            {LOCATIONS.map((location) => (
              <label
                key={location}
                className={localFilters.locations?.includes(location) ? PILL_SELECTED : PILL_UNSELECTED}
              >
                <input
                  type="checkbox"
                  checked={localFilters.locations?.includes(location) || false}
                  onChange={(e) => handleLocationChange(location, e.target.checked)}
                  className="sr-only"
                />
                <span>
                  {location}
                </span>
              </label>
            ))}
          </div>
        </div>

        {/* Condition */}
        <div className="py-5">
          <h3 className="microlabel text-ink-faint mb-3">
            Condition
          </h3>
          <div className="flex flex-wrap gap-2">
            {CONDITIONS.map((condition) => (
              <label
                key={condition}
                className={localFilters.conditions.includes(condition) ? PILL_SELECTED : PILL_UNSELECTED}
              >
                <input
                  type="checkbox"
                  checked={localFilters.conditions.includes(condition)}
                  onChange={(e) => handleConditionChange(condition, e.target.checked)}
                  className="sr-only"
                />
                <span>
                  {condition}
                </span>
              </label>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
