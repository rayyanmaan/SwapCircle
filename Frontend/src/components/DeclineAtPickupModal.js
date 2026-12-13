'use client';

import { useEffect, useId, useState } from 'react';
import { DECLINE_REASONS, DECLINE_NOTE_MAX_LENGTH } from '@/utils/declineReasons';

/**
 * Reason sheet for "Doesn't match": the buyer picks why they are turning the
 * item down at pickup and can add a short note (required for "Something else").
 * Follows the ConfirmationModal pattern: backdrop, title, body, two buttons.
 */
export default function DeclineAtPickupModal({
  isOpen,
  onConfirm,
  onCancel,
  isLoading = false,
  error = null,
}) {
  const [reason, setReason] = useState('');
  const [note, setNote] = useState('');
  const titleId = useId();
  const noteId = useId();
  const noteHintId = useId();

  // Start fresh each time the sheet opens
  useEffect(() => {
    if (isOpen) {
      setReason('');
      setNote('');
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const noteRequired = reason === 'other';
  const canSubmit = !!reason && (!noteRequired || note.trim().length > 0) && !isLoading;

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!canSubmit) return;
    onConfirm(reason, note.trim());
  };

  return (
    <div className="modal-backdrop fixed inset-0 flex items-center justify-center z-50 p-4">
      <form
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onSubmit={handleSubmit}
        className="bg-surface rounded-none border border-line shadow-float animate-fade-in p-6 md:p-8 max-w-md w-full"
      >
        <h2 id={titleId} className="font-display uppercase text-xl tracking-tight mb-6">
          What&apos;s wrong with the item?
        </h2>

        <fieldset className="mb-6">
          <legend className="sr-only">Reason</legend>
          <div className="border border-line divide-y divide-line">
            {DECLINE_REASONS.map((r) => (
              <label
                key={r.value}
                className={`flex items-center gap-3 px-4 py-3 cursor-pointer text-sm transition-colors ${
                  reason === r.value ? 'bg-ink text-paper' : 'text-ink hover:bg-swapcircle-alt'
                }`}
              >
                <input
                  type="radio"
                  name="decline-reason"
                  value={r.value}
                  checked={reason === r.value}
                  onChange={() => setReason(r.value)}
                  className="accent-current"
                />
                {r.label}
              </label>
            ))}
          </div>
        </fieldset>

        <label htmlFor={noteId} className="microlabel text-ink-soft block mb-2">
          Note{noteRequired ? '' : ' (optional)'}
        </label>
        <textarea
          id={noteId}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={DECLINE_NOTE_MAX_LENGTH}
          rows={3}
          required={noteRequired}
          aria-describedby={noteHintId}
          placeholder="Add a short note (optional)"
          className="w-full rounded-none border border-line bg-white px-3 py-2 text-sm text-ink focus:outline-none focus:border-ink"
        />
        <p id={noteHintId} className="microlabel text-ink-faint mt-1 mb-6 flex justify-between gap-4">
          <span>{noteRequired ? 'Add a note for something else' : ''}</span>
          <span>
            {note.length}/{DECLINE_NOTE_MAX_LENGTH}
          </span>
        </p>

        {error && (
          <p role="alert" className="mb-4 p-3 bg-err-wash border border-err/30 text-err text-sm">
            {error}
          </p>
        )}

        <div className="flex gap-3">
          <button
            type="button"
            onClick={onCancel}
            disabled={isLoading}
            className="btn-secondary flex-1 py-2.5 px-4 disabled:opacity-50"
          >
            Back
          </button>
          <button
            type="submit"
            disabled={!canSubmit}
            className="btn-primary flex-1 py-2.5 px-4 disabled:opacity-50"
          >
            {isLoading ? 'Processing...' : "Doesn't match"}
          </button>
        </div>
      </form>
    </div>
  );
}
