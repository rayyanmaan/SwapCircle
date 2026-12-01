'use client';

export default function ConfirmationModal({
  isOpen,
  title,
  message,
  confirmText = 'Confirm',
  cancelText = 'Cancel',
  onConfirm,
  onCancel,
  isLoading = false,
  variant = 'default' // 'default', 'danger'
}) {
  if (!isOpen) return null;

  const confirmButtonClass = variant === 'danger'
    ? 'inline-flex items-center justify-center rounded-full bg-err text-white border border-err hover:bg-[#A83224] transition-colors duration-200 font-medium'
    : 'btn-primary';

  return (
    <div className="modal-backdrop fixed inset-0 flex items-center justify-center z-50 p-4">
      <div className="bg-surface rounded-[20px] border border-line shadow-float animate-fade-in p-6 md:p-8 max-w-sm w-full">
        {/* Logo circles - ring motif */}
        <div className="relative flex items-center justify-center mb-6" aria-hidden="true">
          {/* Left Circle (ultramarine accent) */}
          <div className="relative w-7 h-7 rounded-full border-3 border-accent -mr-2 z-10" />

          {/* Right Circle (ink) */}
          <div className="relative w-7 h-7 rounded-full border-3 border-ink -ml-2 z-0" />
        </div>

        {/* Title */}
        <h2 className="text-xl tracking-tight text-center mb-2">
          {title}
        </h2>

        {/* Message */}
        <p className="text-ink-soft text-center mb-8 text-sm leading-relaxed">
          {message}
        </p>

        {/* Action Buttons */}
        <div className="flex gap-3">
          <button
            onClick={onCancel}
            disabled={isLoading}
            className="btn-secondary flex-1 py-2.5 px-4 disabled:opacity-50"
          >
            {cancelText}
          </button>
          <button
            onClick={onConfirm}
            disabled={isLoading}
            className={`flex-1 py-2.5 px-4 ${confirmButtonClass} disabled:opacity-50`}
          >
            {isLoading ? 'Processing...' : confirmText}
          </button>
        </div>
      </div>
    </div>
  );
}
