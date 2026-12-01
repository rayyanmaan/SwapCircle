'use client';

import { useState, useEffect, useRef, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/contexts/AuthContext';
import { itemsAPI } from '@/services/api';

export default function OnboardingPage() {
  const { user, isAuthenticated, loading, patchCurrentUser } = useAuth();
  const router = useRouter();

  const [step, setStep] = useState(1);
  const [universityQuery, setUniversityQuery] = useState('');
  const [suggestions, setSuggestions] = useState([]);
  const [selectedUniversity, setSelectedUniversity] = useState(null);
  const [showDropdown, setShowDropdown] = useState(false);
  const [suggestMode, setSuggestMode] = useState(false);
  const [suggestName, setSuggestName] = useState('');
  const [suggestCountry, setSuggestCountry] = useState('');
  const [fuzzyMatch, setFuzzyMatch] = useState(null); // {match: true, suggestion: {...}}
  const [campusLat, setCampusLat] = useState(null);
  const [campusLng, setCampusLng] = useState(null);
  const [mapLoaded, setMapLoaded] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const debounceRef = useRef(null);
  const mapRef = useRef(null);
  const mapInstanceRef = useRef(null);
  const markerRef = useRef(null);

  // Redirect if already onboarded or not logged in
  useEffect(() => {
    if (loading) return;
    if (!isAuthenticated) {
      router.push('/');
      return;
    }
    if (user?.onboarding_complete === true) {
      router.push('/');
    }
  }, [loading, isAuthenticated, user, router]);

  // Debounced university search
  const searchUniversities = useCallback((q) => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    if (!q || q.length < 2) {
      setSuggestions([]);
      setShowDropdown(false);
      return;
    }
    debounceRef.current = setTimeout(async () => {
      try {
        const results = await itemsAPI.searchUniversities(q);
        setSuggestions(results || []);
        setShowDropdown(true);
      } catch {
        setSuggestions([]);
      }
    }, 300);
  }, []);

  const handleUniversityInput = (e) => {
    const val = e.target.value;
    setUniversityQuery(val);
    setSelectedUniversity(null);
    searchUniversities(val);
  };

  const handleSelectSuggestion = (uni) => {
    setSelectedUniversity(uni);
    setUniversityQuery(uni.name);
    setShowDropdown(false);
    setSuggestions([]);
    if (uni.lat && uni.lng) {
      setCampusLat(uni.lat);
      setCampusLng(uni.lng);
    }
  };

  // Suggest new university
  const handleSuggestSubmit = async () => {
    if (!suggestName.trim() || !suggestCountry.trim()) {
      setError('Please fill in both fields.');
      return;
    }
    setError('');
    try {
      const res = await itemsAPI.suggestUniversity(suggestName.trim(), suggestCountry.trim());
      if (res.match) {
        setFuzzyMatch(res);
      } else {
        // Accepted as new
        setSelectedUniversity({ name: suggestName.trim(), country: suggestCountry.trim() });
        setUniversityQuery(suggestName.trim());
        setSuggestMode(false);
        setFuzzyMatch(null);
      }
    } catch {
      setError('Could not submit university. Try again.');
    }
  };

  const handleAcceptFuzzyMatch = () => {
    const uni = fuzzyMatch.suggestion;
    setSelectedUniversity(uni);
    setUniversityQuery(uni.name);
    setSuggestMode(false);
    setFuzzyMatch(null);
    if (uni.lat && uni.lng) {
      setCampusLat(uni.lat);
      setCampusLng(uni.lng);
    }
  };

  const handleRejectFuzzyMatch = async () => {
    // Force-insert despite similarity
    setSelectedUniversity({ name: suggestName.trim(), country: suggestCountry.trim() });
    setUniversityQuery(suggestName.trim());
    setSuggestMode(false);
    setFuzzyMatch(null);
  };

  const handleStep1Continue = () => {
    if (!selectedUniversity) {
      setError('Please select or add your university.');
      return;
    }
    setError('');
    // Skip map step if no Maps API key configured
    if (!process.env.NEXT_PUBLIC_GOOGLE_MAPS_API_KEY) {
      handleFinish();
    } else {
      setStep(2);
    }
  };

  // Load Google Maps on step 2
  useEffect(() => {
    if (step !== 2) return;
    const apiKey = process.env.NEXT_PUBLIC_GOOGLE_MAPS_API_KEY;
    if (!apiKey) return;

    const loadMap = () => {
      if (!mapRef.current) return;
      const center = campusLat && campusLng
        ? { lat: campusLat, lng: campusLng }
        : { lat: 43.65107, lng: -79.347015 }; // Toronto default

      const map = new window.google.maps.Map(mapRef.current, {
        center,
        zoom: campusLat ? 15 : 10,
        mapTypeControl: false,
        streetViewControl: false,
      });
      mapInstanceRef.current = map;

      const marker = new window.google.maps.Marker({
        position: center,
        map,
        draggable: true,
        title: 'Your campus',
      });
      markerRef.current = marker;
      setCampusLat(center.lat);
      setCampusLng(center.lng);

      marker.addListener('dragend', () => {
        const pos = marker.getPosition();
        setCampusLat(pos.lat());
        setCampusLng(pos.lng());
      });

      map.addListener('click', (e) => {
        marker.setPosition(e.latLng);
        setCampusLat(e.latLng.lat());
        setCampusLng(e.latLng.lng());
      });

      setMapLoaded(true);
    };

    if (window.google && window.google.maps) {
      loadMap();
      return;
    }

    const scriptId = 'google-maps-onboarding';
    if (!document.getElementById(scriptId)) {
      const script = document.createElement('script');
      script.id = scriptId;
      script.src = `https://maps.googleapis.com/maps/api/js?key=${apiKey}`;
      script.async = true;
      script.defer = true;
      script.onload = loadMap;
      document.body.appendChild(script);
    } else {
      document.getElementById(scriptId).addEventListener('load', loadMap);
    }
  }, [step]);

  const handleFinish = async () => {
    setSaving(true);
    setError('');
    const updates = {
      university: selectedUniversity?.name || '',
      campus: selectedUniversity?.campus || '',
      campus_lat: campusLat,
      campus_lng: campusLng,
      onboarding_complete: true,
    };
    const updated = await patchCurrentUser(updates);
    setSaving(false);
    if (!updated) {
      setError('Could not save your profile. Please try again.');
      return;
    }
    router.push('/?welcome=1');
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="w-10 h-10 border-4 border-accent border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col items-center justify-center px-4 py-12">
      <div className="w-full max-w-md">
        {/* Progress */}
        <div className="flex items-center gap-2 mb-8">
          <div className={`flex-1 h-1.5 rounded-full ${step >= 1 ? 'bg-accent' : 'bg-gray-200'}`} />
          <div className={`flex-1 h-1.5 rounded-full ${step >= 2 ? 'bg-accent' : 'bg-gray-200'}`} />
        </div>

        {step === 1 && (
          <div>
            <h1 className="text-2xl font-bold text-gray-900 mb-1">
              Welcome, {user?.full_name?.split(' ')[0] || user?.username}!
            </h1>
            <p className="text-gray-500 mb-6">Let&apos;s set up your campus.</p>

            {!suggestMode ? (
              <>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Your university
                </label>
                <div className="relative">
                  <input
                    type="text"
                    value={universityQuery}
                    onChange={handleUniversityInput}
                    onFocus={() => suggestions.length > 0 && setShowDropdown(true)}
                    placeholder="Search your university..."
                    className="w-full border border-gray-300 rounded-lg px-4 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-green-500"
                  />
                  {showDropdown && suggestions.length > 0 && (
                    <ul className="absolute z-10 w-full bg-white border border-gray-200 rounded-lg shadow-lg mt-1 max-h-56 overflow-y-auto">
                      {suggestions.map((uni, i) => (
                        <li
                          key={i}
                          className="px-4 py-2.5 hover:bg-accent-wash cursor-pointer text-sm"
                          onMouseDown={() => handleSelectSuggestion(uni)}
                        >
                          <span className="font-medium">{uni.name}</span>
                          {uni.country && (
                            <span className="text-gray-400 ml-2 text-xs">{uni.country}</span>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                {selectedUniversity && (
                  <p className="text-accent text-sm mt-2">
                    ✓ {selectedUniversity.name}
                  </p>
                )}
                <button
                  type="button"
                  onClick={() => { setSuggestMode(true); setError(''); }}
                  className="mt-3 text-sm text-accent hover:underline"
                >
                  Can&apos;t find your university? Add it →
                </button>
              </>
            ) : (
              <>
                <h2 className="text-base font-semibold text-gray-800 mb-4">Add your university</h2>
                {fuzzyMatch ? (
                  <div className="bg-yellow-50 border border-yellow-200 rounded-lg p-4 mb-4">
                    <p className="text-sm text-yellow-800 mb-3">
                      We found a similar university: <strong>{fuzzyMatch.suggestion.name}</strong>
                      {fuzzyMatch.suggestion.country && ` (${fuzzyMatch.suggestion.country})`}. Is this yours?
                    </p>
                    <div className="flex gap-2">
                      <button
                        onClick={handleAcceptFuzzyMatch}
                        className="flex-1 bg-accent text-white text-sm py-2 rounded-lg font-medium"
                      >
                        Yes, that&apos;s mine
                      </button>
                      <button
                        onClick={handleRejectFuzzyMatch}
                        className="flex-1 border border-gray-300 text-sm py-2 rounded-lg"
                      >
                        No, add mine
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    <input
                      type="text"
                      value={suggestName}
                      onChange={(e) => setSuggestName(e.target.value)}
                      placeholder="University name"
                      className="w-full border border-gray-300 rounded-lg px-4 py-3 text-sm mb-3 focus:outline-none focus:ring-2 focus:ring-green-500"
                    />
                    <input
                      type="text"
                      value={suggestCountry}
                      onChange={(e) => setSuggestCountry(e.target.value)}
                      placeholder="Country (e.g. Canada)"
                      className="w-full border border-gray-300 rounded-lg px-4 py-3 text-sm mb-3 focus:outline-none focus:ring-2 focus:ring-green-500"
                    />
                    <button
                      onClick={handleSuggestSubmit}
                      className="w-full bg-accent text-white py-2.5 rounded-lg font-medium text-sm"
                    >
                      Submit
                    </button>
                    <button
                      onClick={() => { setSuggestMode(false); setError(''); }}
                      className="mt-2 w-full text-sm text-gray-500 hover:underline"
                    >
                      Back to search
                    </button>
                  </>
                )}
              </>
            )}

            {error && <p className="text-red-500 text-sm mt-3">{error}</p>}

            <button
              onClick={handleStep1Continue}
              className="mt-6 w-full bg-accent hover:bg-accent-deep text-white font-semibold py-3 rounded-lg transition-colors"
            >
              Continue
            </button>
          </div>
        )}

        {step === 2 && (
          <div>
            <h1 className="text-2xl font-bold text-gray-900 mb-1">Confirm your location</h1>
            <p className="text-gray-500 mb-4 text-sm">
              Drag the pin or tap the map to set your campus location. This helps us show you nearby swaps.
            </p>

            <div
              ref={mapRef}
              className="w-full h-64 rounded-xl border border-gray-200 overflow-hidden mb-4 bg-gray-100"
            >
              {!mapLoaded && (
                <div className="flex items-center justify-center h-full text-gray-400 text-sm">
                  Loading map…
                </div>
              )}
            </div>

            {campusLat && campusLng && (
              <p className="text-xs text-gray-400 mb-4 text-center">
                {campusLat.toFixed(5)}, {campusLng.toFixed(5)}
              </p>
            )}

            {error && <p className="text-red-500 text-sm mb-3">{error}</p>}

            <button
              onClick={handleFinish}
              disabled={saving}
              className="w-full bg-accent hover:bg-accent-deep disabled:opacity-50 text-white font-semibold py-3 rounded-lg transition-colors"
            >
              {saving ? 'Saving…' : "I'm all set!"}
            </button>
            <button
              onClick={() => setStep(1)}
              className="mt-2 w-full text-sm text-gray-400 hover:underline"
            >
              Back
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
