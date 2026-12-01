'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/contexts/AuthContext';

/**
 * ProtectedRoute component - redirects to home if user is not authenticated
 */
export default function ProtectedRoute({ children }) {
  const { isAuthenticated, loading, user } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (loading) return;
    if (!isAuthenticated) {
      router.push('/');
    } else if (user && user.onboarding_complete === false) {
      router.push('/onboarding');
    }
  }, [isAuthenticated, loading, user, router]);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-paper">
        <div className="text-center">
          <div className="w-8 h-8 is-round rounded-full border-2 border-line border-t-ink animate-spin mx-auto mb-4"></div>
          <p className="microlabel text-ink-soft">Loading...</p>
        </div>
      </div>
    );
  }

  if (!isAuthenticated || (user && user.onboarding_complete === false)) {
    return null;
  }

  return <>{children}</>;
}

