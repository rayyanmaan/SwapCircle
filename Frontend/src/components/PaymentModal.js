'use client';

import { useState } from 'react';
import { MEMBERSHIP_TIERS } from '@/config/constants';
import { Close } from '@/components/icons';

export default function PaymentModal({ tier, onClose, onConfirm, isLoading }) {
  if (!tier) return null;

  const [formData, setFormData] = useState({
    cardNumber: '',
    expiryDate: '',
    cvv: '',
    cardholderName: '',
  });

  const [errors, setErrors] = useState({});

  const handleInputChange = (e) => {
    const { name, value } = e.target;
    setFormData(prev => ({
      ...prev,
      [name]: value
    }));
    if (errors[name]) {
      setErrors(prev => ({
        ...prev,
        [name]: ''
      }));
    }
  };

  const validateForm = () => {
    const newErrors = {};
    if (!formData.cardholderName.trim()) newErrors.cardholderName = 'Cardholder name is required';
    if (!formData.cardNumber.replace(/\s/g, '')) newErrors.cardNumber = 'Card number is required';
    if (!formData.expiryDate) newErrors.expiryDate = 'Expiry date is required';
    if (!formData.cvv) newErrors.cvv = 'CVV is required';

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (validateForm()) {
      await onConfirm(tier.id, formData);
    }
  };

  const inputClass = (field) =>
    `input-swapcircle w-full ${errors[field] ? 'border-err' : ''}`;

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
          <div className="mb-6">
            <h2 className="text-3xl tracking-tight mb-3">Complete Payment</h2>
            {/* Selected plan card */}
            <div className="border-2 border-accent bg-accent-wash/40 rounded-[14px] p-4">
              <p className="text-ink-soft">
                Upgrade to <span className="font-medium text-ink">{tier.name}</span> for{' '}
                <span className="font-display text-3xl text-ink align-middle">${tier.price_usd.toFixed(2)}</span>
                <span className="microlabel text-ink-soft">/month</span>
              </p>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="space-y-6">
            <div>
              <label htmlFor="cardholderName" className="microlabel block text-ink-soft mb-2">
                Cardholder Name *
              </label>
              <input
                id="cardholderName"
                name="cardholderName"
                type="text"
                placeholder="John Doe"
                value={formData.cardholderName}
                onChange={handleInputChange}
                className={inputClass('cardholderName')}
              />
              {errors.cardholderName && (
                <p className="text-sm text-err mt-1">{errors.cardholderName}</p>
              )}
            </div>

            <div>
              <label htmlFor="cardNumber" className="microlabel block text-ink-soft mb-2">
                Card Number *
              </label>
              <input
                id="cardNumber"
                name="cardNumber"
                type="text"
                placeholder="1234 5678 9012 3456"
                value={formData.cardNumber}
                onChange={handleInputChange}
                className={inputClass('cardNumber')}
              />
              {errors.cardNumber && (
                <p className="text-sm text-err mt-1">{errors.cardNumber}</p>
              )}
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label htmlFor="expiryDate" className="microlabel block text-ink-soft mb-2">
                  Expiry Date *
                </label>
                <input
                  id="expiryDate"
                  name="expiryDate"
                  type="text"
                  placeholder="MM/YY"
                  value={formData.expiryDate}
                  onChange={handleInputChange}
                  className={inputClass('expiryDate')}
                />
                {errors.expiryDate && (
                  <p className="text-sm text-err mt-1">{errors.expiryDate}</p>
                )}
              </div>

              <div>
                <label htmlFor="cvv" className="microlabel block text-ink-soft mb-2">
                  CVV *
                </label>
                <input
                  id="cvv"
                  name="cvv"
                  type="text"
                  placeholder="123"
                  value={formData.cvv}
                  onChange={handleInputChange}
                  className={inputClass('cvv')}
                />
                {errors.cvv && (
                  <p className="text-sm text-err mt-1">{errors.cvv}</p>
                )}
              </div>
            </div>

            <div className="flex gap-3 pt-6">
              <button
                type="button"
                onClick={onClose}
                disabled={isLoading}
                className="btn-secondary flex-1 py-3 px-4 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isLoading}
                className="btn-accent flex-1 py-3 px-4 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isLoading ? 'Processing...' : 'Complete Payment'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
