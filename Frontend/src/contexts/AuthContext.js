'use client';

import { createContext, useContext, useState, useEffect } from 'react';
import { authAPI, userAPI } from '@/services/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [devTier, setDevTier] = useState(null);

  // Initialize auth on mount: try to refresh session from cookie
  useEffect(() => {
    const initAuth = async () => {
      try {
        // Try to refresh from the cookie
        const refreshed = await authAPI.refreshSession();

        if (refreshed) {
          // Token refresh succeeded, get current user
          try {
            const currentUser = await authAPI.getCurrentUser();
            setUser(currentUser);
            if (typeof window !== 'undefined' && currentUser) {
              localStorage.setItem('user', JSON.stringify(currentUser));
            }
            setIsAuthenticated(true);
          } catch (error) {
            // Refresh worked but getCurrentUser failed — treat as not authenticated
            setUser(null);
            setIsAuthenticated(false);
          }
        } else {
          // Refresh failed, not authenticated
          setUser(null);
          setIsAuthenticated(false);
        }
      } catch (error) {
        console.error('Auth initialization error:', error);
        setUser(null);
        setIsAuthenticated(false);
      } finally {
        setLoading(false);
      }
    };

    initAuth();
  }, []);

  const login = async (identifier, password) => {
    try {
      const response = await authAPI.login(identifier, password);

      // Check for email not verified response
      if (response.success === false && response.code === 'email_not_verified') {
        return {
          success: false,
          code: 'email_not_verified',
          email: response.email,
          error: response.error,
        };
      }

      const userData = response.user;
      setUser(userData);
      setIsAuthenticated(true);

      return { success: true, user: userData };
    } catch (error) {
      return { success: false, error: error.message };
    }
  };

  const register = async (email, password, username, fullName) => {
    try {
      const response = await authAPI.register(
        email,
        password,
        username,
        fullName
      );

      const userData = response.user || {
        email,
        username,
        full_name: fullName,
      };
      setUser(userData);
      setIsAuthenticated(true);

      return {
        success: true,
        isNewSignup: true,
        requiresVerification: true,
        email: userData.email,
        dev_verification_link: response.dev_verification_link,
        user: userData,
      };
    } catch (error) {
      return { success: false, error: error.message };
    }
  };

  const patchCurrentUser = async (updates) => {
    if (!user?.id) return null;
    try {
      const updated = await userAPI.patchMe(user.id, updates);
      setUser(updated);
      if (typeof window !== 'undefined') {
        localStorage.setItem('user', JSON.stringify(updated));
      }
      return updated;
    } catch (error) {
      console.error('patchCurrentUser error:', error);
      return null;
    }
  };

  const logout = () => {
    authAPI.logout();
    setUser(null);
    setIsAuthenticated(false);
  };

  // Automatic sign-out when session expires (401 after refresh fails)
  const signOut = () => {
    authAPI.logout();
    setUser(null);
    setIsAuthenticated(false);
  };

  const refreshUser = async () => {
    try {
      const currentUser = await authAPI.getCurrentUser();
      setUser(currentUser);
      // Also update localStorage
      if (typeof window !== 'undefined' && currentUser) {
        localStorage.setItem('user', JSON.stringify(currentUser));
      }
      return currentUser;
    } catch (error) {
      console.error('Error refreshing user:', error);
      return null;
    }
  };

  const userWithDevTier = user && devTier
    ? { ...user, membership_tier: devTier }
    : user;

  const value = {
    user: userWithDevTier,
    isAuthenticated,
    loading,
    login,
    register,
    logout,
    signOut,
    refreshUser,
    patchCurrentUser,
    setDevTier,
  };

  return (
    <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
