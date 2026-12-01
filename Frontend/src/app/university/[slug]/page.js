'use client';

import { useState, useEffect, useMemo } from 'react';
import { useParams } from 'next/navigation';
import Link from 'next/link';
import { itemsAPI } from '@/services/api';
import { toListingCardData } from '@/utils/itemTransforms';
import ListingsGrid from '@/components/ListingsGrid';
import Footer from '@/components/Footer';

function slugToName(slug) {
  return decodeURIComponent(slug)
    .split('-')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ');
}

export default function UniversityHubPage() {
  const { slug } = useParams();
  const universityName = slugToName(slug);

  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [activeCampus, setActiveCampus] = useState('');

  useEffect(() => {
    const fetchItems = async () => {
      try {
        setLoading(true);
        setError(null);
        const data = await itemsAPI.getItems({ university: universityName, status: 'available' });
        setItems(Array.isArray(data) ? data : []);
      } catch (err) {
        setError(err.message || 'Failed to load items');
      } finally {
        setLoading(false);
      }
    };
    fetchItems();
  }, [universityName]);

  // Build campus breakdown
  const campuses = useMemo(() => {
    const map = {};
    for (const item of items) {
      const c = item.campus || 'Main campus';
      map[c] = (map[c] || 0) + 1;
    }
    return Object.entries(map).sort((a, b) => b[1] - a[1]);
  }, [items]);

  const hasMultipleCampuses = campuses.length > 1;

  const filteredItems = useMemo(() => {
    if (!activeCampus) return items;
    return items.filter((i) => (i.campus || 'Main campus') === activeCampus);
  }, [items, activeCampus]);

  const listings = useMemo(() => filteredItems.map(toListingCardData).filter(Boolean), [filteredItems]);

  return (
    <main className="min-h-screen bg-swapcircle-white">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <Link
          href="/browse"
          className="text-swapcircle-blue text-sm font-medium link-swapcircle mb-6 inline-block"
        >
          ← Back to Browse
        </Link>

        {/* Header */}
        <div className="mb-8">
          <h1 className="heading-primary text-4xl font-bold mb-2">{universityName}</h1>
          {loading ? (
            <p className="text-swapcircle-secondary text-lg">Loading…</p>
          ) : (
            <p className="text-swapcircle-secondary text-lg">
              {items.length} available item{items.length !== 1 ? 's' : ''}
              {hasMultipleCampuses && ` across ${campuses.length} campuses`}
            </p>
          )}
        </div>

        {/* Campus breakdown tabs */}
        {!loading && hasMultipleCampuses && (
          <div className="mb-6 flex flex-wrap gap-2">
            <button
              onClick={() => setActiveCampus('')}
              className={`px-4 py-2 rounded-full text-sm font-medium border transition-colors ${
                activeCampus === ''
                  ? 'bg-swapcircle-primary text-white border-swapcircle-primary'
                  : 'border-swapcircle text-swapcircle-secondary hover:border-swapcircle-hover'
              }`}
            >
              All campuses
              <span className="ml-1.5 opacity-70">({items.length})</span>
            </button>
            {campuses.map(([campus, count]) => (
              <button
                key={campus}
                onClick={() => setActiveCampus(campus)}
                className={`px-4 py-2 rounded-full text-sm font-medium border transition-colors ${
                  activeCampus === campus
                    ? 'bg-swapcircle-primary text-white border-swapcircle-primary'
                    : 'border-swapcircle text-swapcircle-secondary hover:border-swapcircle-hover'
                }`}
              >
                {campus}
                <span className="ml-1.5 opacity-70">({count})</span>
              </button>
            ))}
          </div>
        )}

        {/* Campus stat cards (only when "All" is selected and multiple campuses exist) */}
        {!loading && hasMultipleCampuses && !activeCampus && (
          <div className="mb-8 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
            {campuses.map(([campus, count]) => (
              <button
                key={campus}
                onClick={() => setActiveCampus(campus)}
                className="text-left p-4 rounded-xl border border-swapcircle bg-white hover:border-swapcircle-primary hover:shadow-sm transition-all"
              >
                <p className="text-swapcircle-secondary text-xs mb-1 truncate">{campus}</p>
                <p className="heading-primary text-2xl font-bold">{count}</p>
                <p className="text-swapcircle-secondary text-xs">
                  {count === 1 ? 'item' : 'items'}
                </p>
              </button>
            ))}
          </div>
        )}

        {error && (
          <div className="mb-4 p-4 bg-red-50 border border-red-200 rounded-lg text-red-700">
            {error}
          </div>
        )}

        {loading && (
          <div className="text-center py-12">
            <div className="w-10 h-10 border-4 border-accent border-t-transparent rounded-full animate-spin mx-auto mb-3" />
            <p className="text-swapcircle-secondary">Loading items…</p>
          </div>
        )}

        {!loading && !error && listings.length === 0 && (
          <div className="text-center py-16">
            <h3 className="heading-primary text-xl font-semibold mb-2">No items yet</h3>
            <p className="text-swapcircle-secondary text-sm mb-4">
              Be the first to list an item from {universityName}
              {activeCampus ? ` — ${activeCampus}` : ''}
            </p>
            <Link href="/upload" className="btn-primary">
              List an item
            </Link>
          </div>
        )}

        {!loading && listings.length > 0 && (
          <ListingsGrid title="" listings={listings} />
        )}
      </div>
      <Footer />
    </main>
  );
}
