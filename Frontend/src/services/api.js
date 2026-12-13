/**
 * API service for making HTTP requests to the backend.
 *
 * Changes for Phase 3:
 * - Access tokens stored in memory only (XSS-safe)
 * - Refresh tokens sent via HttpOnly cookies (CSRF-safe)
 * - Tokens no longer in localStorage
 * - User info still in localStorage (not sensitive)
 */

import { API_BASE_URL } from '@/config/constants';
import {
  getAccessToken,
  setAccessToken,
  clearAccessToken,
} from './authToken';

// Validate API_BASE_URL
if (typeof window !== 'undefined' && !API_BASE_URL.startsWith('http')) {
  console.error('Invalid API_BASE_URL:', API_BASE_URL);
  console.error('Please set NEXT_PUBLIC_API_URL in your .env.local file');
}

// Enable mock mode for frontend testing when backend is not available
const MOCK_MODE = process.env.NEXT_PUBLIC_MOCK_AUTH === 'true' || false;

// Mock users for testing (only used in MOCK_MODE)
const MOCK_USERS = {
  'test@swapcircle.com': {
    password: 'test123',
    username: 'testuser',
    full_name: 'Test User',
    credits: 5,
  },
  'student@minerva.edu': {
    password: 'password123',
    username: 'student1',
    full_name: 'Student One',
    credits: 3,
  },
  'demo@example.com': {
    password: 'demo123',
    username: 'demo',
    full_name: 'Demo User',
    credits: 10,
  },
};

const AUTH_EXEMPT_ENDPOINTS = [
  '/auth/login',
  '/auth/register',
  '/auth/refresh',
  '/auth/verify',
  '/auth/verify-email/resend',
  '/auth/password-reset/request',
  '/auth/password-reset/confirm',
];

function shouldAttemptRefresh(endpoint, options = {}) {
  if (options._skipRefresh || options._retriedAfterRefresh) return false;
  if (
    AUTH_EXEMPT_ENDPOINTS.some((authPath) => endpoint.startsWith(authPath))
  )
    return false;
  return true; // Try refresh if we have a token
}

// The refresh in progress, shared by every request that hits a 401 while it
// runs. The server swaps the refresh cookie for a new one on each use, so a
// second refresh with the same cookie is rejected; sharing one avoids that.
let refreshInFlight = null;

function refreshAccessToken() {
  if (!refreshInFlight) {
    refreshInFlight = requestNewAccessToken().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

async function requestNewAccessToken() {
  try {
    const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
      method: 'POST',
      credentials: 'include', // Send cookie
      headers: {
        'Content-Type': 'application/json',
      },
      // No body — token is in the sc_refresh cookie
    });

    const contentType = response.headers?.get?.('content-type') || '';
    const data = contentType.includes('application/json')
      ? await response.json()
      : {};

    if (!response.ok) {
      clearAccessToken();
      return false;
    }

    // Store new access token in memory
    if (data.access_token) {
      setAccessToken(data.access_token);
    }
    return true;
  } catch (_) {
    clearAccessToken();
    return false;
  }
}

// User-facing messages for failures the user can't fix themselves.
// Technical details are logged to the console instead of shown on the page.
const SERVER_ERROR_MESSAGE =
  'Something went wrong on our end. Please try again in a moment.';
const NETWORK_ERROR_MESSAGE =
  "We can't reach SwapCircle right now. Please check your connection and try again.";

/**
 * Make an API request
 */
