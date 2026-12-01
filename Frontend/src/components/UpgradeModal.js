'use client';

import { useState } from 'react';
import { MEMBERSHIP_TIERS, TIER_SWAPPER } from '@/config/constants';
import { TierIcon, Check, Close } from '@/components/icons';

export default function UpgradeModal({ tier, currentTier, onClose, onConfirm, isLoading }) {
  const [cardData, setCardData] = useState({
    cardholderName: '',
    cardNumber: '',
    expiryDate: '',
    cvv: ''
  });
  const [cardError, setCardError] = useState('');

  if (!tier) return null;

  const handleCardChange = (e) => {
    const { name, value } = e.target;
    let formattedValue = value;

    if (name === 'cardNumber') {
      formattedValue = value.replace(/\s/g, '').replace(/(\d{4})/g, '$1 ').trim();
      formattedValue = formattedValue.slice(0, 19);
    } else if (name === 'expiryDate') {
      formattedValue = value.replace(/\D/g, '');
      if (formattedValue.length >= 2) {
        formattedValue = formattedValue.slice(0, 2) + '/' + formattedValue.slice(2, 4);
      }
    } else if (name === 'cvv') {
      formattedValue = value.replace(/\D/g, '').slice(0, 4);
    }

    setCardData(prev => ({ ...prev, [name]: formattedValue }));
    setCardError('');
  };

  const validateCardData = () => {
    const { cardholderName, cardNumber, expiryDate, cvv } = cardData;

    if (!cardholderName || cardholderName.trim().length < 2) {
      setCardError('Valid cardholder name required');
      return false;
    }

    if (!cardNumber || cardNumber.replace(/\s/g, '').length !== 16) {
      setCardError('Valid card number required (16 digits)');
      return false;
    }

    if (!expiryDate || expiryDate.length !== 5) {
      setCardError('Valid expiry date required (MM/YY)');
      return false;
    }

    if (!cvv || cvv.length < 3) {
      setCardError('Valid CVV required (3-4 digits)');
      return false;
    }

    return true;
  };

  const handleUpgradeClick = () => {
    if (validateCardData()) {
      onConfirm(tier.id, cardData);
    }
  };

  const getTierIcon = (tierId) => {
    return <TierIcon tier={tierId} className="w-10 h-10" />;
  };

  const currentTierData = MEMBERSHIP_TIERS[currentTier] || MEMBERSHIP_TIERS[TIER_SWAPPER];

  return (
    <div className="fixed inset-0 flex items-center justify-center z-50 p-4">
      <div className="modal-backdrop fixed inset-0 z-40" onClick={onClose} />

      <div className="bg-surface rounded-[20px] border border-line shadow-float animate-fade-in max-w-2xl w-full max-h-[90vh] overflow-y-auto relative z-50">
        <button
          type="button"
          onClick={onClose}
          className="absolute top-4 right-4 w-9 h-9 flex items-center justify-center rounded-full border border-line hover:border-ink text-ink-soft hover:text-ink transition-colors duration-200 cursor-pointer z-10"
        >
          <Close className="w-4 h-4" />
        </button>

        <div className="p-6 md:p-8">
          {/* Selected plan card: tier header + pricing */}
          <div className="border-2 border-accent bg-accent-wash/40 rounded-[14px] p-5 mb-8">
            <div className="flex items-center gap-3 mb-4">
              <div className="text-ink" aria-hidden="true">{getTierIcon(tier.id)}</div>
              <div>
                <p className="microlabel text-ink-soft">Upgrade to</p>
                <h2 className="text-3xl tracking-tight">{tier.name}</h2>
              </div>
            </div>

            {/* Pricing */}
            <p className="mb-1">
              <span className="font-display text-4xl text-ink">${tier.price_usd.toFixed(2)}</span>
              <span className="microlabel text-ink-soft">/month</span>
            </p>
            <p className="microlabel text-ink-faint">Renews monthly • Cancel anytime</p>
          </div>

          {/* What You Get */}
          <div className="mb-8">
            <h3 className="microlabel text-ink-faint mb-2">What you get</h3>

            <div className="divide-y divide-line">
              <div className="flex items-start gap-3 py-3">
                <span className="text-accent text-lg flex-shrink-0" aria-hidden="true"><Check className="w-4 h-4" /></span>
                <div>
                  <p className="font-medium text-ink">{tier.listing_cap || 'Unlimited'} listings</p>
                  <p className="microlabel text-ink-faint">items you can list</p>
                </div>
              </div>

              <div className="flex items-start gap-3 py-3">
                <span className="text-accent text-lg flex-shrink-0" aria-hidden="true"><Check className="w-4 h-4" /></span>
                <div>
                  <p className="font-medium text-ink">{tier.monthly_swap_request_cap || 'Unlimited'} swaps per month</p>
                  <p className="microlabel text-ink-faint">swap requests allowed</p>
                </div>
              </div>

              <div className="flex items-start gap-3 py-3">
                <span className="text-accent text-lg flex-shrink-0" aria-hidden="true"><Check className="w-4 h-4" /></span>
                <div>
                  <p className="font-medium text-ink flex items-center gap-2 flex-wrap">
                    <span>+{tier.monthly_bonus_credits} bonus credits</span>
                    <span className="chip-credit" aria-hidden="true">{tier.monthly_bonus_credits} CR</span>
                  </p>
                  <p className="microlabel text-ink-faint">every month</p>
                </div>
              </div>

              {tier.id !== 'swapper' && (
                <div className="flex items-start gap-3 py-3">
                  <span className="text-accent text-lg flex-shrink-0" aria-hidden="true"><Check className="w-4 h-4" /></span>
                  <div>
                    <p className="font-medium text-ink">{tier.id === 'circle' ? 'Sell for cash' : 'List for money (Circle tier)'}</p>
                    <p className="microlabel text-ink-faint">{tier.id === 'circle' ? 'accept cash payments' : 'available on Circle'}</p>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Payment Form */}
          <div className="bg-paper border border-line rounded-[14px] p-6 mb-8">
            <h3 className="microlabel text-ink-faint mb-4">Payment Information</h3>

            {cardError && (
              <div className="mb-4 p-3 bg-err-wash border border-err/30 rounded-xl">
                <p className="text-sm text-err">{cardError}</p>
              </div>
            )}

            <div className="space-y-4">
              <div>
                <label className="microlabel block text-ink-soft mb-2">
                  Cardholder Name
                </label>
                <input
                  type="text"
                  name="cardholderName"
                  placeholder="John Doe"
                  value={cardData.cardholderName}
                  onChange={handleCardChange}
                  disabled={isLoading}
                  className="input-swapcircle w-full"
                />
              </div>

              <div>
                <label className="microlabel block text-ink-soft mb-2">
                  Card Number
                </label>
                <input
                  type="text"
                  name="cardNumber"
                  placeholder="1234 5678 9012 3456"
                  value={cardData.cardNumber}
                  onChange={handleCardChange}
                  disabled={isLoading}
                  className="input-swapcircle w-full text-lg tracking-wider"
                  maxLength="19"
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="microlabel block text-ink-soft mb-2">
                    Expiry Date
                  </label>
                  <input
                    type="text"
                    name="expiryDate"
                    placeholder="MM/YY"
                    value={cardData.expiryDate}
                    onChange={handleCardChange}
                    disabled={isLoading}
                    className="input-swapcircle w-full"
                    maxLength="5"
                  />
                </div>
                <div>
                  <label className="microlabel block text-ink-soft mb-2">
                    CVV
                  </label>
                  <input
                    type="text"
                    name="cvv"
                    placeholder="123"
                    value={cardData.cvv}
                    onChange={handleCardChange}
                    disabled={isLoading}
                    className="input-swapcircle w-full"
                    maxLength="4"
                  />
                </div>
              </div>
            </div>
          </div>

          {/* Action Buttons */}
          <div className="flex gap-3">
            <button
              type="button"
              onClick={onClose}
              disabled={isLoading}
              className="btn-secondary flex-1 py-3 px-4 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Close
            </button>
            <button
              type="button"
              onClick={handleUpgradeClick}
              disabled={isLoading}
              className="btn-accent flex-1 py-3 px-4 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isLoading ? 'Processing...' : `Upgrade to ${tier.name}`}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
