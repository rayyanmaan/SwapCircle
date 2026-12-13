'use client';

import { useState, useRef, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { itemsAPI } from '@/services/api';
import { useAuth } from '@/contexts/AuthContext';
import {
  CREDIT_LISTING_MAX,
  CREDIT_LISTING_MIN,
  LISTING_TYPE_BOTH,
  LISTING_TYPE_CREDITS,
  LISTING_TYPE_MONEY,
  MEMBERSHIP_TIERS,
  MONEY_LISTING_MAX,
  MONEY_LISTING_MIN,
  TIER_CIRCLE,
  TIER_CURATOR,
  TIER_SWAPPER,
  CATEGORIES,
  getSizesForCategory,
} from '@/config/constants';
import UpgradeModal from '@/components/UpgradeModal';
import PaymentModal from '@/components/PaymentModal';
import { Camera } from '@/components/icons';

const CONDITIONS = ['Like New', 'Excellent', 'Good', 'Gently Used'];

export default function UploadForm() {
  const router = useRouter();
  const { isAuthenticated, refreshUser, user } = useAuth();
  const fileInputRef = useRef(null);
  const mapRef = useRef(null);
  const mapInstanceRef = useRef(null);
  const circleRef = useRef(null);
  const markerRef = useRef(null);
  const [images, setImages] = useState([]);
  const [reach, setReach] = useState('local');
  const [reachKm, setReachKm] = useState(10);
  const [nearbyCount, setNearbyCount] = useState(null);
  const nearbyDebounceRef = useRef(null);
  const canListForMoney = user?.membership_tier === TIER_CIRCLE;

  const userCampus = user?.campus || '';
  const userUniversity = user?.university || '';
  const userLat = user?.campus_lat ?? null;
  const userLng = user?.campus_lng ?? null;

  // Fetch nearby campus count, debounced
  const fetchNearby = useCallback((km) => {
    if (!userLat || !userLng) return;
    if (nearbyDebounceRef.current) clearTimeout(nearbyDebounceRef.current);
    nearbyDebounceRef.current = setTimeout(async () => {
      try {
        const res = await itemsAPI.nearbyUniversities(userLat, userLng, km);
        setNearbyCount(res.count ?? 0);
      } catch {
        setNearbyCount(null);
      }
    }, 400);
  }, [userLat, userLng]);

  // Init Google Map when "radius" reach is selected
  useEffect(() => {
    if (reach !== 'radius') return;
    const apiKey = process.env.NEXT_PUBLIC_GOOGLE_MAPS_API_KEY;
    if (!apiKey || !mapRef.current) return;

    const initMap = () => {
      if (!mapRef.current) return;
      const center = userLat && userLng
        ? { lat: userLat, lng: userLng }
        : { lat: 43.65107, lng: -79.347015 };

      if (mapInstanceRef.current) {
        // Already initialised — just update circle radius
        if (circleRef.current) circleRef.current.setRadius(reachKm * 1000);
        return;
      }

      const map = new window.google.maps.Map(mapRef.current, {
        center,
        zoom: 11,
        mapTypeControl: false,
        streetViewControl: false,
      });
      mapInstanceRef.current = map;

      new window.google.maps.Marker({ position: center, map, title: 'Your campus' });

      const circle = new window.google.maps.Circle({
        map,
        center,
        radius: reachKm * 1000,
        fillColor: '#22c55e',
        fillOpacity: 0.15,
        strokeColor: '#16a34a',
        strokeWeight: 2,
        editable: true,
      });
      circleRef.current = circle;

      circle.addListener('radius_changed', () => {
        const newKm = Math.round(circle.getRadius() / 1000);
        const clamped = Math.max(1, Math.min(500, newKm));
        setReachKm(clamped);
        fetchNearby(clamped);
      });

      fetchNearby(reachKm);
    };

    if (window.google && window.google.maps) {
      initMap();
      return;
    }

    const scriptId = 'google-maps-upload';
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
  }, [reach]);

  const getTierRequirement = (optionId) => {
    if (optionId === LISTING_TYPE_CREDITS) return null;
    if (optionId === LISTING_TYPE_MONEY || optionId === LISTING_TYPE_BOTH) return TIER_CIRCLE;
    return null;
  };

  const getTierLabel = (tierId) => {
    if (tierId === TIER_CIRCLE) return 'Circle';
    if (tierId === TIER_CURATOR) return 'Curator+';
    return null;
  };

  const [formData, setFormData] = useState({
    title: '',
    description: '',
    category: '',
    size: '',
    condition: '',
    branded: 'No',
    credits: CREDIT_LISTING_MIN,
    listing_type: LISTING_TYPE_CREDITS,
    money_price: '',
  });
  const [errors, setErrors] = useState({});
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [showUpgradeModal, setShowUpgradeModal] = useState(false);
  const [selectedTierForUpgrade, setSelectedTierForUpgrade] = useState(null);
  const [showPaymentModal, setShowPaymentModal] = useState(false);
  const [selectedTierForPayment, setSelectedTierForPayment] = useState(null);

  const handleImageSelect = (e) => {
    const files = Array.from(e.target.files);
    const newImages = files.map((file) => ({
      file,
      preview: URL.createObjectURL(file),
      id: Math.random().toString(36).substr(2, 9),
    }));
    setImages([...images, ...newImages]);
  };

  const handleRemoveImage = (id) => {
    setImages(images.filter((img) => {
      if (img.id === id) {
        URL.revokeObjectURL(img.preview);
      }
      return img.id !== id;
    }));
  };

  const handleDragOver = (e) => {
    e.preventDefault();
    e.stopPropagation();
    e.currentTarget.classList.add('bg-accent-wash', 'border-accent');
  };

  const handleDragLeave = (e) => {
    e.preventDefault();
    e.stopPropagation();
    e.currentTarget.classList.remove('bg-accent-wash', 'border-accent');
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    e.currentTarget.classList.remove('bg-accent-wash', 'border-accent');

    const files = Array.from(e.dataTransfer.files).filter((file) =>
      file.type.startsWith('image/')
    );
    if (files.length > 0) {
      const newImages = files.map((file) => ({
        file,
        preview: URL.createObjectURL(file),
        id: Math.random().toString(36).substr(2, 9),
      }));
      setImages([...images, ...newImages]);
    }
  };

  const handleInputChange = (e) => {
    const { name, value } = e.target;
    // Sizes depend on the category, so a new category clears the size.
    const next = name === 'category' ? { category: value, size: '' } : { [name]: value };
    setFormData({ ...formData, ...next });
    if (errors[name]) {
      setErrors({ ...errors, [name]: '' });
    }
  };

  const handleRadioChange = (name, value) => {
    setFormData({ ...formData, [name]: value });
    if (errors[name]) {
      setErrors({ ...errors, [name]: '' });
    }
  };

  const validateForm = () => {
    const newErrors = {};
    if (!formData.title.trim()) newErrors.title = 'Title is required';
    if (!formData.description.trim()) newErrors.description = 'Description is required';
    if (!formData.category) newErrors.category = 'Category is required';
    if (!formData.size) newErrors.size = 'Size is required';
    if (!formData.condition) newErrors.condition = 'Condition is required';
    if (images.length === 0) newErrors.images = 'At least one image is required';

    const needsCredits =
      formData.listing_type === LISTING_TYPE_CREDITS ||
      formData.listing_type === LISTING_TYPE_BOTH;
    const needsMoney =
      formData.listing_type === LISTING_TYPE_MONEY ||
      formData.listing_type === LISTING_TYPE_BOTH;

    if (needsCredits) {
      const c = Number(formData.credits);
      if (!Number.isFinite(c) || c < CREDIT_LISTING_MIN || c > CREDIT_LISTING_MAX) {
        newErrors.credits = `Credits must be between ${CREDIT_LISTING_MIN} and ${CREDIT_LISTING_MAX}`;
      }
    }
    if (needsMoney) {
      const m = Number(formData.money_price);
      if (!Number.isFinite(m) || m < MONEY_LISTING_MIN || m > MONEY_LISTING_MAX) {
        newErrors.money_price = `Price must be between $${MONEY_LISTING_MIN} and $${MONEY_LISTING_MAX}`;
      }
    }
    if (needsMoney && !canListForMoney) {
      newErrors.listing_type = 'Listing for cash is available on the Circle tier';
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!isAuthenticated) {
      setErrors({ general: 'Please log in to list an item' });
      return;
    }

    if (!validateForm()) {
      return;
    }

    setIsSubmitting(true);
    setErrors({});

    try {
      // Prepare item data for backend
      // Ensure title is not empty (should be validated already, but double-check)
      if (!formData.title || !formData.title.trim()) {
        setErrors({ general: 'Title is required' });
        return;
      }

      const includesCredits =
        formData.listing_type === LISTING_TYPE_CREDITS ||
        formData.listing_type === LISTING_TYPE_BOTH;
      const includesMoney =
        formData.listing_type === LISTING_TYPE_MONEY ||
        formData.listing_type === LISTING_TYPE_BOTH;

      const itemData = {
        title: formData.title.trim(),
        description: formData.description.trim(),
        category: formData.category,
        size: formData.size,
        location: userCampus || userUniversity || '',
        university: userUniversity || null,
        campus: userCampus || null,
        campus_lat: userLat,
        campus_lng: userLng,
        reach,
        reach_km: reach === 'radius' ? reachKm : 0,
        condition: formData.condition,
        branded: formData.branded,
        listing_type: formData.listing_type,
        credits: includesCredits ? Number(formData.credits) : null,
        money_price: includesMoney ? Number(formData.money_price) : null,
      };

      // Extract image files
      const imageFiles = images.map((img) => img.file).filter(Boolean);

      // Log the data being sent for debugging
      console.log('Submitting item:', {
        title: itemData.title,
        descriptionLength: itemData.description.length,
        imageCount: imageFiles.length
      });

      // Submit to backend
      const result = await itemsAPI.createItem(itemData, imageFiles);
      
      // Refresh user data to get updated credits
      await refreshUser();
      
      // Redirect to profile page after successful submission
      router.push('/profile');
    } catch (error) {
      console.error('Error creating item:', error);
      
      // Handle authentication errors specifically
      if (error.message && (
        error.message.includes('authorization') || 
        error.message.includes('logged in') ||
        error.message.includes('authenticated')
      )) {
        setErrors({ 
          general: 'You must be logged in to create an item. Please log in and try again.' 
        });
        // Optionally redirect to login
        // router.push('/login');
        return;
      }
      console.error('Error details:', error.data);
      
      // Extract error message
      let errorMessage = 'Failed to create item. Please try again.';
      if (error.message) {
        errorMessage = error.message;
      } else if (error.data) {
        // Try to extract message from error data
        if (error.data.detail) {
          if (typeof error.data.detail === 'string') {
            errorMessage = error.data.detail;
          } else if (error.data.detail.message) {
            errorMessage = error.data.detail.message;
            if (error.data.detail.errors && Array.isArray(error.data.detail.errors)) {
              const validationErrors = error.data.detail.errors.join(', ');
              if (validationErrors) {
                errorMessage += `: ${validationErrors}`;
              }
            }
          }
        }
      }
      
      setErrors({ general: errorMessage });
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCancel = () => {
    router.push('/profile');
  };

  return (
    <div className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <h1 className="text-4xl md:text-5xl tracking-tight text-ink mb-8">
        List your item
      </h1>

      {errors.general && (
        <div className="mb-4 p-4 bg-err-wash border border-err/30 rounded-[12px] text-err">
          {errors.general}
        </div>
      )}

      <form onSubmit={handleSubmit} className="divide-y divide-line">
        {/* Section 01 — Photos */}
        <div className="pb-8 space-y-6">
        <p className="microlabel text-ink-faint" aria-hidden="true">01 — Photos</p>
        {/* Image Upload Zone */}
        <div>
          <label className="microlabel text-ink-soft block mb-2">
            Photos *
          </label>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept="image/*"
            onChange={handleImageSelect}
            className="hidden"
            aria-label="Upload photos"
          />
          {images.length === 0 ? (
            <div
              onClick={() => fileInputRef.current?.click()}
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleDrop}
              className="rounded-[20px] border-2 border-dashed border-line hover:border-accent bg-surface p-12 text-center cursor-pointer transition-colors duration-200"
            >
              <div className="mb-4 flex justify-center" aria-hidden="true"><Camera className="w-8 h-8 text-ink-faint" /></div>
              <h3 className="text-lg tracking-tight text-ink mb-2">
                Upload photos
              </h3>
              <p className="text-ink-soft">
                Drag and drop or click to browse
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              <div
                onClick={() => fileInputRef.current?.click()}
                onDragOver={handleDragOver}
                onDragLeave={handleDragLeave}
                onDrop={handleDrop}
                className="rounded-[20px] border-2 border-dashed border-line hover:border-accent bg-surface p-8 text-center cursor-pointer transition-colors duration-200"
              >
                <p className="text-ink-soft">
                  Click or drag to add more photos
                </p>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4">
                {images.map((img) => (
                  <div key={img.id} className="relative aspect-square group">
                    <img
                      src={img.preview}
                      alt="Preview"
                      className="w-full h-full object-cover rounded-[14px] border border-line"
                    />
                    <button
                      type="button"
                      onClick={() => handleRemoveImage(img.id)}
                      className="absolute top-2 right-2 p-1 bg-surface border border-line rounded-full opacity-0 group-hover:opacity-100 transition-opacity"
                      aria-label="Remove image"
                    >
                      <svg
                        className="w-5 h-5 icon-secondary"
                        fill="none"
                        stroke="currentColor"
                        viewBox="0 0 24 24"
                      >
                        <path
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          strokeWidth="2"
                          d="M6 18L18 6M6 6l12 12"
                        />
                      </svg>
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
          {errors.images && (
            <p className="text-sm text-err mt-1">{errors.images}</p>
          )}
        </div>
        </div>

        {/* Section 02 — Details */}
        <div className="py-8 space-y-6">
        <p className="microlabel text-ink-faint" aria-hidden="true">02 — Details</p>
        {/* Title */}
        <div>
          <label htmlFor="title" className="microlabel text-ink-soft block mb-2">
            Item title *
          </label>
          <input
            id="title"
            name="title"
            type="text"
            value={formData.title}
            onChange={handleInputChange}
            placeholder="e.g., Vintage denim jacket"
            className={`input-swapcircle ${errors.title ? 'border-err' : ''}`}
            required
          />
          {errors.title && (
            <p className="text-sm text-err mt-1">{errors.title}</p>
          )}
        </div>

        {/* Description */}
        <div>
          <label htmlFor="description" className="microlabel text-ink-soft block mb-2">
            Description *
          </label>
          <textarea
            id="description"
            name="description"
            value={formData.description}
            onChange={handleInputChange}
            placeholder="Describe the condition, style, and any details..."
            rows={4}
            className={`input-swapcircle ${errors.description ? 'border-err' : ''}`}
            required
          />
          {errors.description && (
            <p className="text-sm text-err mt-1">{errors.description}</p>
          )}
        </div>

        {/* Category */}
        <div>
          <label htmlFor="category" className="microlabel text-ink-soft block mb-2">
            Category *
          </label>
          <select
            id="category"
            name="category"
            value={formData.category}
            onChange={handleInputChange}
            className={`input-swapcircle ${errors.category ? 'border-err' : ''}`}
            required
          >
            <option value="">Select a category</option>
            {CATEGORIES.map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>
          {errors.category && (
            <p className="text-sm text-err mt-1">{errors.category}</p>
          )}
        </div>

        {/* Size */}
        <div>
          <label htmlFor="size" className="microlabel text-ink-soft block mb-2">
            Size *
          </label>
          <select
            id="size"
            name="size"
            value={formData.size}
            onChange={handleInputChange}
            disabled={!formData.category}
            className={`input-swapcircle ${errors.size ? 'border-err' : ''}`}
            required
          >
            <option value="">{formData.category ? 'Select a size' : 'Select a category first'}</option>
            {getSizesForCategory(formData.category).map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </select>
          {errors.size && (
            <p className="text-sm text-err mt-1">{errors.size}</p>
          )}
        </div>

        {/* Campus (read-only from profile) */}
        <div>
          <label className="block text-sm font-medium mb-2 text-swapcircle-primary">
            Campus
          </label>
          <div className="input-swapcircle bg-gray-50 text-swapcircle-secondary cursor-default select-none">
            {userCampus || userUniversity
              ? [userCampus, userUniversity].filter(Boolean).join(', ')
              : <span className="text-gray-400 italic">No campus set</span>}
          </div>
          <p className="text-xs text-swapcircle-tertiary mt-1">
            This is pulled from your profile.{' '}
            <Link href="/profile" className="text-accent hover:underline">
              Not your campus? Update in profile →
            </Link>
          </p>
        </div>

        {/* Availability */}
        <div>
          <label className="block text-sm font-medium mb-2 text-swapcircle-primary">
            Availability
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {[
              { value: 'local', label: 'Local pickup only', sub: 'My campus' },
              { value: 'radius', label: 'Ship to nearby campuses', sub: 'Set radius below' },
            ].map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() => setReach(opt.value)}
                className={`px-4 py-3 border-2 rounded-lg text-left transition-colors ${
                  reach === opt.value
                    ? 'border-swapcircle-primary bg-swapcircle-credit text-swapcircle-blue'
                    : 'border-swapcircle text-swapcircle-secondary hover:border-swapcircle-hover'
                }`}
              >
                <span className="font-medium block">{opt.label}</span>
                <span className="text-xs mt-0.5 block opacity-70">{opt.sub}</span>
              </button>
            ))}
          </div>

          {/* Radius map */}
          {reach === 'radius' && (
            <div className="mt-4">
              {userLat && userLng ? (
                <>
                  <div
                    ref={mapRef}
                    className="w-full h-56 rounded-xl border border-gray-200 overflow-hidden bg-gray-100"
                  />
                  <div className="mt-2 flex items-center justify-between text-sm text-swapcircle-secondary">
                    <span>
                      Radius: <strong>{reachKm} km</strong>
                    </span>
                    {nearbyCount !== null && (
                      <span className="text-ink font-medium">
                        {nearbyCount} {nearbyCount === 1 ? 'campus' : 'campuses'} within {reachKm} km
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-swapcircle-tertiary mt-1">
                    Drag the circle edge to adjust your reach.
                  </p>
                </>
              ) : (
                <p className="mt-3 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-4 py-3">
                  Your campus location isn&apos;t set.{' '}
                  <Link href="/profile" className="underline">
                    Add it in your profile
                  </Link>{' '}
                  to enable radius reach.
                </p>
              )}
            </div>
          )}
        </div>
        </div>

        {/* Section 03 — Condition */}
        <div className="py-8 space-y-6">
        <p className="microlabel text-ink-faint" aria-hidden="true">03 — Condition</p>
        {/* Condition */}
        <div>
          <label className="microlabel text-ink-soft block mb-2">
            Condition *
          </label>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {CONDITIONS.map((cond) => (
              <button
                key={cond}
                type="button"
                onClick={() => handleRadioChange('condition', cond)}
                className={`px-4 py-3 border rounded-full font-medium transition-colors duration-200 ${
                  formData.condition === cond
                    ? 'border-ink bg-ink text-paper'
                    : 'border-line bg-surface text-ink-soft hover:border-ink'
                }`}
              >
                {cond}
              </button>
            ))}
          </div>
          {errors.condition && (
            <p className="text-sm text-err mt-1">{errors.condition}</p>
          )}
        </div>

        {/* Branded */}
        <div>
          <label className="microlabel text-ink-soft block mb-2">
            Branded?
          </label>
          <div className="flex gap-3">
            {['Yes', 'No'].map((option) => (
              <button
                key={option}
                type="button"
                onClick={() => handleRadioChange('branded', option)}
                className={`px-6 py-3 border rounded-full font-medium transition-colors duration-200 ${
                  formData.branded === option
                    ? 'border-ink bg-ink text-paper'
                    : 'border-line bg-surface text-ink-soft hover:border-ink'
                }`}
              >
                {option}
              </button>
            ))}
          </div>
        </div>
        </div>

        {/* Section 04 — Pricing */}
        <div className="py-8 space-y-6">
        <p className="microlabel text-ink-faint" aria-hidden="true">04 — Pricing</p>
        {/* Listing type & pricing */}
        <div>
          <label className="microlabel text-ink-soft block mb-2">
            How can buyers pay? *
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {[
              { id: LISTING_TYPE_CREDITS, label: 'Credits', gated: false },
              { id: LISTING_TYPE_MONEY, label: 'Cash', gated: !canListForMoney },
              { id: LISTING_TYPE_BOTH, label: 'Credits or cash', gated: !canListForMoney },
            ].map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => {
                  if (opt.gated) {
                    setSelectedTierForUpgrade(TIER_CIRCLE);
                    setShowUpgradeModal(true);
                  } else {
                    handleRadioChange('listing_type', opt.id);
                  }
                }}
                className={`relative overflow-hidden px-4 py-3 border rounded-full font-medium transition-colors duration-200 group ${
                  formData.listing_type === opt.id
                    ? 'border-ink bg-ink text-paper'
                    : 'border-line bg-surface text-ink-soft hover:border-ink'
                } ${opt.gated ? 'cursor-pointer' : ''}`}
              >
                {opt.label}
                {opt.gated && (
                  <span className="block text-xs font-normal mt-1">{getTierLabel(getTierRequirement(opt.id))} only</span>
                )}
              </button>
            ))}
          </div>
          {errors.listing_type && (
            <p className="text-sm text-err mt-1">{errors.listing_type}</p>
          )}
        </div>

        {(formData.listing_type === LISTING_TYPE_CREDITS ||
          formData.listing_type === LISTING_TYPE_BOTH) && (
          <div>
            <label htmlFor="credits" className="microlabel text-ink-soft block mb-2">
              Credit price * <span className="text-swapcircle-tertiary text-xs font-normal">({CREDIT_LISTING_MIN}–{CREDIT_LISTING_MAX} credits)</span>
            </label>
            <input
              id="credits"
              name="credits"
              type="number"
              min={CREDIT_LISTING_MIN}
              max={CREDIT_LISTING_MAX}
              step="1"
              value={formData.credits}
              onChange={handleInputChange}
              className={`input-swapcircle ${errors.credits ? 'border-err' : ''}`}
            />
            {errors.credits && (
              <p className="text-sm text-err mt-1">{errors.credits}</p>
            )}
          </div>
        )}

        {(formData.listing_type === LISTING_TYPE_MONEY ||
          formData.listing_type === LISTING_TYPE_BOTH) && (
          <div>
            <label htmlFor="money_price" className="microlabel text-ink-soft block mb-2">
              Cash price * <span className="text-swapcircle-tertiary text-xs font-normal">(up to ${MONEY_LISTING_MAX})</span>
            </label>
            <input
              id="money_price"
              name="money_price"
              type="number"
              min={MONEY_LISTING_MIN}
              max={MONEY_LISTING_MAX}
              step="0.01"
              value={formData.money_price}
              onChange={handleInputChange}
              placeholder="e.g., 25.00"
              className={`input-swapcircle ${errors.money_price ? 'border-err' : ''}`}
            />
            {errors.money_price && (
              <p className="text-sm text-err mt-1">{errors.money_price}</p>
            )}
          </div>
        )}
        </div>

        {/* Form Actions */}
        <div className="flex flex-col sm:flex-row gap-4 pt-6">
          <button
            type="button"
            onClick={handleCancel}
            className="btn-secondary flex-1"
          >
            Cancel
          </button>
          <button
            type="submit"
            className="btn-primary flex-1"
            disabled={isSubmitting}
          >
            {isSubmitting ? 'Submitting...' : 'List item'}
          </button>
        </div>
      </form>

      {/* Upgrade Modal for Tier Information */}
      {showUpgradeModal && selectedTierForUpgrade && (
        <UpgradeModal
          tier={MEMBERSHIP_TIERS[selectedTierForUpgrade]}
          currentTier={user?.membership_tier || TIER_SWAPPER}
          onClose={() => {
            setShowUpgradeModal(false);
            setSelectedTierForUpgrade(null);
          }}
          onConfirm={(tierId) => {
            // Open payment modal instead of processing
            setSelectedTierForPayment(tierId);
            setShowPaymentModal(true);
            setShowUpgradeModal(false);
            setSelectedTierForUpgrade(null);
          }}
          isLoading={isSubmitting}
        />
      )}

      {/* Payment Modal */}
      {showPaymentModal && selectedTierForPayment && (
        <PaymentModal
          tier={MEMBERSHIP_TIERS[selectedTierForPayment]}
          onClose={() => {
            setShowPaymentModal(false);
            setSelectedTierForPayment(null);
          }}
          onConfirm={async (tierId, cardData) => {
            // Process payment
            setIsSubmitting(true);
            try {
              // Simulate payment processing
              await new Promise(r => setTimeout(r, 1500));
              // Close modal and refresh user
              setShowPaymentModal(false);
              setSelectedTierForPayment(null);
              await refreshUser();
            } catch (error) {
              console.error('Payment error:', error);
            } finally {
              setIsSubmitting(false);
            }
          }}
          isLoading={isSubmitting}
        />
      )}
    </div>
  );
}