async function apiRequest(endpoint, options = {}) {
  const normalizedEndpoint = endpoint.startsWith('/') ? endpoint : `/${endpoint}`;
  const url = `${API_BASE_URL}${normalizedEndpoint}`;

  if (process.env.NODE_ENV === 'development') {
    console.log('API Request:', url);
  }

  const token = getAccessToken();

  const config = {
    credentials: 'include', // Always include cookies
    headers: {
      'Content-Type': 'application/json',
      ...(token && { Authorization: `Bearer ${token}` }),
      ...options.headers,
    },
    ...options,
  };

  if (config.body && typeof config.body === 'object') {
    config.body = JSON.stringify(config.body);
  }

  try {
    const response = await fetch(url, config);

    // Handle 204 No Content
    if (response.status === 204) {
      return { success: true };
    }

    // Parse response
    let data;
    const contentType = response.headers.get('content-type');
    if (contentType && contentType.includes('application/json')) {
      data = await response.json();
    } else {
      data = {};
    }

    if (!response.ok) {
      // Handle structured error responses
      let errorMessage = 'An error occurred';

      if (data.detail) {
        if (typeof data.detail === 'object' && !Array.isArray(data.detail)) {
          if (data.detail.message) {
            errorMessage = data.detail.message;
            if (
              data.detail.errors &&
              Array.isArray(data.detail.errors)
            ) {
              const validationErrors = data.detail.errors
                .map((err) => {
                  if (typeof err === 'string') return err;
                  if (err.field && err.message) {
                    return `${err.field}: ${err.message}`;
                  }
                  return err.message || JSON.stringify(err);
                })
                .join(', ');
              if (validationErrors) {
                errorMessage += ` - ${validationErrors}`;
              }
            }
          } else {
            errorMessage = JSON.stringify(data.detail, null, 2);
          }
        } else if (Array.isArray(data.detail)) {
          errorMessage = data.detail
            .map((err) =>
              typeof err === 'string' ? err : JSON.stringify(err)
            )
            .join(', ');
        } else {
          errorMessage = data.detail;
        }
      } else if (data.message) {
        errorMessage = data.message;
      }

      // Server-side failures (5xx) can carry internal details such as
      // database or stack information. Log them for debugging, but show
      // users a plain message. 4xx messages (validation, "insufficient
      // credits", etc.) are meant for users and pass through unchanged.
      if (response.status >= 500) {
        console.error(`Server error ${response.status} on ${normalizedEndpoint}:`, errorMessage);
        errorMessage = SERVER_ERROR_MESSAGE;
      }

      const error = new Error(errorMessage);
      error.status = response.status;
      error.data = data;
      throw error;
    }

    return data;
  } catch (error) {
    // Retry with refresh if 401 and not already retried
    if (error.status === 401 && shouldAttemptRefresh(normalizedEndpoint, options)) {
      const refreshed = await refreshAccessToken();
      if (refreshed) {
        return apiRequest(endpoint, {
          ...options,
          _retriedAfterRefresh: true,
        });
      }
      throw new Error('Your session has expired. Please log in again.');
    }

    if (error.name === 'TypeError' && error.message.includes('fetch')) {
      console.error(`Network error - backend at ${API_BASE_URL} may not be running:`, error);
      throw new Error(NETWORK_ERROR_MESSAGE);
    }
    if (error.message) {
      throw error;
    }
    throw new Error('Network error. Please check your connection.');
  }
}

/**
 * Authentication API
 */
