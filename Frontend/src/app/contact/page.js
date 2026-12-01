'use client';

import { useState } from 'react';
import { API_BASE_URL } from '@/config/constants';
import Footer from '@/components/Footer';

// Modal type constants to prevent typos
const MODAL_TYPES = {
  CONTACT: 'contact',
  FEEDBACK: 'feedback',
  BUG: 'bug'
};

export default function ContactPage() {
  const [activeModal, setActiveModal] = useState(null);
  const [showSuccess, setShowSuccess] = useState(false);
  const [successEmail, setSuccessEmail] = useState('');
  const [formData, setFormData] = useState({
    name: '',
    email: '',
    subject: '',
    message: ''
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [showConfirmClose, setShowConfirmClose] = useState(false);

  const hasUnsavedChanges = () => {
    return formData.name || formData.email || formData.subject || formData.message;
  };

  const handleInputChange = (e) => {
    const { name, value } = e.target;
    setFormData(prev => ({
      ...prev,
      [name]: value
    }));
    // Clear errors when user starts typing
    setError('');
    if (fieldErrors[name]) {
      setFieldErrors(prev => ({
        ...prev,
        [name]: ''
      }));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    setFieldErrors({});

    try {
      const response = await fetch(`${API_BASE_URL}/contact`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          name: formData.name,
          email: formData.email,
          subject: formData.subject,
          message: formData.message,
          type: activeModal
        })
      });

      if (response.ok) {
        setSuccessEmail(formData.email);
        setShowSuccess(true);
        setFormData({
          name: '',
          email: '',
          subject: '',
          message: ''
        });

        setTimeout(() => {
          setShowSuccess(false);
          setActiveModal(null);
          setSuccessEmail('');
        }, 7000);
      } else {
        const errorData = await response.json();

        // Handle field-specific validation errors
        if (errorData.detail && typeof errorData.detail === 'object') {
          setFieldErrors(errorData.detail);
        } else if (Array.isArray(errorData.detail)) {
          // Handle validation errors array
          const errors = {};
          errorData.detail.forEach(err => {
            if (err.loc && err.loc.length > 0) {
              const field = err.loc[err.loc.length - 1];
              errors[field] = err.msg;
            }
          });
          if (Object.keys(errors).length > 0) {
            setFieldErrors(errors);
          } else {
            setError(errorData.detail[0]?.msg || 'Failed to send message. Please try again.');
          }
        } else {
          setError(errorData.detail || 'Failed to send message. Please try again.');
        }
      }
    } catch (error) {
      console.error('Error:', error);
      setError('Error sending message. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const handleCloseModal = () => {
    if (hasUnsavedChanges()) {
      setShowConfirmClose(true);
    } else {
      setActiveModal(null);
      setError('');
      setFieldErrors({});
      setShowConfirmClose(false);
    }
  };

  const getModalTitle = () => {
    if (activeModal === MODAL_TYPES.CONTACT) return 'Contact us';
    if (activeModal === MODAL_TYPES.FEEDBACK) return 'Share your feedback';
    if (activeModal === MODAL_TYPES.BUG) return 'Report a bug';
    return '';
  };

  const getModalDescription = () => {
    if (activeModal === MODAL_TYPES.CONTACT) return 'Get in touch with our support team.';
    if (activeModal === MODAL_TYPES.FEEDBACK) return 'Help us improve by sharing your thoughts.';
    if (activeModal === MODAL_TYPES.BUG) return 'Report errors or bugs to the team.';
    return '';
  };

  const getMessagePlaceholder = () => {
    if (activeModal === MODAL_TYPES.CONTACT) return 'How can we help?';
    if (activeModal === MODAL_TYPES.FEEDBACK) return 'Tell us how we can improve...';
    if (activeModal === MODAL_TYPES.BUG) return 'Describe the issue in a few sentences...';
    return '';
  };

  return (
    <main className="min-h-screen bg-paper">
      {/* Split layout: info column + actions column */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16 md:py-24">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-12 lg:gap-20 items-start">
          {/* Info column */}
          <div>
            <p className="microlabel text-accent mb-4">CONTACT & SUPPORT</p>
            <h1 className="text-4xl md:text-5xl tracking-tight mb-6">Questions? We have answers</h1>
            <p className="text-ink-soft text-lg leading-relaxed mb-12">We're here to help. Reach out for support or share your feedback to help us enhance your experience.</p>

            <dl>
              <div className="border-t border-line py-5">
                <dt className="microlabel text-ink-faint mb-1">Email</dt>
                <dd className="text-ink">support@swapcircle.com</dd>
              </div>
              <div className="border-t border-line py-5">
                <dt className="microlabel text-ink-faint mb-1">Response time</dt>
                <dd className="text-ink">Within 48 business hours</dd>
              </div>
              <div className="border-t border-b border-line py-5">
                <dt className="microlabel text-ink-faint mb-1">Location</dt>
                <dd className="text-ink">Minerva University, Buenos Aires, Argentina</dd>
              </div>
            </dl>
          </div>

          {/* Actions column */}
          <div className="space-y-6">
            {/* Card 1: Contact our team */}
            <div className="bg-surface border border-line rounded-[20px] p-8 transition-colors duration-200 hover:border-ink">
              <h3 className="text-2xl tracking-tight mb-3">Contact our team</h3>
              <p className="text-ink-soft mb-6 text-sm leading-relaxed">Need assistance or have a question? Get in touch with our team for support.</p>
              <button
                onClick={() => setActiveModal(MODAL_TYPES.CONTACT)}
                className="w-full btn-primary"
              >
                Contact us
              </button>
            </div>

            {/* Card 2: Leave feedback */}
            <div className="bg-surface border border-line rounded-[20px] p-8 transition-colors duration-200 hover:border-ink">
              <h3 className="text-2xl tracking-tight mb-3">Leave feedback</h3>
              <p className="text-ink-soft mb-6 text-sm leading-relaxed">Your feedback is valuable to us. Share your ideas to help us improve our products and services.</p>
              <button
                onClick={() => setActiveModal(MODAL_TYPES.FEEDBACK)}
                className="w-full btn-primary"
              >
                Share feedback
              </button>
            </div>

            {/* Card 3: Report a bug */}
            <div className="bg-surface border border-line rounded-[20px] p-8 transition-colors duration-200 hover:border-ink">
              <h3 className="text-2xl tracking-tight mb-3">Report a bug</h3>
              <p className="text-ink-soft mb-6 text-sm leading-relaxed">Notice something that's not quite right? Report errors or bugs to our team and we will get it fixed as soon as possible!</p>
              <button
                onClick={() => setActiveModal(MODAL_TYPES.BUG)}
                className="w-full btn-primary"
              >
                Report bug
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* ========== CONTACT FORM MODAL ========== */}
      {activeModal && !showSuccess && (
        <>
          {/* Blur Background - Only clickable when NOT loading */}
          <div
            className={`modal-backdrop fixed inset-0 z-40 ${!loading ? 'cursor-pointer' : 'cursor-not-allowed'}`}
            onClick={() => !loading && handleCloseModal()}
          />

          <div className="fixed inset-0 flex items-center justify-center z-50 pointer-events-none px-4">
            <div className="relative bg-surface border border-line rounded-[20px] p-8 max-w-md w-full shadow-float animate-fade-in pointer-events-auto">
              <button
                onClick={handleCloseModal}
                disabled={loading}
                aria-label="Close modal"
                className="absolute top-6 right-6 text-ink-faint hover:text-ink transition-colors duration-200 text-2xl disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
              >
                ×
              </button>

              <h2 className="text-2xl tracking-tight mb-2">
                {getModalTitle()}
              </h2>
              <div className="w-10 h-0.5 bg-accent rounded-full mb-4"></div>
              <p className="text-ink-soft mb-6 text-sm">
                {getModalDescription()}
              </p>

              {/* General Error Message Display */}
              {error && (
                <div className="mb-4 p-3 bg-err-wash border border-err/30 rounded-xl">
                  <p className="text-err text-sm">{error}</p>
                </div>
              )}

              <form onSubmit={handleSubmit} className="space-y-4">
                <div>
                  <label htmlFor="name" className="microlabel block text-ink-soft mb-2">
                    Your name
                  </label>
                  <input
                    id="name"
                    type="text"
                    name="name"
                    value={formData.name}
                    onChange={handleInputChange}
                    placeholder="Your name"
                    required
                    className={`w-full text-sm ${
                      fieldErrors.name
                        ? 'px-4 py-3 rounded-xl bg-err-wash border border-err text-ink placeholder:text-ink-faint focus:outline-none transition-colors duration-200'
                        : 'input-swapcircle'
                    }`}
                  />
                  {fieldErrors.name && <p className="text-err text-xs mt-1">{fieldErrors.name}</p>}
                </div>

                <div>
                  <label htmlFor="email" className="microlabel block text-ink-soft mb-2">
                    Email address
                  </label>
                  <input
                    id="email"
                    type="email"
                    name="email"
                    value={formData.email}
                    onChange={handleInputChange}
                    placeholder="Enter your email"
                    required
                    className={`w-full text-sm ${
                      fieldErrors.email
                        ? 'px-4 py-3 rounded-xl bg-err-wash border border-err text-ink placeholder:text-ink-faint focus:outline-none transition-colors duration-200'
                        : 'input-swapcircle'
                    }`}
                  />
                  {fieldErrors.email && <p className="text-err text-xs mt-1">{fieldErrors.email}</p>}
                </div>

                <div>
                  <label htmlFor="subject" className="microlabel block text-ink-soft mb-2">
                    Subject
                  </label>
                  <input
                    id="subject"
                    type="text"
                    name="subject"
                    value={formData.subject}
                    onChange={handleInputChange}
                    placeholder="Subject"
                    required
                    className={`w-full text-sm ${
                      fieldErrors.subject
                        ? 'px-4 py-3 rounded-xl bg-err-wash border border-err text-ink placeholder:text-ink-faint focus:outline-none transition-colors duration-200'
                        : 'input-swapcircle'
                    }`}
                  />
                  {fieldErrors.subject && <p className="text-err text-xs mt-1">{fieldErrors.subject}</p>}
                </div>

                <div>
                  <label htmlFor="message" className="microlabel block text-ink-soft mb-2">
                    Message
                  </label>
                  <textarea
                    id="message"
                    name="message"
                    value={formData.message}
                    onChange={handleInputChange}
                    placeholder={getMessagePlaceholder()}
                    required
                    rows="4"
                    className={`w-full resize-none text-sm ${
                      fieldErrors.message
                        ? 'px-4 py-3 rounded-xl bg-err-wash border border-err text-ink placeholder:text-ink-faint focus:outline-none transition-colors duration-200'
                        : 'input-swapcircle'
                    }`}
                  />
                  {fieldErrors.message && <p className="text-err text-xs mt-1">{fieldErrors.message}</p>}
                </div>

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full btn-primary disabled:opacity-50"
                >
                  {loading ? 'Sending...' : 'Submit'}
                </button>
              </form>
            </div>

            {/* Unsaved Changes Confirmation Modal */}
            {showConfirmClose && (
              <>
                <div className="modal-backdrop fixed inset-0 z-50" />
                <div className="fixed inset-0 flex items-center justify-center z-50 pointer-events-none px-4">
                  <div className="bg-surface border border-line rounded-[20px] p-6 max-w-sm w-full shadow-float animate-fade-in pointer-events-auto">
                    <h3 className="text-lg tracking-tight mb-3">Discard changes?</h3>
                    <p className="text-ink-soft text-sm mb-6">You have unsaved changes. Are you sure you want to close?</p>
                    <div className="flex gap-3">
                      <button
                        onClick={() => setShowConfirmClose(false)}
                        className="flex-1 btn-secondary"
                      >
                        Keep editing
                      </button>
                      <button
                        onClick={() => {
                          setActiveModal(null);
                          setFormData({ name: '', email: '', subject: '', message: '' });
                          setError('');
                          setFieldErrors({});
                          setShowConfirmClose(false);
                        }}
                        className="flex-1 px-4 py-2 bg-err text-white border border-err rounded-full font-medium hover:bg-[#A83224] transition-colors duration-200 cursor-pointer"
                      >
                        Discard
                      </button>
                    </div>
                  </div>
                </div>
              </>
            )}
          </div>
        </>
      )}

      {/* ========== SUCCESS MODAL ========== */}
      {showSuccess && (
        <>
          <div
            className="modal-backdrop fixed inset-0 z-40 cursor-pointer"
            onClick={() => setShowSuccess(false)}
          />

          <div className="fixed inset-0 flex items-center justify-center z-50 pointer-events-none px-4">
            <div className="bg-surface border border-line rounded-[20px] p-8 max-w-sm w-full shadow-float animate-fade-in pointer-events-auto text-center">
              <div className="mb-4 flex justify-center">
                <div className="w-16 h-16 bg-ok-wash rounded-full flex items-center justify-center">
                  <svg className="w-8 h-8 text-ok" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                  </svg>
                </div>
              </div>

              <h3 className="text-2xl tracking-tight mb-3">Submitted!</h3>
              <p className="text-ink-soft text-sm leading-relaxed">
                Thanks for reaching out. We've received your message and will get back to you soon. A confirmation email has been sent to <span className="font-medium text-ink">{successEmail}</span>.
              </p>
            </div>
          </div>
        </>
      )}

      {/* Footer */}
      <Footer />
    </main>
  );
}
