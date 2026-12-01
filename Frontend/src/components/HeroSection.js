'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/contexts/AuthContext';
import AuthModal from './AuthModal';
import ClothingCarousel from './ClothingCarousel';

export default function HeroSection({ items = [] }) {
  const router = useRouter();
  const { isAuthenticated } = useAuth();
  const [showAuthModal, setShowAuthModal] = useState(false);
  const [authMode, setAuthMode] = useState('signup');

  const handleListItem = () => {
    if (!isAuthenticated) {
      setAuthMode('signup');
      setShowAuthModal(true);
    } else {
      router.push('/upload');
    }
  };

  return (
    <>
      <section className="relative overflow-hidden bg-paper px-4 sm:px-6 lg:px-8 py-16 md:py-20">
        <div className="max-w-7xl mx-auto grid lg:grid-cols-2 gap-12 lg:gap-8 items-center">
          {/* Left — copy */}
          <div className="text-center lg:text-left">
            <span className="rise rise-1 microlabel text-ink-faint block mb-5">
              Campus clothing swap
            </span>
            <h1 className="rise rise-1 text-5xl md:text-6xl xl:text-7xl tracking-tight leading-[1.02] text-ink mb-6">
              The best way to <span className="marker-pop">swap</span> clothes on campus.
            </h1>
            <p className="rise rise-2 text-lg md:text-xl mb-8 text-ink-soft leading-relaxed max-w-md mx-auto lg:mx-0">
              Exchange your wardrobe with other students. No money, just credits.
            </p>
            <div className="rise rise-3 flex flex-col sm:flex-row gap-4 justify-center lg:justify-start">
              <a href="/browse" className="btn-primary">
                Swap now
              </a>
              <button onClick={handleListItem} className="btn-secondary">
                List an item
              </button>
            </div>
          </div>

          {/* Right — rotating clothing rack */}
          <div className="rise rise-3 hidden md:flex items-center justify-center">
            <ClothingCarousel items={items} />
          </div>
        </div>
      </section>

      <AuthModal
        isOpen={showAuthModal}
        onClose={() => setShowAuthModal(false)}
        mode={authMode}
      />
    </>
  );
}
