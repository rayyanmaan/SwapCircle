'use client';

import { useState, useEffect, useRef, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { useAuth } from '@/contexts/AuthContext';
import { userAPI, itemsAPI } from '@/services/api';
import { getImageUrl } from '@/utils/itemParser';
import { TIER_SWAPPER, TIER_CURATOR, TIER_CIRCLE, SIZE_GROUPS } from '@/config/constants';
import ImageUploadModal from './ImageUploadModal';
import ConfirmationModal from './ConfirmationModal';
import { Swap, Bookmark, Diamond, Garment } from '@/components/icons';

export default function Settings() {
  const router = useRouter();
  const { user: authUser, isAuthenticated, setDevTier, patchCurrentUser } = useAuth();
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);
  const [editForm, setEditForm] = useState({
    full_name: '',
    username: '',
    bio: '',
    location: '',
    instagram_handle: '',
    whatsapp_number: '',
    facebook_url: '',
    twitter_handle: '',
    linkedin_url: '',
  });
  const [mySizes, setMySizes] = useState({ tops: '', bottoms: '', shoes: '' });

  // University / campus search state
  const [uniQuery, setUniQuery] = useState('');
  const [uniSuggestions, setUniSuggestions] = useState([]);
  const [uniDropdownOpen, setUniDropdownOpen] = useState(false);
  const [selectedUniversity, setSelectedUniversity] = useState(null); // {name, country, campuses:[]}
  const [campusQuery, setCampusQuery] = useState('');
  const [campusSuggestions, setCampusSuggestions] = useState([]);
  const [campusDropdownOpen, setCampusDropdownOpen] = useState(false);
  const [suggestMode, setSuggestMode] = useState(false);
  const [suggestName, setSuggestName] = useState('');
  const [suggestCountry, setSuggestCountry] = useState('');
  const [fuzzyMatch, setFuzzyMatch] = useState(null);
  const uniDebounceRef = useRef(null);
  const uniDropdownRef = useRef(null);
  const campusDropdownRef = useRef(null);
  const [profilePicFile, setProfilePicFile] = useState(null);
  const [profilePicPreview, setProfilePicPreview] = useState(null);
  const [uploadingPic, setUploadingPic] = useState(false);
  const [successMessage, setSuccessMessage] = useState(null);
  const [showDevMenu, setShowDevMenu] = useState(false);
  const [showUploadModal, setShowUploadModal] = useState(false);
  const [showRemoveConfirm, setShowRemoveConfirm] = useState(false);

  // Fetch user data
  useEffect(() => {
    const fetchUserData = async () => {
      if (!isAuthenticated || !authUser) {
        setLoading(false);
        return;
      }

      try {
        setLoading(true);
        setError(null);

        const userData = await userAPI.getUser(authUser.id);

        setUser({
          id: userData.id,
          name: userData.full_name || userData.username || 'User',
          username: userData.username,
          email: userData.email || '',
          avatar: (userData.full_name || userData.username || 'U')[0].toUpperCase(),
          profile_pic: userData.profile_pic || null,
          bio: userData.bio || '',
          location: userData.location || '',
          instagram_handle: userData.instagram_handle || '',
          whatsapp_number: userData.whatsapp_number || '',
          facebook_url: userData.facebook_url || '',
          twitter_handle: userData.twitter_handle || '',
          linkedin_url: userData.linkedin_url || '',
        });

        // Initialize edit form
        setEditForm({
          full_name: userData.full_name || '',
          username: userData.username || '',
          bio: userData.bio || '',
          location: userData.location || '',
          instagram_handle: userData.instagram_handle || '',
          whatsapp_number: userData.whatsapp_number || '',
          facebook_url: userData.facebook_url || '',
          twitter_handle: userData.twitter_handle || '',
          linkedin_url: userData.linkedin_url || '',
        });

        setMySizes({
          tops: userData.sizes?.tops || '',
          bottoms: userData.sizes?.bottoms || '',
          shoes: userData.sizes?.shoes || '',
        });

        // Pre-fill university / campus from profile
        if (userData.university) {
          setSelectedUniversity({ name: userData.university, country: '', campuses: [] });
          setUniQuery(userData.university);
        }
        if (userData.campus) {
          setCampusQuery(userData.campus);
        }

        // Set profile picture preview if available
        if (userData.profile_pic) {
          setProfilePicPreview(getImageUrl({ url: userData.profile_pic }));
        } else {
          setProfilePicPreview(null);
        }
      } catch (err) {
        console.error('Error fetching user data:', err);
        setError(err.message || 'Failed to load settings');
      } finally {
        setLoading(false);
      }
    };

    fetchUserData();
  }, [isAuthenticated, authUser]);

  // Dev menu keyboard shortcut (Ctrl+Shift+D)
  useEffect(() => {
    if (process.env.NODE_ENV !== 'development') return;

    const handleKeyDown = (e) => {
      if (e.ctrlKey && e.shiftKey && e.code === 'KeyD') {
        e.preventDefault();
        setShowDevMenu((prev) => !prev);
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  // ── University search ────────────────────────────────────────────────────

  const searchUniversities = useCallback((q) => {
    if (uniDebounceRef.current) clearTimeout(uniDebounceRef.current);
    if (!q || q.length < 2) { setUniSuggestions([]); setUniDropdownOpen(false); return; }
    uniDebounceRef.current = setTimeout(async () => {
      try {
        const results = await itemsAPI.searchUniversities(q);
        setUniSuggestions(results || []);
        setUniDropdownOpen(true);
      } catch { setUniSuggestions([]); }
    }, 300);
  }, []);

  const handleUniInput = (e) => {
    const val = e.target.value;
    setUniQuery(val);
    setSelectedUniversity(null);
    setCampusQuery('');
    searchUniversities(val);
  };

  const handleSelectUniversity = (uni) => {
    setSelectedUniversity(uni);
    setUniQuery(uni.name);
    setUniDropdownOpen(false);
    setUniSuggestions([]);
    setCampusQuery('');
    // Populate campus autocomplete from the university's campuses array
    setCampusSuggestions(uni.campuses || []);
  };

  const handleCampusInput = (e) => {
    const val = e.target.value;
    setCampusQuery(val);
    if (selectedUniversity?.campuses?.length) {
      const filtered = selectedUniversity.campuses.filter((c) =>
        c.toLowerCase().includes(val.toLowerCase())
      );
      setCampusSuggestions(filtered);
      setCampusDropdownOpen(filtered.length > 0);
    }
  };

  // Click-outside closers
  useEffect(() => {
    const h = (e) => {
      if (uniDropdownRef.current && !uniDropdownRef.current.contains(e.target)) setUniDropdownOpen(false);
    };
    document.addEventListener('mousedown', h);
    return () => document.removeEventListener('mousedown', h);
  }, []);

  useEffect(() => {
    const h = (e) => {
      if (campusDropdownRef.current && !campusDropdownRef.current.contains(e.target)) setCampusDropdownOpen(false);
    };
    document.addEventListener('mousedown', h);
    return () => document.removeEventListener('mousedown', h);
  }, []);

  // ── Suggest new university ───────────────────────────────────────────────

  const handleSuggestSubmit = async () => {
    if (!suggestName.trim() || !suggestCountry.trim()) return;
    try {
      const res = await itemsAPI.suggestUniversity(suggestName.trim(), suggestCountry.trim());
      if (res.match) {
        setFuzzyMatch(res);
      } else {
        const uni = { name: suggestName.trim(), country: suggestCountry.trim(), campuses: [] };
        handleSelectUniversity(uni);
        setSuggestMode(false);
        setFuzzyMatch(null);
      }
    } catch { /* silent */ }
  };

  const profilePicInputRef = useRef(null);

  const validateProfilePic = (file) => {
    // Validate file type
    const allowedTypes = ['image/jpeg', 'image/jpg', 'image/png', 'image/gif', 'image/webp'];
    if (!allowedTypes.includes(file.type)) {
      setError('Invalid file type. Please upload a JPEG, PNG, GIF, or WebP image.');
      setSuccessMessage(null);
      return false;
    }

    // Validate file size (5MB max)
    const maxSize = 5 * 1024 * 1024; // 5MB
    if (file.size > maxSize) {
      setError('File too large. Maximum size is 5MB.');
      setSuccessMessage(null);
      return false;
    }

    if (file.size === 0) {
      setError('File is empty.');
      setSuccessMessage(null);
      return false;
    }

    return true;
  };

  const processProfilePic = (file) => {
    if (!validateProfilePic(file)) return;

    setError(null);
    setSuccessMessage(null);
    setProfilePicFile(file);

    // Create preview
    const reader = new FileReader();
    reader.onloadend = () => {
      setProfilePicPreview(reader.result);
    };
    reader.readAsDataURL(file);
  };

  const handleProfilePicChange = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    processProfilePic(file);
  };

  const handleProfilePicDragOver = (e) => {
    e.preventDefault();
    e.stopPropagation();
    e.currentTarget.classList.add('ring-2', 'ring-swapcircle-primary');
  };

  const handleProfilePicDragLeave = (e) => {
    e.preventDefault();
    e.stopPropagation();
    e.currentTarget.classList.remove('ring-2', 'ring-swapcircle-primary');
  };

  const handleProfilePicDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    e.currentTarget.classList.remove('ring-2', 'ring-swapcircle-primary');

    const files = Array.from(e.dataTransfer.files).filter((file) =>
      file.type.startsWith('image/')
    );
    if (files.length > 0) {
      processProfilePic(files[0]);
    }
  };

  const handleProfilePicUpload = async () => {
    if (!profilePicFile || !authUser) return;

    setUploadingPic(true);
    setError(null);
    try {
      const updatedUser = await userAPI.uploadProfilePicture(authUser.id, profilePicFile);
      
      // Update local state
      setUser(prev => prev ? {
        ...prev,
        profile_pic: updatedUser.profile_pic,
      } : null);

      setProfilePicFile(null);
      // Keep preview as the uploaded image URL
      if (updatedUser.profile_pic) {
        setProfilePicPreview(getImageUrl({ url: updatedUser.profile_pic }));
      }
      
      setError(null);
      setSuccessMessage('Profile picture uploaded successfully!');
      
      // Clear success message after 4 seconds
      setTimeout(() => {
        setSuccessMessage(null);
      }, 4000);
    } catch (err) {
      console.error('Error uploading profile picture:', err);
      setError(err.message || 'Failed to upload profile picture');
      setSuccessMessage(null);
    } finally {
      setUploadingPic(false);
    }
  };

  const handleSave = async () => {
    if (!authUser) return;

    setSaving(true);
    setError(null);
    try {
      const updates = {
        full_name: editForm.full_name || null,
        username: editForm.username,
        bio: editForm.bio || null,
        location: editForm.location || null,
        instagram_handle: editForm.instagram_handle || null,
        whatsapp_number: editForm.whatsapp_number || null,
        facebook_url: editForm.facebook_url || null,
        twitter_handle: editForm.twitter_handle || null,
        linkedin_url: editForm.linkedin_url || null,
        university: selectedUniversity?.name || uniQuery || null,
        campus: campusQuery || null,
        campus_lat: selectedUniversity?.lat ?? null,
        campus_lng: selectedUniversity?.lng ?? null,
        onboarding_complete: true,
        sizes: {
          tops: mySizes.tops || null,
          bottoms: mySizes.bottoms || null,
          shoes: mySizes.shoes || null,
        },
      };

      // Single PATCH — updates AuthContext, localStorage, and backend atomically
      const updatedUser = await patchCurrentUser(updates);
      if (!updatedUser) throw new Error('Failed to save profile.');

      // Update local display state
      setUser(prev => prev ? {
        ...prev,
        name: updatedUser.full_name || updatedUser.username || 'User',
        username: updatedUser.username,
        bio: updatedUser.bio || '',
        location: updatedUser.location || '',
        instagram_handle: updatedUser.instagram_handle || '',
        whatsapp_number: updatedUser.whatsapp_number || '',
        facebook_url: updatedUser.facebook_url || '',
        twitter_handle: updatedUser.twitter_handle || '',
        linkedin_url: updatedUser.linkedin_url || '',
      } : null);

      setError(null);
      setSuccessMessage('Profile updated successfully!');
    } catch (err) {
      console.error('Error updating profile:', err);
      const errorMessage = err.message || err.detail || 'Failed to update profile';
      setError(errorMessage);
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="text-center py-12">
          <div className="w-8 h-8 is-round rounded-full border-2 border-line border-t-ink animate-spin mx-auto mb-4" aria-hidden="true"></div>
          <p className="text-ink-soft">Loading settings...</p>
        </div>
      </div>
    );
  }

  if (!isAuthenticated || !user) {
    return (
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="text-center py-12">
          <div className="flex justify-center text-ink-faint mb-4" aria-hidden="true"><Garment className="w-12 h-12" /></div>
          <p className="text-ink-soft mb-4">Please log in to view settings</p>
          <Link href="/" className="btn-primary">Go to Home</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <h1 className="text-4xl md:text-5xl tracking-tight mb-8">Settings</h1>

      {error && (
        <div className="mb-6 p-4 bg-err-wash border border-err/40 rounded-2xl text-err flex items-center gap-2">
          <svg className="w-5 h-5 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <span>{error}</span>
        </div>
      )}

      {successMessage && (
        <div className="mb-6 p-4 bg-ok-wash border border-ok/40 rounded-2xl text-ok flex items-center gap-2 animate-fade-in">
          <svg className="w-5 h-5 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M5 13l4 4L19 7" />
          </svg>
          <span>{successMessage}</span>
        </div>
      )}

      <div className="space-y-6">
        {/* Profile Picture Section */}
        <div className="bg-surface border border-line rounded-[20px] p-6 md:p-8">
          <h2 className="text-2xl mb-4">Profile Picture</h2>
          <input
            ref={profilePicInputRef}
            type="file"
            accept="image/jpeg,image/jpg,image/png,image/gif,image/webp"
            onChange={handleProfilePicChange}
            className="hidden"
            aria-label="Upload profile picture"
          />

          <div className="flex flex-col items-start gap-4">
            {/* Profile Picture Display */}
            <div className="w-24 h-24 rounded-full border-2 border-ink bg-accent flex items-center justify-center overflow-hidden flex-shrink-0">
              {profilePicPreview ? (
                <img
                  src={profilePicPreview}
                  alt={user.name}
                  className="w-full h-full object-cover"
                />
              ) : (user.profile_pic && getImageUrl({ url: user.profile_pic })) ? (
                <img
                  src={getImageUrl({ url: user.profile_pic })}
                  alt={user.name}
                  className="w-full h-full object-cover"
                />
              ) : (
                <span className="text-white font-display text-4xl">
                  {user.avatar}
                </span>
              )}
            </div>

            {/* Action Links Row */}
            <div className="flex gap-4">
              {/* Change Photo Link */}
              <button
                type="button"
                onClick={() => setShowUploadModal(true)}
                disabled={uploadingPic}
                className="text-accent hover:text-accent-deep hover:underline text-sm font-medium transition-colors duration-200 disabled:opacity-50 cursor-pointer bg-none border-none p-0"
              >
                Change photo
              </button>

              {/* Remove Link - Only show if has photo and not uploading */}
              {(profilePicPreview || (user.profile_pic && getImageUrl({ url: user.profile_pic }))) && !profilePicFile && (
                <button
                  type="button"
                  onClick={() => setShowRemoveConfirm(true)}
                  disabled={uploadingPic}
                  className="text-err hover:text-[#A83224] hover:underline text-sm font-medium transition-colors duration-200 disabled:opacity-50 cursor-pointer bg-none border-none p-0"
                >
                  Remove
                </button>
              )}
            </div>

            {/* Preview and Upload Section */}
            {profilePicFile && (
              <div className="w-full max-w-xs p-4 border border-line rounded-2xl bg-paper">
                <div className="flex items-center gap-4 mb-4">
                  <img
                    src={profilePicPreview}
                    alt="Preview"
                    className="w-16 h-16 rounded-full border-2 border-ink object-cover"
                  />
                  <div className="flex-1">
                    <p className="text-sm text-ink font-medium">{profilePicFile.name}</p>
                    <p className="microlabel text-ink-faint">
                      {(profilePicFile.size / 1024).toFixed(1)} KB
                    </p>
                  </div>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setProfilePicFile(null);
                      setProfilePicPreview(null);
                    }}
                    className="flex-1 py-2 border border-ink text-ink hover:bg-ink hover:text-paper rounded-full text-sm font-medium transition-colors duration-200 disabled:opacity-50"
                    disabled={uploadingPic}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={handleProfilePicUpload}
                    disabled={uploadingPic}
                    className="flex-1 py-2 bg-ink text-paper border border-ink hover:bg-accent hover:border-accent rounded-full text-sm font-medium transition-colors duration-200 disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {uploadingPic ? 'Uploading...' : 'Upload'}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Profile Information Section */}
        <div className="bg-surface border border-line rounded-[20px] p-6 md:p-8">
          <h2 className="text-2xl mb-4">Profile Information</h2>
          <div className="space-y-4">
            <div>
              <label className="microlabel block text-ink-soft mb-2">
                Full Name
              </label>
              <input
                type="text"
                value={editForm.full_name}
                onChange={(e) => setEditForm({ ...editForm, full_name: e.target.value })}
                className="input-swapcircle"
                placeholder="Full Name"
              />
            </div>
            <div>
              <label className="microlabel block text-ink-soft mb-2">
                Username *
              </label>
              <input
                type="text"
                value={editForm.username}
                onChange={(e) => setEditForm({ ...editForm, username: e.target.value })}
                className="input-swapcircle"
                placeholder="Username"
                required
              />
            </div>
            <div>
              <label className="microlabel block text-ink-soft mb-2">
                Bio
              </label>
              <textarea
                value={editForm.bio}
                onChange={(e) => setEditForm({ ...editForm, bio: e.target.value })}
                className="input-swapcircle resize-none"
                placeholder="Tell us about yourself..."
                rows={4}
                maxLength={500}
              />
              <p className="text-xs text-gray-500 mt-1">{editForm.bio.length}/500 characters</p>
            </div>

            {/* University search */}
            <div>
              <label className="microlabel block text-ink-soft mb-2">University</label>

              {!suggestMode ? (
                <>
                  <div className="relative" ref={uniDropdownRef}>
                    <input
                      type="text"
                      value={uniQuery}
                      onChange={handleUniInput}
                      onFocus={() => uniSuggestions.length > 0 && setUniDropdownOpen(true)}
                      placeholder="Search your university…"
                      className="input-swapcircle"
                    />
                    {uniDropdownOpen && uniSuggestions.length > 0 && (
                      <ul className="absolute z-20 left-0 right-0 mt-1 bg-white border border-gray-200 rounded-xl shadow-lg max-h-56 overflow-y-auto">
                        {uniSuggestions.map((uni, i) => (
                          <li
                            key={i}
                            className="px-4 py-2.5 hover:bg-accent-wash cursor-pointer text-sm border-b border-gray-100 last:border-0"
                            onMouseDown={() => handleSelectUniversity(uni)}
                          >
                            <span className="font-medium text-gray-900">{uni.name}</span>
                            {uni.country && <span className="ml-2 text-xs text-gray-400">{uni.country}</span>}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                  {!selectedUniversity && (
                    <button
                      type="button"
                      onClick={() => { setSuggestMode(true); setFuzzyMatch(null); }}
                      className="mt-1.5 text-xs text-ink-soft hover:underline"
                    >
                      Can&apos;t find your university? Add it →
                    </button>
                  )}
                </>
              ) : (
                <div className="border border-gray-200 rounded-xl p-4 bg-gray-50">
                  {fuzzyMatch ? (
                    <>
                      <p className="text-sm text-yellow-800 bg-yellow-50 border border-yellow-200 rounded-lg px-3 py-2 mb-3">
                        We found a similar university: <strong>{fuzzyMatch.suggestion.name}</strong>
                        {fuzzyMatch.suggestion.country && ` (${fuzzyMatch.suggestion.country})`}. Is this yours?
                      </p>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => { handleSelectUniversity(fuzzyMatch.suggestion); setSuggestMode(false); setFuzzyMatch(null); }}
                          className="flex-1 bg-accent text-white text-sm py-2 rounded-lg font-medium"
                        >
                          Yes, that&apos;s mine
                        </button>
                        <button
                          type="button"
                          onClick={() => { handleSelectUniversity({ name: suggestName.trim(), country: suggestCountry.trim(), campuses: [] }); setSuggestMode(false); setFuzzyMatch(null); }}
                          className="flex-1 border border-gray-300 text-gray-700 text-sm py-2 rounded-lg"
                        >
                          No, add mine
                        </button>
                      </div>
                    </>
                  ) : (
                    <>
                      <p className="text-sm font-semibold text-gray-800 mb-3">Add your university</p>
                      <input
                        type="text"
                        value={suggestName}
                        onChange={(e) => setSuggestName(e.target.value)}
                        placeholder="University name"
                        className="input-swapcircle mb-2 text-gray-900 placeholder-gray-400 bg-white"
                      />
                      <input
                        type="text"
                        value={suggestCountry}
                        onChange={(e) => setSuggestCountry(e.target.value)}
                        placeholder="Country (e.g. Canada)"
                        className="input-swapcircle mb-3 text-gray-900 placeholder-gray-400 bg-white"
                      />
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={handleSuggestSubmit}
                          className="flex-1 bg-accent text-white text-sm py-2 rounded-lg font-medium"
                        >
                          Submit
                        </button>
                        <button
                          type="button"
                          onClick={() => { setSuggestMode(false); setFuzzyMatch(null); }}
                          className="flex-1 border border-gray-300 text-gray-600 text-sm py-2 rounded-lg"
                        >
                          Cancel
                        </button>
                      </div>
                    </>
                  )}
                </div>
              )}
            </div>

            {/* Campus input */}
            {(selectedUniversity || campusQuery) && (
              <div>
                <label className="block text-sm font-medium text-gray-600 mb-1">Campus</label>
                <div className="relative" ref={campusDropdownRef}>
                  <input
                    type="text"
                    value={campusQuery}
                    onChange={handleCampusInput}
                    onFocus={() => campusSuggestions.length > 0 && setCampusDropdownOpen(true)}
                    placeholder="e.g. St. George, Main campus…"
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-green-500 text-gray-900 placeholder-gray-400 bg-white"
                  />
                  {campusDropdownOpen && campusSuggestions.length > 0 && (
                    <ul className="absolute z-20 left-0 right-0 mt-1 bg-white border border-gray-200 rounded-xl shadow-lg max-h-40 overflow-y-auto">
                      {campusSuggestions.map((c, i) => (
                        <li
                          key={i}
                          className="px-4 py-2.5 hover:bg-accent-wash cursor-pointer text-sm text-gray-900"
                          onMouseDown={() => { setCampusQuery(c); setCampusDropdownOpen(false); }}
                        >
                          {c}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                <p className="text-xs text-gray-400 mt-1">
                  This is used to show you relevant items on Browse.
                </p>
              </div>
            )}

            <div>
              <label className="microlabel block text-ink-soft mb-2">
                Email
              </label>
              <input
                type="email"
                value={user.email}
                disabled
                className="w-full px-3 py-2 border border-gray-200 rounded-lg bg-gray-100 text-gray-400 cursor-not-allowed"
              />
              <p className="text-xs text-gray-400 mt-1">Email cannot be changed</p>
            </div>
          </div>
        </div>

        {/* Social Media Section */}
        <div className="bg-surface border border-line rounded-[20px] p-6 md:p-8">
          <h2 className="text-2xl mb-4">Social Media</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="microlabel block text-ink-soft mb-2">
                Instagram Handle
              </label>
              <input
                type="text"
                value={editForm.instagram_handle}
                onChange={(e) => setEditForm({ ...editForm, instagram_handle: e.target.value })}
                className="input-swapcircle"
                placeholder="@username"
              />
            </div>
            <div>
              <label className="microlabel block text-ink-soft mb-2">
                WhatsApp Number
              </label>
              <input
                type="text"
                value={editForm.whatsapp_number}
                onChange={(e) => setEditForm({ ...editForm, whatsapp_number: e.target.value })}
                className="input-swapcircle"
                placeholder="+1234567890"
              />
            </div>
            <div>
              <label className="microlabel block text-ink-soft mb-2">
                Facebook URL
              </label>
              <input
                type="url"
                value={editForm.facebook_url}
                onChange={(e) => setEditForm({ ...editForm, facebook_url: e.target.value })}
                className="input-swapcircle"
                placeholder="https://facebook.com/username"
              />
            </div>
            <div>
              <label className="microlabel block text-ink-soft mb-2">
                Twitter/X Handle
              </label>
              <input
                type="text"
                value={editForm.twitter_handle}
                onChange={(e) => setEditForm({ ...editForm, twitter_handle: e.target.value })}
                className="input-swapcircle"
                placeholder="@username"
              />
            </div>
            <div>
              <label className="microlabel block text-ink-soft mb-2">
                LinkedIn URL
              </label>
              <input
                type="url"
                value={editForm.linkedin_url}
                onChange={(e) => setEditForm({ ...editForm, linkedin_url: e.target.value })}
                className="input-swapcircle"
                placeholder="https://linkedin.com/in/username"
              />
            </div>
          </div>
        </div>

        {/* My sizes Section */}
        <div className="bg-surface border border-line rounded-[20px] p-6 md:p-8" data-testid="my-sizes-settings">
          <h2 className="text-2xl mb-1">My sizes</h2>
          <p className="text-sm text-ink-soft mb-4">Used for the My sizes filter in browse.</p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {[
              { key: 'tops', label: 'Tops', hint: 'Tops, dresses, jackets and sweaters' },
              { key: 'bottoms', label: 'Bottoms', hint: null },
              { key: 'shoes', label: 'Shoes', hint: null },
            ].map(({ key, label, hint }) => (
              <div key={key}>
                <label htmlFor={`my-size-${key}`} className="microlabel block text-ink-soft mb-2">
                  {label}
                </label>
                <select
                  id={`my-size-${key}`}
                  value={mySizes[key]}
                  onChange={(e) => setMySizes({ ...mySizes, [key]: e.target.value })}
                  className="input-swapcircle"
                >
                  <option value="">Not set</option>
                  {SIZE_GROUPS[key].map((size) => (
                    <option key={size} value={size}>
                      {size}
                    </option>
                  ))}
                </select>
                {hint && <p className="text-xs text-ink-faint mt-1">{hint}</p>}
              </div>
            ))}
          </div>
        </div>

        {/* Membership & Credits Section */}
        <div className="border-t border-gray-200 pt-8">
          <h2 className="heading-primary text-xl font-semibold mb-4">Membership & Credits</h2>
          <div className="bg-white rounded-lg p-6 border border-gray-200">
            <div className="flex items-center justify-between flex-wrap gap-4">
              <div>
                <p className="text-gray-400 text-sm mb-1">Manage your membership tier and view credit information</p>
                <p className="text-gray-600 text-sm">Upgrade to higher tiers to unlock more features and earn monthly bonus credits</p>
              </div>
              <Link
                href="/membership"
                className="btn-primary whitespace-nowrap"
              >
                View Membership Tiers
              </Link>
            </div>
          </div>
        </div>

        {/* Dev Menu (Development Only) */}
        {showDevMenu && process.env.NODE_ENV === 'development' && (
          <div className="border-t border-warn/40 pt-8 bg-warn-wash p-6 rounded-lg border border-warn/40">
            <h2 className="heading-primary text-lg font-semibold mb-4 flex items-center gap-2">
              Dev Mode
            </h2>
            <p className="text-sm text-gray-500 mb-4">
              Click a tier to temporarily switch for testing (clears on refresh)
            </p>
            <div className="flex gap-3 flex-wrap">
              <button
                onClick={() => setDevTier(TIER_SWAPPER)}
                className={`px-4 py-2 rounded-lg font-medium transition-colors ${
                  authUser?.membership_tier === TIER_SWAPPER
                    ? 'bg-accent text-white'
                    : 'border border-accent text-accent hover:bg-accent-wash'
                }`}
              >
                <span className="inline-flex items-center gap-2"><Swap className="w-4 h-4" /> Swapper</span>
              </button>
              <button
                onClick={() => setDevTier(TIER_CURATOR)}
                className={`px-4 py-2 rounded-lg font-medium transition-colors ${
                  authUser?.membership_tier === TIER_CURATOR
                    ? 'bg-accent text-white'
                    : 'border border-accent text-accent hover:bg-accent-wash'
                }`}
              >
                <span className="inline-flex items-center gap-2"><Bookmark className="w-4 h-4" /> Curator</span>
              </button>
              <button
                onClick={() => setDevTier(TIER_CIRCLE)}
                className={`px-4 py-2 rounded-lg font-medium transition-colors ${
                  authUser?.membership_tier === TIER_CIRCLE
                    ? 'bg-accent text-white'
                    : 'border border-accent text-accent hover:bg-accent-wash'
                }`}
              >
                <span className="inline-flex items-center gap-2"><Diamond className="w-4 h-4" /> Circle</span>
              </button>
              <button
                onClick={() => setDevTier(null)}
                className="px-4 py-2 rounded-lg font-medium border border-gray-300 text-gray-600 hover:bg-gray-50 transition-colors"
              >
                Reset to Actual
              </button>
            </div>
          </div>
        )}

        {/* Save Button */}
        <div className="flex gap-3 pt-4 border-t border-gray-200">
          <button
            onClick={handleSave}
            disabled={saving || uploadingPic}
            className="btn-primary px-6 py-2 rounded-lg disabled:opacity-50"
          >
            {saving ? 'Saving...' : 'Save Changes'}
          </button>
          <Link
            href="/profile"
            className="px-6 py-2 border border-gray-300 rounded-lg text-gray-600 hover:bg-gray-100"
          >
            Cancel
          </Link>
        </div>

        {/* Image Upload Modal */}
        <ImageUploadModal
          isOpen={showUploadModal}
          onClose={() => {
            setShowUploadModal(false);
            setProfilePicFile(null);
            setProfilePicPreview(null);
          }}
          onUpload={async (file) => {
            setProfilePicFile(file);
            setUploadingPic(true);
            setError(null);
            try {
              const updatedUser = await userAPI.uploadProfilePicture(authUser.id, file);
              setUser(prev => prev ? {
                ...prev,
                profile_pic: updatedUser.profile_pic,
              } : null);
              setProfilePicFile(null);
              if (updatedUser.profile_pic) {
                setProfilePicPreview(getImageUrl({ url: updatedUser.profile_pic }));
              }
              setError(null);
              setSuccessMessage('Profile picture uploaded successfully!');
              setTimeout(() => setSuccessMessage(null), 4000);
            } catch (err) {
              console.error('Error uploading profile picture:', err);
              setError(err.message || 'Failed to upload profile picture');
            } finally {
              setUploadingPic(false);
            }
          }}
          isLoading={uploadingPic}
        />

        {/* Remove Confirmation Modal */}
        <ConfirmationModal
          isOpen={showRemoveConfirm}
          title="Remove Profile Photo?"
          message="Are you sure you want to remove your profile photo? It will be replaced with your name initial."
          confirmText="Remove"
          cancelText="Cancel"
          variant="danger"
          isLoading={uploadingPic}
          onConfirm={async () => {
            try {
              if (!authUser) return;
              setUploadingPic(true);
              await userAPI.removeProfilePicture(authUser.id);
              setUser(prev => prev ? { ...prev, profile_pic: null } : null);
              setProfilePicPreview(null);
              setError(null);
              setSuccessMessage('Profile picture removed successfully!');
              setShowRemoveConfirm(false);
              setTimeout(() => setSuccessMessage(null), 4000);
            } catch (err) {
              console.error('Error removing profile picture:', err);
              setError(err.message || 'Failed to remove profile picture');
              setShowRemoveConfirm(false);
            } finally {
              setUploadingPic(false);
            }
          }}
          onCancel={() => setShowRemoveConfirm(false)}
        />
      </div>
    </div>
  );
}

