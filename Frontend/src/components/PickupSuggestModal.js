'use client';

import { useEffect, useId, useState } from 'react';
import { parseServerTime } from '@/utils/pickupDeadline';

export const PICKUP_NOTE_MAX_LENGTH = 140;
export const TOO_LATE_TEXT = 'Pick a time within 7 days of approval.';
export const IN_THE_PAST_TEXT = 'Pick a time in the future.';

const pad = (n) => String(n).padStart(2, '0');

/** "2027-01-14" in local time, for a date input. */
function toDateInput(date) {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/**
 * Pick a date, a time and a spot, with an optional note, to suggest a pickup.
 * Follows the sheet pattern of the Doesn't match reason sheet.
 *
 * `latestTime` is the latest allowed pickup (7 days after approval). Times
 * are local; onSubmit gets { time: "2027-01-14T14:00", spot, note }.
 */
export default function PickupSuggestModal({
  isOpen,
  onSubmit,
  onCancel,
  spots = [],
  latestTime = null,
  isLoading = false,
  error = null,
  now = () => new Date(),
}) {
  const [date, setDate] = useState('');
  const [time, setTime] = useState('');
  const [spot, setSpot] = useState('');
  const [note, setNote] = useState('');
  const [localError, setLocalError] = useState(null);
  const titleId = useId();
  const dateId = useId();
  const timeId = useId();
  const noteId = useId();

  // Start fresh each time the sheet opens
  useEffect(() => {
    if (isOpen) {
      setDate('');
      setTime('');
      setSpot('');
      setNote('');
      setLocalError(null);
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const latest = parseServerTime(latestTime);
  const today = toDateInput(now());
  const lastDay = latest ? toDateInput(latest) : undefined;
  const canSubmit = Boolean(date && time && spot) && !isLoading;

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!canSubmit) return;
    const value = `${date}T${time}`;
    const chosen = new Date(value);
    if (Number.isNaN(chosen.getTime()) || chosen <= now()) {
      setLocalError(IN_THE_PAST_TEXT);
      return;
    }
    if (latest && chosen > latest) {
      setLocalError(TOO_LATE_TEXT);
      return;
    }
    setLocalError(null);
    onSubmit({ time: value, spot, note: note.trim() });
  };

  const shownError = localError || error;

  return (
    <div className="modal-backdrop fixed inset-0 flex items-center justify-center z-50 p-4">
      <form
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onSubmit={handleSubmit}
        className="bg-surface rounded-none border border-line shadow-float animate-fade-in p-6 md:p-8 max-w-md w-full max-h-[90vh] overflow-y-auto"
      >
        <h2 id={titleId} className="font-display uppercase text-xl tracking-tight mb-6">
          Suggest pickup
        </h2>

        <div className="grid grid-cols-2 gap-3 mb-6">
          <div>
            <label htmlFor={dateId} className="microlabel text-ink-soft block mb-2">
              Date
            </label>
            <input
              id={dateId}
              type="date"
              value={date}
              min={today}
              max={lastDay}
              onChange={(e) => setDate(e.target.value)}
              required
              className="w-full rounded-none border border-line bg-white px-3 py-2 text-sm text-ink focus:outline-none focus:border-ink"
            />
          </div>
          <div>
            <label htmlFor={timeId} className="microlabel text-ink-soft block mb-2">
              Time
            </label>
            <input
              id={timeId}
              type="time"
              value={time}
              onChange={(e) => setTime(e.target.value)}
              required
              className="w-full rounded-none border border-line bg-white px-3 py-2 text-sm text-ink focus:outline-none focus:border-ink"
            />
          </div>
        </div>

        <fieldset className="mb-6">
          <legend className="microlabel text-ink-soft block mb-2">Spot</legend>
          <div className="border border-line divide-y divide-line">
            {spots.map((s) => (
              <label
                key={s}
                className={`flex items-center gap-3 px-4 py-3 cursor-pointer text-sm transition-colors ${
                  spot === s ? 'bg-ink text-paper' : 'text-ink hover:bg-swapcircle-alt'
                }`}
              >
                <input
                  type="radio"
                  name="pickup-spot"
                  value={s}
                  checked={spot === s}
                  onChange={() => setSpot(s)}
                  className="accent-current"
                />
                {s}
              </label>
            ))}
          </div>
        </fieldset>

        <label htmlFor={noteId} className="microlabel text-ink-soft block mb-2">
          Note (optional)
        </label>
        <textarea
          id={noteId}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={PICKUP_NOTE_MAX_LENGTH}
          rows={2}
          placeholder="For example, by the front desk"
          className="w-full rounded-none border border-line bg-white px-3 py-2 text-sm text-ink focus:outline-none focus:border-ink"
        />
        <p className="microlabel text-ink-faint mt-1 mb-6 text-right">
          {note.length}/{PICKUP_NOTE_MAX_LENGTH}
        </p>

        {shownError && (
          <p role="alert" className="mb-4 p-3 bg-err-wash border border-err/30 text-err text-sm">
            {shownError}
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
            {isLoading ? 'Sending...' : 'Suggest pickup'}
          </button>
        </div>
      </form>
    </div>
  );
}
