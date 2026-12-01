import ListingCard from './ListingCard';
import { Garment } from '@/components/icons';

export default function ListingsGrid({ title = 'Latest Swaps', listings = [] }) {
  // Use provided listings (empty array if none provided)
  const displayListings = listings || [];

  return (
    <div className="max-w-7xl mx-auto">
      {title && (
        <div className="flex items-baseline justify-between gap-4 mb-8">
          <h2 className="text-3xl md:text-4xl tracking-tight">{title}</h2>
          <span className="microlabel text-ink-faint shrink-0">{displayListings.length} items</span>
        </div>
      )}
      {displayListings.length > 0 ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6 md:gap-8">
          {displayListings.map((listing) => (
            <ListingCard key={listing.id} {...listing} />
          ))}
        </div>
      ) : (
        <div className="text-center py-16">
          <div className="mb-4 flex justify-center" aria-hidden="true"><Garment className="w-10 h-10 text-ink-faint" /></div>
          <p className="text-ink-soft">No listings available</p>
        </div>
      )}
    </div>
  );
}