export const authAPI = {
  /**
   * Try to refresh the session from the cookie (no body needed).
   * Used on app mount to check if user is already logged in.
   * Returns true if successful, false if not authenticated.
   */
  async refreshSession() {
    const refreshed = await refreshAccessToken();
    return refreshed;
  },

  /**
   * Register a new user
   */
  async register(email, password, username, fullName) {
    if (MOCK_MODE) {
      const mockUser = {
        id: `mock_${Date.now()}`,
        email,
        username,
        full_name: fullName || null,
        credits: 0,
        email_verified: false,
      };
      const mockToken = `mock_token_${Date.now()}`;

      if (typeof window !== 'undefined') {
        setAccessToken(mockToken);
        localStorage.setItem('user', JSON.stringify(mockUser));
      }

      return {
        token: mockToken,
        token_type: 'bearer',
        user: mockUser,
        message: 'Registration successful (mock mode)',
      };
    }

    const response = await apiRequest('/auth/register', {
      method: 'POST',
      body: {
        email,
        password,
        username,
        full_name: fullName,
      },
    });

    // Store access token in memory (response.token is the access token)
    if (response.token) {
      setAccessToken(response.token);
    }

    // Store user in localStorage (not sensitive)
    if (response.user && typeof window !== 'undefined') {
      localStorage.setItem('user', JSON.stringify(response.user));
    }

    return response;
  },

  /**
   * Login user with email
   */
  async login(email, password) {
    if (MOCK_MODE) {
      const mockUser = MOCK_USERS[email.toLowerCase()];

      if (mockUser && mockUser.password === password) {
        const user = {
          id: `mock_${email.replace('@', '_').replace('.', '_')}`,
          email,
          username: mockUser.username,
          full_name: mockUser.full_name,
          credits: mockUser.credits,
          email_verified: true,
        };
        const token = `mock_token_${Date.now()}`;

        if (typeof window !== 'undefined') {
          setAccessToken(token);
          localStorage.setItem('user', JSON.stringify(user));
        }

        return {
          token,
          token_type: 'bearer',
          user,
        };
      } else if (mockUser && mockUser.password !== password) {
        throw new Error('Invalid credentials');
      } else {
        const user = {
          id: `mock_${Date.now()}`,
          email,
          username: email.split('@')[0],
          full_name: null,
          credits: 0,
          email_verified: true,
        };
        const token = `mock_token_${Date.now()}`;

        if (typeof window !== 'undefined') {
          setAccessToken(token);
          localStorage.setItem('user', JSON.stringify(user));
        }

        return {
          token,
          token_type: 'bearer',
          user,
        };
      }
    }

    try {
      const response = await apiRequest('/auth/login', {
        method: 'POST',
        body: {
          email,
          password,
        },
      });

      // Store access token in memory (response.token is the access token)
      if (response.token) {
        setAccessToken(response.token);
      }

      // Store user in localStorage
      if (response.user && typeof window !== 'undefined') {
        localStorage.setItem('user', JSON.stringify(response.user));
      }

      return response;
    } catch (error) {
      // Check if this is an email_not_verified error (403)
      if (error.status === 403 && error.data) {
        return {
          success: false,
          code: 'email_not_verified',
          email: error.data.headers?.['X-Auth-Email'] || email,
          error: error.message,
        };
      }
      throw error;
    }
  },

  /**
   * Logout user
   */
  async logout() {
    if (!MOCK_MODE) {
      try {
        await fetch(`${API_BASE_URL}/auth/logout`, {
          method: 'POST',
          credentials: 'include', // Send cookie for revocation
          headers: {
            'Content-Type': 'application/json',
          },
          // No body
        });
      } catch (error) {
        // Best-effort; local session is cleared regardless
        console.error('Logout error:', error);
      }
    }

    clearAccessToken();
    if (typeof window !== 'undefined') {
      localStorage.removeItem('user');
    }
  },

  /**
   * Get current user
   */
  async getCurrentUser() {
    if (MOCK_MODE) {
      if (typeof window !== 'undefined') {
        const storedUser = localStorage.getItem('user');
        if (storedUser) {
          return JSON.parse(storedUser);
        }
      }
      throw new Error('Not authenticated');
    }

    return apiRequest('/auth/me');
  },

  /**
   * Verify email with token from email link
   */
  async verifyEmail(token) {
    return apiRequest(`/auth/verify/${token}`, {
      method: 'POST',
    });
  },

  /**
   * Resend verification email
   */
  async resendVerificationEmail(email) {
    return apiRequest('/auth/verify-email/resend', {
      method: 'POST',
      body: { email },
    });
  },

  /**
   * Request password reset (sends email)
   */
  async requestPasswordReset(email) {
    return apiRequest('/auth/password-reset/request', {
      method: 'POST',
      body: { email },
    });
  },

  /**
   * Confirm password reset with new password
   */
  async confirmPasswordReset(token, newPassword) {
    return apiRequest('/auth/password-reset/confirm', {
      method: 'POST',
      body: { token, new_password: newPassword },
    });
  },
};

/**
 * User API
 */
export const userAPI = {
  /**
   * Get user by ID
   */
  async getUser(userId) {
    return apiRequest(`/users/${userId}`);
  },

  /**
   * Get user by username
   */
  async getUserByUsername(username) {
    return apiRequest(`/users/username/${username}`);
  },

  /** A person's most recent completed swaps, newest first. */
  async getUserSwapHistory(userId, limit = 10) {
    return apiRequest(`/users/${userId}/swap-history?limit=${limit}`, { method: 'GET' });
  },

  /**
   * Update user profile
   */
  async updateUser(userId, updates) {
    return apiRequest(`/users/${userId}`, {
      method: 'PATCH',
      body: updates,
    });
  },

  async patchMe(userId, updates) {
    return apiRequest(`/users/${userId}`, {
      method: 'PATCH',
      body: updates,
    });
  },

  /**
   * Upload profile picture
   */
  async uploadProfilePicture(userId, file) {
    const url = `${API_BASE_URL}/users/${userId}/profile-picture`;
    const token = getAccessToken();

    if (!token) {
      throw new Error('No authentication token found');
    }

    const formData = new FormData();
    formData.append('file', file);

    const response = await fetch(url, {
      method: 'POST',
      credentials: 'include',
      headers: {
        Authorization: `Bearer ${token}`,
      },
      body: formData,
    });

    if (!response.ok) {
      const errorData = await response
        .json()
        .catch(() => ({ detail: response.statusText }));
      throw new Error(
        errorData.detail ||
          `Failed to upload profile picture: ${response.statusText}`
      );
    }

    return response.json();
  },

  /**
   * Remove profile picture
   */
  async removeProfilePicture(userId) {
    return apiRequest(`/users/${userId}/profile-picture`, {
      method: 'DELETE',
    });
  },

  /**
   * Add item to user's favorites
   */
  async addFavorite(userId, itemId) {
    return apiRequest(`/users/${userId}/favorites/${itemId}`, {
      method: 'POST',
    });
  },

  /**
   * Remove item from user's favorites
   */
  async removeFavorite(userId, itemId) {
    return apiRequest(`/users/${userId}/favorites/${itemId}`, {
      method: 'DELETE',
    });
  },

  /**
   * Get user's favorite item IDs
   */
  async getFavorites(userId) {
    return apiRequest(`/users/${userId}/favorites`);
  },
};

