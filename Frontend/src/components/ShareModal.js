'use client';

import { useEffect } from 'react';
import { Close } from '@/components/icons';

export default function ShareModal({ isOpen, onClose, itemTitle, itemUrl }) {
  useEffect(() => {
    const onEsc = (e) => e.key === 'Escape' && onClose();
    if (isOpen) document.addEventListener('keydown', onEsc);
    return () => document.removeEventListener('keydown', onEsc);
  }, [isOpen, onClose]);

  if (!isOpen) return null;
  const url = itemUrl || (typeof window !== 'undefined' ? window.location.href : '');
  const text = `Check this out on SwapCircle: ${itemTitle}`;

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(url);
      onClose({ copied: true });
    } catch (_) {
      onClose({ copied: false });
    }
  };

  const webShare = async () => {
    try {
      if (navigator.share) {
        await navigator.share({ title: 'SwapCircle', text, url });
        onClose({ shared: true });
      }
    } catch (_) {
      onClose({ shared: false });
    }
  };

  const waUrl = `https://wa.me/?text=${encodeURIComponent(text + ' ' + url)}`;
  const mailto = `mailto:?subject=${encodeURIComponent('SwapCircle: ' + itemTitle)}&body=${encodeURIComponent(text + '\n' + url)}`;

  const iconButtonClass = 'w-11 h-11 inline-flex items-center justify-center rounded-full border border-line hover:border-ink text-ink transition-colors duration-200';

  return (
    <div className="modal-backdrop fixed inset-0 flex items-center justify-center z-50 p-4" onClick={(e)=>{ if(e.target===e.currentTarget) onClose(); }}>
      <div className="bg-surface rounded-[20px] border border-line shadow-float animate-fade-in p-6 md:p-8 w-full max-w-sm relative">
        <button
          onClick={onClose}
          aria-label="Close"
          title="Close"
          className="absolute top-4 right-4 w-9 h-9 flex items-center justify-center rounded-full border border-line hover:border-ink text-ink-soft hover:text-ink transition-colors duration-200"
        >
          <Close className="w-4 h-4" />
        </button>

        <h2 className="text-xl tracking-tight mb-4">Share Item</h2>

        {/* Link + copy */}
        <div className="flex items-center gap-2 mb-6">
          <input
            type="text"
            readOnly
            value={url}
            className="input-swapcircle flex-1 min-w-0 text-sm text-ink-soft"
            aria-label="Item link"
            onFocus={(e)=>e.target.select()}
          />
          <button onClick={copyLink} className="btn-secondary shrink-0 px-4">Copy link</button>
        </div>

        {/* Social share */}
        <div className="flex items-center justify-center gap-4">
          {typeof navigator !== 'undefined' && navigator.share && (
            <button onClick={webShare} className={iconButtonClass} aria-label="Share via…" title="Share via…">
              <svg className="w-5 h-5" fill="none" stroke="currentColor" strokeWidth="1.8" viewBox="0 0 24 24" aria-hidden="true">
                <path strokeLinecap="round" strokeLinejoin="round" d="M7.217 10.907a2.25 2.25 0 100 2.186m0-2.186c.18.324.283.696.283 1.093s-.103.77-.283 1.093m0-2.186l9.566-5.314m-9.566 7.5l9.566 5.314m0 0a2.25 2.25 0 103.935 2.186 2.25 2.25 0 00-3.935-2.186zm0-12.814a2.25 2.25 0 103.933-2.185 2.25 2.25 0 00-3.933 2.185z" />
              </svg>
            </button>
          )}
          <a href={waUrl} target="_blank" rel="noopener noreferrer" className={iconButtonClass} aria-label="Share on WhatsApp" title="Share on WhatsApp">
            <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z"/>
            </svg>
          </a>
          <a href={mailto} className={iconButtonClass} aria-label="Share via Email" title="Share via Email">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" strokeWidth="1.8" viewBox="0 0 24 24" aria-hidden="true">
              <path strokeLinecap="round" strokeLinejoin="round" d="M21.75 6.75v10.5a2.25 2.25 0 01-2.25 2.25h-15a2.25 2.25 0 01-2.25-2.25V6.75m19.5 0A2.25 2.25 0 0019.5 4.5h-15a2.25 2.25 0 00-2.25 2.25m19.5 0v.243a2.25 2.25 0 01-1.07 1.916l-7.5 4.615a2.25 2.25 0 01-2.36 0L3.32 8.91a2.25 2.25 0 01-1.07-1.916V6.75" />
            </svg>
          </a>
        </div>
      </div>
    </div>
  );
}
