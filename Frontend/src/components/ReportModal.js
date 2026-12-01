'use client';

import { useEffect, useState } from 'react';
import { reportAPI } from '@/services/api';

const REASONS = [
  { value: 'spam', label: 'Spam or misleading listing' },
  { value: 'inappropriate', label: 'Inappropriate or offensive content' },
  { value: 'prohibited', label: 'Prohibited item' },
  { value: 'fraud', label: 'Fraud or scam' },
  { value: 'duplicate', label: 'Duplicate listing' },
  { value: 'other', label: 'Other' },
];

export default function ReportModal({ isOpen, onClose, targetType = 'item', targetId, itemUrl }) {
  const [reason, setReason] = useState('inappropriate');
  const [details, setDetails] = useState('');
  const [otherReason, setOtherReason] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    const onEsc = (e) => e.key === 'Escape' && onClose();
    if (isOpen) document.addEventListener('keydown', onEsc);
    return () => document.removeEventListener('keydown', onEsc);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const submit = async () => {
    if (reason === 'other' && !otherReason.trim()) {
      setError('Please describe the issue.');
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const mergedDetails = reason === 'other'
        ? otherReason + (details ? `\n${details}` : '')
        : details;

      await reportAPI.submitReport({
        target_type: targetType,
        target_id: targetId,
        reason,
        details: mergedDetails || null,
        item_url: itemUrl,
      });
      onClose({ success: true });
    } catch (e) {
      setError(e.message || 'Failed to submit report');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop fixed inset-0 flex items-center justify-center z-50 p-4" onClick={(e)=>{ if(e.target===e.currentTarget) onClose(); }}>
      <div className="bg-surface rounded-[20px] border border-line shadow-float animate-fade-in p-6 md:p-8 w-full max-w-sm">
        <h2 className="text-xl tracking-tight mb-2">Report {targetType === 'item' ? 'Item' : 'User'}</h2>
        <p className="text-ink-soft text-sm mb-4">Tell us what's wrong. We'll review and take action.</p>
        {error && (
          <div className="mb-3 p-2 bg-err-wash border border-err/30 rounded-xl text-err text-sm">{error}</div>
        )}
        <div className="space-y-3">
          <div>
            <p className="microlabel block text-ink-soft mb-2">Reason</p>
            <div className="flex flex-wrap gap-2">
              {REASONS.map(r => (
                <label
                  key={r.value}
                  className={`inline-flex items-center px-4 py-1.5 rounded-full text-sm cursor-pointer transition-colors duration-200 ${
                    reason === r.value
                      ? 'bg-ink text-paper border border-ink'
                      : 'border border-line text-ink-soft hover:border-ink'
                  }`}
                >
                  <input
                    type="radio"
                    name="report-reason"
                    value={r.value}
                    checked={reason === r.value}
                    onChange={(e)=>setReason(e.target.value)}
                    className="sr-only"
                  />
                  <span>{r.label}</span>
                </label>
              ))}
            </div>
          </div>
          {reason === 'other' && (
            <div>
              <label className="microlabel block text-ink-soft mb-1">Describe the issue *</label>
              <input
                type="text"
                value={otherReason}
                onChange={(e)=>setOtherReason(e.target.value)}
                className="input-swapcircle w-full"
                placeholder="Tell us what's wrong"
              />
            </div>
          )}
          <div>
            <label className="microlabel block text-ink-soft mb-1">Additional details (optional)</label>
            <textarea className="input-swapcircle w-full resize-none" rows={4} value={details} onChange={(e)=>setDetails(e.target.value)} placeholder="Add context or links…"/>
          </div>
          <button
            onClick={submit}
            disabled={submitting}
            className="w-full py-2 inline-flex items-center justify-center rounded-full bg-err text-white border border-err hover:bg-[#A83224] font-medium transition-colors duration-200 disabled:opacity-50"
          >
            {submitting ? 'Submitting…' : 'Submit Report'}
          </button>
          <button onClick={onClose} className="btn-secondary w-full py-2">Cancel</button>
        </div>
      </div>
    </div>
  );
}