/**
 * Reports API
 */
export const reportAPI = {
  /**
   * Submit a report for an item or user
   */
  async submitReport({ target_type, target_id, reason, details, item_url }) {
    return apiRequest('/reports', {
      method: 'POST',
      body: { target_type, target_id, reason, details, item_url },
    });
  },
};

/**
 * Items API
 */
export const itemsAPI = {
  /**
   * Get all items
   */
  async getItems(filters = {}) {
    // Arrays (e.g. size) are sent as repeated params: ?size=M&size=L
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      const values = Array.isArray(value) ? value : [value];
      values
        .filter((v) => v !== null && v !== undefined && v !== '')
        .forEach((v) => params.append(key, v));
    });
    const queryParams = params.toString();
    return apiRequest(`/items/${queryParams ? `?${queryParams}` : ''}`);
  },

  async getUniversities() {
    return apiRequest('/items/universities');
  },

  async searchUniversities(q) {
    return apiRequest(`/universities/search?q=${encodeURIComponent(q)}`);
  },

  async suggestUniversity(name, country) {
    return apiRequest('/universities/suggest', {
      method: 'POST',
      body: { name, country },
    });
  },

  async nearbyUniversities(lat, lng, km) {
    return apiRequest(`/universities/nearby?lat=${lat}&lng=${lng}&km=${km}`);
  },

  /**
   * Get item by ID
   */
  async getItem(itemId) {
    return apiRequest(`/items/${itemId}`);
  },

  /**
   * Create new item with images
   */
  async createItem(itemData, imageFiles = []) {
    const url = `${API_BASE_URL}/items/`;
    const token = getAccessToken();

    if (!token) {
      throw new Error(
        'You must be logged in to create an item. Please log in and try again.'
      );
    }

    if (imageFiles.length > 0) {
      const formData = new FormData();

      const itemJson = JSON.stringify({
        title: itemData.title,
        description: itemData.description || null,
        category: itemData.category || null,
        size: itemData.size || null,
        location: itemData.location || null,
        university: itemData.university || null,
        campus: itemData.campus || null,
        campus_lat: itemData.campus_lat ?? null,
        campus_lng: itemData.campus_lng ?? null,
        reach: itemData.reach || 'local',
        reach_km: itemData.reach_km ?? 0,
        condition: itemData.condition || null,
        branded: itemData.branded || null,
        credits: itemData.credits ?? 1.0,
        listing_type: itemData.listing_type || 'credits',
        money_price: itemData.money_price ?? null,
      });
      formData.append('item', itemJson);

      imageFiles.forEach((file) => {
        formData.append('images', file);
      });

      const config = {
        method: 'POST',
        credentials: 'include',
        headers: {
          Authorization: `Bearer ${token}`,
        },
        body: formData,
      };

      try {
        const response = await fetch(url, config);
        const data = await response.json();

        if (!response.ok) {
          let errorMessage = 'An error occurred';

          if (data.detail) {
            if (typeof data.detail === 'object' && !Array.isArray(data.detail)) {
              if (data.detail.message) {
                errorMessage = data.detail.message;
                if (
                  data.detail.errors &&
                  Array.isArray(data.detail.errors)
                ) {
                  const validationErrors = data.detail.errors
                    .map((err) => {
                      if (typeof err === 'string') return err;
                      if (err.field && err.message) {
                        return `${err.field}: ${err.message}`;
                      }
                      return err.message || JSON.stringify(err);
                    })
                    .join(', ');
                  if (validationErrors) {
                    errorMessage += ` - ${validationErrors}`;
                  }
                }
              } else {
                errorMessage = JSON.stringify(data.detail, null, 2);
              }
            } else if (Array.isArray(data.detail)) {
              errorMessage = data.detail
                .map((err) =>
                  typeof err === 'string' ? err : JSON.stringify(err)
                )
                .join(', ');
            } else {
              errorMessage = data.detail;
            }
          } else if (data.message) {
            errorMessage = data.message;
          }

          console.error('API Error Response:', {
            status: response.status,
            statusText: response.statusText,
            data: data,
          });

          const error = new Error(errorMessage);
          error.data = data;
          throw error;
        }

        return data;
      } catch (error) {
        if (error instanceof Error && error.message) {
          throw error;
        }
        if (error.name === 'TypeError' && error.message.includes('fetch')) {
          console.error('Network error - Backend may not be running:', error);
          throw new Error(
            `Cannot connect to backend at ${API_BASE_URL}. Please ensure the backend server is running.`
          );
        }
        throw new Error('Network error. Please check your connection.');
      }
    } else {
      // No images — still use multipart so backend always sees the same format
      const formData = new FormData();
      const itemJson = JSON.stringify({
        title: itemData.title,
        description: itemData.description || null,
        category: itemData.category || null,
        size: itemData.size || null,
        location: itemData.location || null,
        university: itemData.university || null,
        campus: itemData.campus || null,
        campus_lat: itemData.campus_lat ?? null,
        campus_lng: itemData.campus_lng ?? null,
        reach: itemData.reach || 'local',
        reach_km: itemData.reach_km ?? 0,
        condition: itemData.condition || null,
        branded: itemData.branded || null,
        credits: itemData.credits ?? 1.0,
        listing_type: itemData.listing_type || 'credits',
        money_price: itemData.money_price ?? null,
      });
      formData.append('item', itemJson);

      const token = getAccessToken();
      const response = await fetch(`${API_BASE_URL}/items/`, {
        method: 'POST',
        credentials: 'include',
        headers: { Authorization: `Bearer ${token}` },
        body: formData,
      });
      const data = await response.json();
      if (!response.ok) {
        const msg = Array.isArray(data.detail)
          ? data.detail.map((e) => (typeof e === 'string' ? e : JSON.stringify(e))).join(', ')
          : data.detail || data.message || 'Failed to create item';
        throw new Error(msg);
      }
      return data;
    }
  },

  /**
   * Update item with optional images
   */
  async updateItem(itemId, updates, imageFiles = [], keepImageIds = []) {
    const url = `${API_BASE_URL}/items/${itemId}`;
    const token = getAccessToken();

    if ((imageFiles && imageFiles.length > 0) || keepImageIds.length > 0) {
      const formData = new FormData();

      const itemJson = JSON.stringify({ ...updates, keepImageIds });
      formData.append('item', itemJson);

      imageFiles.forEach((file) => {
        formData.append('images', file);
      });

      const config = {
        method: 'PATCH',
        credentials: 'include',
        headers: {
          ...(token && { Authorization: `Bearer ${token}` }),
        },
        body: formData,
      };

      try {
        const response = await fetch(url, config);
        const data = await response.json();

        if (!response.ok) {
          let errorMessage = 'An error occurred';

          if (data.detail) {
            if (typeof data.detail === 'object' && !Array.isArray(data.detail)) {
              if (data.detail.message) {
                errorMessage = data.detail.message;
                if (
                  data.detail.errors &&
                  Array.isArray(data.detail.errors)
                ) {
                  const validationErrors = data.detail.errors
                    .map((err) => {
                      if (typeof err === 'string') return err;
                      if (err.field && err.message) {
                        return `${err.field}: ${err.message}`;
                      }
                      return err.message || JSON.stringify(err);
                    })
                    .join(', ');
                  if (validationErrors) {
                    errorMessage += ` - ${validationErrors}`;
                  }
                }
              } else {
                errorMessage = JSON.stringify(data.detail, null, 2);
              }
            } else if (Array.isArray(data.detail)) {
              errorMessage = data.detail
                .map((err) =>
                  typeof err === 'string' ? err : JSON.stringify(err)
                )
                .join(', ');
            } else {
              errorMessage = data.detail;
            }
          } else if (data.message) {
            errorMessage = data.message;
          }

          console.error('API Error Response:', {
            status: response.status,
            statusText: response.statusText,
            data: data,
          });

          const error = new Error(errorMessage);
          error.data = data;
          throw error;
        }

        return data;
      } catch (error) {
        if (error instanceof Error && error.message) {
          throw error;
        }
        if (error.name === 'TypeError' && error.message.includes('fetch')) {
          console.error('Network error - Backend may not be running:', error);
          throw new Error(
            `Cannot connect to backend at ${API_BASE_URL}. Please ensure the backend server is running.`
          );
        }
        throw new Error('Network error. Please check your connection.');
      }
    } else {
      return apiRequest(`/items/${itemId}`, {
        method: 'PATCH',
        body: updates,
      });
    }
  },

  /**
   * Delete item
   */
  async deleteItem(itemId) {
    return apiRequest(`/items/${itemId}`, {
      method: 'DELETE',
    });
  },

  /**
   * Request a swap for an item
   */
  async requestSwap(itemId) {
    return apiRequest(`/swaps/items/${itemId}/request`, {
      method: 'POST',
    });
  },

  /**
   * Cancel a swap request
   */
  async cancelSwapRequest(itemId) {
    return apiRequest(`/swaps/items/${itemId}/cancel`, {
      method: 'POST',
    });
  },

  /**
   * Approve a swap request
   */
  async approveSwapRequest(itemId, requestId) {
    return apiRequest(`/swaps/items/${itemId}/requests/${requestId}/approve`, {
      method: 'POST',
    });
  },

  /**
   * Reject a swap request
   */
  async rejectSwapRequest(itemId, requestId) {
    return apiRequest(`/swaps/items/${itemId}/requests/${requestId}/reject`, {
      method: 'POST',
    });
  },

  /**
   * Get swap requests
   */
  async getSwapRequests() {
    return apiRequest(`/swaps/requests`, {
      method: 'GET',
    });
  },

  /**
   * Get swap history
   */
  async getSwapHistory() {
    return apiRequest(`/swaps/history`, {
      method: 'GET',
    });
  },

  /**
   * Buyer confirms they have the item ("Got it"). Pays the owner the held credits.
   */
  /** Open (or reuse) the conversation between the two people in a swap. */
  async openSwapConversation(requestId) {
    return apiRequest(`/swaps/requests/${requestId}/conversation`, {
      method: 'POST',
    });
  },

  async confirmSwap(requestId) {
    return apiRequest(`/swaps/requests/${requestId}/confirm`, {
      method: 'POST',
    });
  },

  /**
   * Buyer turns the item down at pickup ("Doesn't match"). Refunds the held credits.
   * reason: 'damaged' | 'wrong_size' | 'not_as_pictured' | 'other' (other needs a note)
   */
  async declineAtPickup(requestId, reason, note) {
    const body = { reason };
    if (note && note.trim()) body.note = note.trim();
    return apiRequest(`/swaps/requests/${requestId}/decline-at-pickup`, {
      method: 'POST',
      body,
    });
  },
};

