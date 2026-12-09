'use client';

import { useState, useMemo, useEffect, useRef, useCallback } from 'react';
import Link from 'next/link';
import Footer from '@/components/Footer';
import ListingsGrid from '@/components/ListingsGrid';
import FilterSidebar from '@/components/FilterSidebar';
import SearchBar from '@/components/SearchBar';
import SortDropdown from '@/components/SortDropdown';
import { itemsAPI } from '@/services/api';
import { toListingCardData } from '@/utils/itemTransforms';
import { useAuth } from '@/contexts/AuthContext';
import { Garment, Spinner } from '@/components/icons';
import { fitsMySizes, hasSavedSizes } from '@/utils/mySizes';

const RADIUS_MIN = 5;
const RADIUS_MAX = 500;

export default function BrowsePage() {
  const { user } = useAuth();
  const [searchQuery, setSearchQuery] = useState('');
  const [sortBy, setSortBy] = useState('newest');
  const [filters, setFilters] = useState({
    categories: [],
    locations: [],
    conditions: [],
    sizes: [],
    minCredits: null,
    maxCredits: null,
    availability: 'available',
  });
  const [mySizesOn, setMySizesOn] = useState(false);
  const [showFilters, setShowFilters] = useState(false);
  const [listings, setListings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // University dropdown state
  const [universities, setUniversities] = useState([]);
  const [universityFilter, setUniversityFilter] = useState('');
  const [campusFilter, setCampusFilter] = useState('');
  const [uniDropdownOpen, setUniDropdownOpen] = useState(false);
  const uniDropdownRef = useRef(null);

  // Radius browse state
  const [radiusMode, setRadiusMode] = useState(false);
  const [radiusKm, setRadiusKm] = useState(25);
  const [nearbyCampuses, setNearbyCampuses] = useState([]); // list of {name, country}
  const [nearbyCount, setNearbyCount] = useState(null);
  const mapRef = useRef(null);
  const mapInstanceRef = useRef(null);
  const circleRef = useRef(null);
  const nearbyDebounceRef = useRef(null);

  const userLat = user?.campus_lat ?? null;
  const userLng = user?.campus_lng ?? null;
  const hasCampus = userLat !== null && userLng !== null;
  const savedSizes = user?.sizes || null;
  const canUseMySizes = hasSavedSizes(savedSizes);
  const applyMySizes = mySizesOn && canUseMySizes;
  const sizeKey = (filters.sizes || []).join('|');

  // ── University dropdown ──────────────────────────────────────────────────

  useEffect(() => {
    itemsAPI.getUniversities().then(setUniversities).catch(() => {});
  }, []);

  useEffect(() => {
    const handler = (e) => {
      if (uniDropdownRef.current && !uniDropdownRef.current.contains(e.target)) {
        setUniDropdownOpen(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  // ── Nearby campus lookup ─────────────────────────────────────────────────

  const fetchNearby = useCallback((km) => {
    if (!hasCampus) return;
    if (nearbyDebounceRef.current) clearTimeout(nearbyDebounceRef.current);
    nearbyDebounceRef.current = setTimeout(async () => {
      try {
        const res = await itemsAPI.nearbyUniversities(userLat, userLng, km);
        const list = res.universities || [];
        setNearbyCampuses(list);
        setNearbyCount(res.count ?? list.length);
      } catch {
        setNearbyCampuses([]);
        setNearbyCount(0);
      }
    }, 400);
  }, [hasCampus, userLat, userLng]);

  // ── Google Maps (radius mode) ────────────────────────────────────────────

  useEffect(() => {
    if (!radiusMode || !hasCampus) return;
    const apiKey = process.env.NEXT_PUBLIC_GOOGLE_MAPS_API_KEY;
    if (!apiKey) return;

    const initMap = () => {
      if (!mapRef.current) return;
      const center = { lat: userLat, lng: userLng };

      if (mapInstanceRef.current) {
        if (circleRef.current) circleRef.current.setRadius(radiusKm * 1000);
        return;
      }

      const map = new window.google.maps.Map(mapRef.current, {
        center,
        zoom: 10,
        mapTypeControl: false,
        streetViewControl: false,
        zoomControl: true,
      });
      mapInstanceRef.current = map;

      new window.google.maps.Marker({ position: center, map, title: 'Your campus' });

      const circle = new window.google.maps.Circle({
        map,
        center,
        radius: radiusKm * 1000,
        fillColor: '#22c55e',
        fillOpacity: 0.12,
        strokeColor: '#16a34a',
        strokeWeight: 2,
        editable: true,
      });
      circleRef.current = circle;

      circle.addListener('radius_changed', () => {
        const raw = Math.round(circle.getRadius() / 1000);
        const clamped = Math.max(RADIUS_MIN, Math.min(RADIUS_MAX, raw));
        if (Math.abs(raw - clamped) > 0) circle.setRadius(clamped * 1000);
        setRadiusKm(clamped);
        fetchNearby(clamped);
      });

      fetchNearby(radiusKm);
    };

    if (window.google?.maps) { initMap(); return; }

    const scriptId = 'google-maps-browse';
    if (!document.getElementById(scriptId)) {
      const script = document.createElement('script');
      script.id = scriptId;
      script.src = `https://maps.googleapis.com/maps/api/js?key=${apiKey}`;
      script.async = true;
      script.onload = initMap;
      document.head.appendChild(script);
    } else {
      document.getElementById(scriptId).addEventListener('load', initMap);
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [radiusMode, hasCampus]);

  // Sync circle radius when slider moves
  useEffect(() => {
    if (circleRef.current) circleRef.current.setRadius(radiusKm * 1000);
  }, [radiusKm]);

  // Destroy map instance when leaving radius mode so it re-inits cleanly
  useEffect(() => {
    if (!radiusMode) {
      mapInstanceRef.current = null;
      circleRef.current = null;
    }
  }, [radiusMode]);

  // ── Item fetching ────────────────────────────────────────────────────────

  useEffect(() => {
    // A newer fetch (e.g. after another size is ticked) supersedes this one;
    // its late result, error or loading state must not overwrite the newer one.
    let superseded = false;
    const fetchItems = async () => {
      try {
        setLoading(true);
        setError(null);
        const params = {};
        if (radiusMode && nearbyCampuses.length > 0) {
          params.campuses = nearbyCampuses.map((c) => c.name).join(',');
        } else if (!radiusMode) {
          if (universityFilter) params.university = universityFilter;
          if (campusFilter) params.campus = campusFilter;
        }
        if (sizeKey) params.size = sizeKey.split('|');
        const data = await itemsAPI.getItems(params);
        if (superseded) return;
        setListings(Array.isArray(data) ? data : []);
      } catch (err) {
        if (superseded) return;
        setError(err.message || 'Failed to load items');
      } finally {
        if (!superseded) setLoading(false);
      }
    };
    fetchItems();
    return () => {
      superseded = true;
    };
  }, [universityFilter, campusFilter, radiusMode, nearbyCampuses, sizeKey]);

  // ── Client-side filter + sort ────────────────────────────────────────────

  const transformListings = (items) =>
    items.map((item) => {
      const base = toListingCardData(item);
      if (!base) return null;
      const isOwner = user && item.owner_id && user.id === item.owner_id;
      return { ...base, isOwner };
    }).filter(Boolean);

  const filteredListings = useMemo(() => {
    const source = applyMySizes ? listings.filter((item) => fitsMySizes(item, savedSizes)) : listings;
    let filtered = transformListings(source);
    if (user) filtered = filtered.filter((i) => !i.isOwner);
    if (searchQuery) {
      const q = searchQuery.toLowerCase();
      filtered = filtered.filter(
        (i) => i.title.toLowerCase().includes(q) || i.brand?.toLowerCase().includes(q) || i.category?.toLowerCase().includes(q)
      );
    }
    if (filters.categories.length > 0) filtered = filtered.filter((i) => filters.categories.includes(i.category));
    if (filters.locations?.length > 0) filtered = filtered.filter((i) => i.location && filters.locations.includes(i.location));
    if (filters.conditions.length > 0) filtered = filtered.filter((i) => filters.conditions.includes(i.condition));
    if (filters.minCredits !== null) filtered = filtered.filter((i) => i.credits >= filters.minCredits);
    if (filters.maxCredits !== null) filtered = filtered.filter((i) => i.credits <= filters.maxCredits);
    if (filters.availability && filters.availability !== 'all') {
      filtered = filtered.filter((i) => i.status === filters.availability);
    }
    switch (sortBy) {
      case 'newest': filtered.sort((a, b) => (a.id && b.id ? b.id.localeCompare(a.id) : 0)); break;
      case 'oldest': filtered.sort((a, b) => (a.id && b.id ? a.id.localeCompare(b.id) : 0)); break;
      case 'title-asc': filtered.sort((a, b) => a.title.localeCompare(b.title)); break;
      case 'title-desc': filtered.sort((a, b) => b.title.localeCompare(a.title)); break;
      default: break;
    }
    return filtered;
  }, [searchQuery, filters, sortBy, listings, user, applyMySizes, savedSizes]);

  // ── Helpers ──────────────────────────────────────────────────────────────

  const clearFilters = () => {
    setFilters({ categories: [], locations: [], conditions: [], sizes: [], minCredits: null, maxCredits: null, availability: 'available' });
    setMySizesOn(false);
    setSearchQuery('');
    setUniversityFilter('');
    setCampusFilter('');
    setRadiusMode(false);
  };

  const activeFilterCount =
    filters.categories.length +
    (filters.locations?.length || 0) +
    filters.conditions.length +
    (filters.sizes?.length || 0) +
    (applyMySizes ? 1 : 0) +
    (filters.minCredits !== null ? 1 : 0) +
    (filters.maxCredits !== null ? 1 : 0) +
    (filters.availability !== 'all' ? 1 : 0);

  const handleSliderChange = (e) => {
    const val = Number(e.target.value);
    setRadiusKm(val);
    fetchNearby(val);
  };

  // ── Render ───────────────────────────────────────────────────────────────

  return (
    <main className="min-h-screen bg-paper">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 md:py-12">
        {/* Page Header */}
        <div className="mb-8">
          <h1 className="text-4xl md:text-5xl tracking-tight mb-3">
            Browse All Items
          </h1>
          <p className="text-ink-soft text-lg">
            Discover amazing clothing swaps from your campus community
          </p>
        </div>

        {/* University filter row — hidden in radius mode */}
        {!radiusMode && (
          <div className="mb-4 flex flex-col sm:flex-row gap-3">
            <div className="flex-1 relative" ref={uniDropdownRef}>
              <button
                type="button"
                onClick={() => setUniDropdownOpen((o) => !o)}
                className="input-swapcircle text-left flex items-center justify-between w-full"
              >
                <span className={universityFilter ? 'text-swapcircle-primary' : 'text-swapcircle-secondary'}>
                  {universityFilter || 'All universities'}
                </span>
                <svg className="w-4 h-4 text-swapcircle-secondary flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19 9l-7 7-7-7" />
                </svg>
              </button>

              {uniDropdownOpen && (
                <ul className="absolute z-20 left-0 right-0 mt-1 bg-white border border-gray-200 rounded-xl shadow-lg max-h-72 overflow-y-auto">
                  <li>
                    <button
                      type="button"
                      className="w-full text-left px-4 py-2.5 text-sm hover:bg-accent-wash text-swapcircle-secondary"
                      onClick={() => { setUniversityFilter(''); setCampusFilter(''); setUniDropdownOpen(false); }}
                    >
                      All universities
                    </button>
                  </li>
                  {universities.map(({ university, item_count }) => {
                    const hubSlug = university.toLowerCase().replace(/\s+/g, '-');
                    return (
                      <li key={university} className="flex items-center border-t border-gray-50">
                        <button
                          type="button"
                          className={`flex-1 text-left px-4 py-2.5 text-sm hover:bg-accent-wash ${universityFilter === university ? 'text-ink font-medium bg-accent-wash' : 'text-swapcircle-primary'}`}
                          onClick={() => { setUniversityFilter(university); setCampusFilter(''); setUniDropdownOpen(false); }}
                        >
                          {university}
                          <span className="ml-1.5 text-xs text-swapcircle-tertiary">({item_count})</span>
                        </button>
                        <Link
                          href={`/university/${hubSlug}`}
                          className="px-3 py-2.5 text-xs text-accent hover:text-ink hover:bg-accent-wash whitespace-nowrap border-l border-gray-100"
                          onClick={() => setUniDropdownOpen(false)}
                        >
                          Hub →
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>

            {universityFilter && (
              <div className="flex-1">
                <input
                  type="text"
                  value={campusFilter}
                  onChange={(e) => setCampusFilter(e.target.value)}
                  placeholder="Filter by campus..."
                  className="input-swapcircle"
                />
              </div>
            )}
            {universityFilter && (
              <Link
                href={`/university/${universityFilter.toLowerCase().replace(/\s+/g, '-')}`}
                className="btn-secondary whitespace-nowrap self-start"
              >
                View hub →
              </Link>
            )}
          </div>
        )}

        {/* Browse nearby toggle */}
        <div className="mb-6">
          <button
            type="button"
            onClick={() => {
              const next = !radiusMode;
              setRadiusMode(next);
              if (next && hasCampus) fetchNearby(radiusKm);
            }}
            className={`flex items-center gap-2.5 px-4 py-2.5 rounded-xl border-2 text-sm font-medium transition-colors ${
              radiusMode
                ? 'border-accent bg-accent-wash text-ink'
                : 'border-swapcircle text-swapcircle-secondary hover:border-swapcircle-hover'
            }`}
          >
            {/* toggle pill */}
            <span className={`relative inline-flex w-9 h-5 rounded-full transition-colors ${radiusMode ? 'bg-accent' : 'bg-gray-300'}`}>
              <span className={`absolute top-0.5 left-0.5 w-4 h-4 bg-white rounded-full shadow transition-transform ${radiusMode ? 'translate-x-4' : 'translate-x-0'}`} />
            </span>
            Browse nearby campuses
          </button>

          {/* Radius map panel */}
          {radiusMode && (
            <div className="mt-3 rounded-2xl border border-line bg-surface p-4">
              {!hasCampus ? (
                <p className="text-sm text-ink-soft bg-paper border border-line rounded-lg px-4 py-3">
                  Set your campus in your profile to browse nearby universities.{' '}
                  <Link href="/settings" className="underline font-medium text-ink">Update in settings →</Link>
                </p>
              ) : (
                <>
                  <div
                    ref={mapRef}
                    className="w-full h-56 rounded-xl border border-gray-100 overflow-hidden bg-gray-100"
                  />

                  {/* Slider */}
                  <div className="mt-3">
                    <div className="flex items-center justify-between text-xs text-swapcircle-secondary mb-1">
                      <span>{RADIUS_MIN} km</span>
                      <span className="font-semibold text-sm text-ink">{radiusKm} km radius</span>
                      <span>{RADIUS_MAX} km</span>
                    </div>
                    <input
                      type="range"
                      min={RADIUS_MIN}
                      max={RADIUS_MAX}
                      step={5}
                      value={radiusKm}
                      onChange={handleSliderChange}
                      className="w-full accent-black"
                    />
                  </div>

                  {/* Campus count */}
                  <p className="mt-2 text-sm text-swapcircle-secondary">
                    {nearbyCount === null
                      ? 'Finding campuses…'
                      : nearbyCount === 0
                      ? 'No campuses found within this radius.'
                      : (
                        <span>
                          Browsing <strong className="text-ink">{nearbyCount} campus{nearbyCount !== 1 ? 'es' : ''}</strong> within <strong>{radiusKm} km</strong>
                        </span>
                      )}
                  </p>
                </>
              )}
            </div>
          )}
        </div>

        {/* Search and Filter Bar */}
        <div className="mb-6 space-y-4">
          <div className="flex flex-col lg:flex-row gap-4">
            <div className="flex-1">
              <SearchBar
                value={searchQuery}
                onChange={setSearchQuery}
                placeholder="Search by item, brand, or category..."
              />
            </div>
            <button
              onClick={() => setShowFilters(!showFilters)}
              className="btn-secondary lg:hidden flex items-center gap-2"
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
                <path d="M3 4a1 1 0 011-1h16a1 1 0 011 1v2.586a1 1 0 01-.293.707l-6.414 6.414a1 1 0 00-.293.707V17l-4 4v-6.586a1 1 0 00-.293-.707L3.293 7.293A1 1 0 013 6.586V4z" />
              </svg>
              Filters
              {activeFilterCount > 0 && (
                <span className="px-2 py-0.5 rounded-full text-xs font-medium text-white bg-accent">
                  {activeFilterCount}
                </span>
              )}
            </button>
            {canUseMySizes && (
              <button
                type="button"
                role="switch"
                aria-checked={mySizesOn}
                onClick={() => setMySizesOn((on) => !on)}
                data-testid="my-sizes-switch"
                className={`flex items-center justify-center gap-2 px-4 py-2 border font-mono text-[11px] uppercase tracking-wider transition-colors duration-150 ${
                  mySizesOn ? 'bg-ink text-paper border-ink' : 'border-line text-ink-soft hover:border-ink hover:text-ink'
                }`}
              >
                <span
                  aria-hidden="true"
                  className={`inline-block w-2.5 h-2.5 border ${mySizesOn ? 'bg-paper border-paper' : 'border-current'}`}
                />
                My sizes
              </button>
            )}
            <div className="lg:w-48">
              <SortDropdown value={sortBy} onChange={setSortBy} />
            </div>
          </div>

          {/* Active Filters Display */}
          {(activeFilterCount > 0 || radiusMode) && (
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-swapcircle-secondary text-sm font-medium">Active filters:</span>

              {/* Radius chip */}
              {radiusMode && hasCampus && (
                <span className="flex items-center gap-1 px-3 py-1 rounded-full text-sm bg-accent-wash border border-line text-ink font-medium">
                  Within {radiusKm} km of your campus
                  <button
                    onClick={() => setRadiusMode(false)}
                    className="ml-1 hover:text-ink"
                    aria-label="Clear radius filter"
                  >
                    ×
                  </button>
                </span>
              )}

              {filters.categories.map((cat) => (
                <span key={cat} className="px-3 py-1 rounded-full text-sm bg-white border border-swapcircle text-swapcircle-secondary">{cat}</span>
              ))}
              {filters.locations?.map((loc) => (
                <span
                  key={loc}
                  className="microlabel px-3 py-1.5 rounded-full bg-surface border border-line text-ink-soft"
                >
                  {loc}
                </span>
              ))}
              {filters.conditions.map((cond) => (
                <span
                  key={cond}
                  className="microlabel px-3 py-1.5 rounded-full bg-surface border border-line text-ink-soft"
                >
                  {cond}
                </span>
              ))}
              {filters.sizes?.map((size) => (
                <span
                  key={size}
                  className="microlabel px-3 py-1.5 bg-surface border border-line text-ink-soft"
                >
                  {size}
                </span>
              ))}
              {applyMySizes && (
                <span className="microlabel px-3 py-1.5 bg-surface border border-line text-ink-soft">
                  My sizes
                </span>
              )}
              {(filters.minCredits !== null || filters.maxCredits !== null) && (
                <span className="microlabel px-3 py-1.5 rounded-full bg-surface border border-line text-ink-soft">
                  Credits: {filters.minCredits !== null ? filters.minCredits : '0'} -{' '}
                  {filters.maxCredits !== null ? filters.maxCredits : '∞'}
                </span>
              )}
              {filters.availability !== 'all' && (
                <span className="microlabel px-3 py-1.5 rounded-full bg-surface border border-line text-ink-soft">
                  {filters.availability === 'available' ? 'Available' : filters.availability === 'pending' ? 'Pending' : 'Unavailable'}
                </span>
              )}
              <button
                onClick={clearFilters}
                className="text-sm font-medium text-ink underline underline-offset-4 hover:text-accent transition-colors duration-200 px-3 py-1"
              >
                Clear all
              </button>
            </div>
          )}
        </div>

        {/* Main Content */}
        <div className="flex gap-6">
          <aside className={`${showFilters ? 'block' : 'hidden'} lg:block w-full lg:w-64 flex-shrink-0`}>
            <FilterSidebar filters={filters} onChange={setFilters} onClose={() => setShowFilters(false)} />
          </aside>

          <div className="flex-1">
            {loading && (
              <div className="text-center py-12">
                <Spinner className="w-8 h-8 mx-auto mb-4" />
                <p className="microlabel text-ink-faint">Loading items...</p>
              </div>
            )}

            {error && (
              <div className="mb-4 p-4 bg-err-wash border border-err/40 rounded-[14px] text-err">
                {error}
              </div>
            )}

            {!loading && !error && (
              <>
                <div className="mb-4 flex items-center justify-between">
                  <p className="microlabel text-ink-faint">
                    Showing {filteredListings.length} of {listings.length} items
                  </p>
                </div>
                {filteredListings.length > 0 ? (
                  <ListingsGrid title="" listings={filteredListings} />
                ) : (
              <div className="text-center py-16">
                <div className="mb-4 flex justify-center" aria-hidden="true"><Garment className="w-10 h-10 text-ink-faint" /></div>
                <h3 className="text-xl tracking-tight mb-2">
                  No items found
                </h3>
                <p className="text-ink-soft text-sm mb-6">
                  Try adjusting your filters or search query
                </p>
                <button
                  onClick={clearFilters}
                  className="btn-primary"
                >
                  Clear Filters
                </button>
              </div>
                )}
              </>
            )}
          </div>
        </div>
      </div>

      <Footer />
    </main>
  );
}
