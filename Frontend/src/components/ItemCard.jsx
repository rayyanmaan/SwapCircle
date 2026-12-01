'use client';

/**
 * ItemCard Component
 *
 * A reusable component for displaying individual item cards in listings.
 *
 * TODO: Navigate to product detail page when card is clicked
 * TODO: Wire up real backend data in the future
 * TODO: Implement swap functionality with backend API
 */
export default function ItemCard({
  id,
  title,
  size,
  location,
  credits,
  imageUrl,
  condition,
  onSwapClick,
  isOwner = false,
}) {
  return (
    <div className="group bg-surface border border-line rounded-[20px] p-4 hover:border-ink transition-colors duration-200">
      {/* Image */}
      <div className="relative w-full aspect-square rounded-[14px] bg-surface border border-line mb-4 overflow-hidden">
        <img
          src={imageUrl}
          alt={title}
          className="w-full h-full object-cover group-hover:scale-[1.03] transition-transform duration-300"
        />
        {/* Condition badge */}
        {condition && (
          <div className="absolute top-2 left-2 bg-surface/90 backdrop-blur-sm px-2.5 py-1 rounded-full border border-line">
            <span className="microlabel text-ink">{condition}</span>
          </div>
        )}
      </div>

      {/* Title */}
      <h2 className="text-lg font-medium text-ink truncate mb-2">
        {title}
      </h2>

      {/* Size and Location */}
      <div className="mb-3 flex flex-col gap-1 microlabel text-ink-faint">
        <p>
          Size: {size}
        </p>
        <p>
          Location: {location}
        </p>
      </div>

      {/* Credits */}
      <div className="flex items-center mb-4">
        <span className="chip-credit">
          {credits} CR
        </span>
      </div>

      {/* Swap Button */}
      {isOwner ? (
        <button
          className="btn-secondary w-full opacity-50 cursor-not-allowed"
          disabled
        >
          Your Item
        </button>
      ) : (
        <button
          className="btn-primary w-full"
          onClick={onSwapClick}
        >
          View Details
        </button>
      )}
    </div>
  );
}
