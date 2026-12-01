'use client';

import { useState, useEffect } from 'react';
import { Check } from '@/components/icons';

export default function SwapSuccessModal({ isOpen, onClose }) {
  const [phase, setPhase] = useState('loading'); // 'loading' or 'success'

  useEffect(() => {
    if (isOpen) {
      // Start with loading phase
      setPhase('loading');

      // After 2.2s, switch to success phase
      const successTimer = setTimeout(() => {
        setPhase('success');
      }, 2200);

      // Auto-close after 4s total
      const closeTimer = setTimeout(() => {
        onClose();
      }, 4000);

      return () => {
        clearTimeout(successTimer);
        clearTimeout(closeTimer);
      };
    } else {
      setPhase('loading');
    }
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      className="modal-backdrop fixed inset-0 z-50 flex items-center justify-center"
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          onClose();
        }
      }}
    >
      <div className="bg-surface rounded-[20px] border border-line shadow-float animate-fade-in p-8 md:p-12 text-center max-w-md w-[90%]">
        {/* Loading/Success Animation Container */}
        <div className="flex items-center justify-center gap-0 my-8 h-[150px] relative" aria-hidden="true">
          {/* Left Circle (ultramarine accent) */}
          <div
            className={`relative w-[60px] h-[60px] rounded-full border-4 border-accent ${
              phase === 'loading'
                ? 'animate-swap-bounce-left -mr-5 z-10'
                : 'animate-swap-meet-left -mr-5 z-10'
            }`}
          />

          {/* Right Circle (ink) */}
          <div
            className={`relative w-[60px] h-[60px] rounded-full border-4 border-ink ${
              phase === 'loading'
                ? 'animate-swap-bounce-right -ml-5 z-0'
                : 'animate-swap-meet-right -ml-5 z-0'
            }`}
          />

          {/* Checkmark (appears in success phase) */}
          {phase === 'success' && (
            <div className="absolute">
              <span className="animate-check-scale inline-flex items-center justify-center w-12 h-12 rounded-full is-round bg-ink text-paper text-2xl"><Check className="w-6 h-6" /></span>
            </div>
          )}
        </div>

        {/* Title */}
        <h3 className="text-2xl tracking-tight mb-2">
          {phase === 'loading' ? 'Processing your swap...' : 'Swap successful!'}
        </h3>

        {/* Message */}
        <p className="text-ink-soft">
          {phase === 'loading'
            ? 'Connecting you with the seller'
            : 'You will hear from the seller soon'}
        </p>
      </div>
    </div>
  );
}