/**
 * Credits API
 */
export const creditsAPI = {
  async getBalance() {
    return apiRequest('/credits/balance');
  },
  async getTransactions() {
    return apiRequest('/credits/transactions');
  },
  async listPacks() {
    return apiRequest('/credits/packs');
  },
  async purchasePack(packId, cardData) {
    return apiRequest('/credits/topup', {
      method: 'POST',
      body: { pack_id: packId, cardData },
    });
  },
};

/**
 * Membership API
 */
export const membershipAPI = {
  async listTiers() {
    return apiRequest('/membership/tiers');
  },
  async getMine() {
    return apiRequest('/membership/me');
  },
  async upgrade(tierId, cardData) {
    return apiRequest('/membership/upgrade', {
      method: 'POST',
      body: {
        tierId,
        cardData
      },
    });
  },
  async cancel() {
    return apiRequest('/membership/cancel', { method: 'POST' });
  },
};

/**
 * Notifications API
 */
export const notificationsAPI = {
  async getAll(limit = 50, unreadOnly = false) {
    const params = new URLSearchParams();
    if (limit) params.append('limit', limit.toString());
    if (unreadOnly) params.append('unread_only', 'true');
    return apiRequest(`/notifications?${params.toString()}`, {
      method: 'GET',
    });
  },

  async getRecent(sinceMinutes = 5) {
    return apiRequest(`/notifications/recent?since_minutes=${sinceMinutes}`, {
      method: 'GET',
    });
  },

  async getUnreadCount() {
    return apiRequest('/notifications/unread-count', {
      method: 'GET',
    });
  },

  async markAsRead(notificationId) {
    return apiRequest(`/notifications/${notificationId}/read`, {
      method: 'PATCH',
    });
  },

  async markAllAsRead() {
    return apiRequest('/notifications/read-all', {
      method: 'PATCH',
    });
  },

  async delete(notificationId) {
    return apiRequest(`/notifications/${notificationId}`, {
      method: 'DELETE',
    });
  },
};

/**
 * Ratings API: reviews left after a completed swap.
 */
export const ratingAPI = {
  /** Review the other person on a completed swap. 409 if already reviewed. */
  async createReview({ swapRequestId, stars, text }) {
    const body = { swap_request_id: swapRequestId, stars };
    if (text && text.trim()) body.text = text.trim();
    return apiRequest('/ratings', { method: 'POST', body });
  },

  /** A person's most recent reviews, newest first. */
  async getUserReviews(userId, limit = 10) {
    return apiRequest(`/users/${userId}/reviews?limit=${limit}`, { method: 'GET' });
  },

  /** { reviewed, review } for one of my swaps. */
  async getMyReview(requestId) {
    return apiRequest(`/swaps/requests/${requestId}/my-review`, { method: 'GET' });
  },

  async getRatingStats(ratedUserId) {
    return apiRequest(`/ratings/${ratedUserId}/stats`, {
      method: 'GET',
    });
  },
};

/**
 * Item chat: conversations between a buyer and an item's owner.
 */
export const conversationsAPI = {
  /** My conversations, newest first. */
  async list() {
    return apiRequest('/conversations', { method: 'GET' });
  },

  /** Open (or reuse) my conversation about an item with its owner. */
  async open(itemId) {
    return apiRequest('/conversations', { method: 'POST', body: { item_id: itemId } });
  },

  /** { count } of conversations with unread messages. */
  async getUnreadCount() {
    return apiRequest('/conversations/unread-count', { method: 'GET' });
  },

  async get(conversationId) {
    return apiRequest(`/conversations/${conversationId}`, { method: 'GET' });
  },

  /** Messages oldest to newest; with `after`, only messages newer than that time. */
  async getMessages(conversationId, after) {
    const query = after ? `?after=${encodeURIComponent(after)}` : '';
    return apiRequest(`/conversations/${conversationId}/messages${query}`, { method: 'GET' });
  },

  /**
   * Send a message. Pass the same clientMessageId when retrying after an
   * error, so the message is never stored twice.
   */
  async send(conversationId, body, clientMessageId) {
    const payload = { body };
    if (clientMessageId) payload.client_message_id = clientMessageId;
    return apiRequest(`/conversations/${conversationId}/messages`, {
      method: 'POST',
      body: payload,
    });
  },

  /** Mark read up to `upTo`: the created_at of the newest message shown. */
  async markRead(conversationId, upTo) {
    return apiRequest(`/conversations/${conversationId}/read`, {
      method: 'POST',
      body: upTo ? { up_to: upTo } : {},
    });
  },

  /** { spots } where students can meet, for a university or the default list. */
  async getPickupSpots(university) {
    const query = university ? `?university=${encodeURIComponent(university)}` : '';
    return apiRequest(`/pickup-spots${query}`, { method: 'GET' });
  },

  /**
   * Suggest a pickup as a card in the conversation. `time` is a local
   * date and time ("2027-01-14T14:00"). Reuse clientMessageId on a retry.
   */
  async suggestPickup(conversationId, { time, spot, note }, clientMessageId) {
    const payload = { time, spot };
    if (note) payload.note = note;
    if (clientMessageId) payload.client_message_id = clientMessageId;
    return apiRequest(`/conversations/${conversationId}/pickup`, {
      method: 'POST',
      body: payload,
    });
  },

  /** Accept the other person's suggestion: { message, swap }. */
  async acceptPickup(conversationId, messageId) {
    return apiRequest(`/conversations/${conversationId}/pickup/${messageId}/accept`, {
      method: 'POST',
    });
  },
};

export { apiRequest };
export default apiRequest;
