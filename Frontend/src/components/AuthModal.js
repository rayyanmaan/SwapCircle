'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/contexts/AuthContext';
import { authAPI } from '@/services/api';

export default function AuthModal({ isOpen, onClose, mode = 'login' }) {
  const { login, register } = useAuth();
  const router = useRouter();
  const [panel, setPanel] = useState(mode); // 'login', 'signup', 'verify', 'forgotRequest', 'forgotSent'
  const [identifier, setIdentifier] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [username, setUsername] = useState('');
  const [fullName, setFullName] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  // For verification flow
  const [verificationEmail, setVerificationEmail] = useState('');
  const [devVerificationLink, setDevVerificationLink] = useState('');
  const [resendCountdown, setResendCountdown] = useState(0);

  // For password reset flow
  const [resetEmail, setResetEmail] = useState('');
  const [devResetLink, setDevResetLink] = useState('');

  // Reset form when mode changes (external mode prop)
  useEffect(() => {
    setPanel(mode);
    setIdentifier('');
    setEmail('');
    setPassword('');
    setConfirmPassword('');
    setUsername('');
    setFullName('');
    setError('');
    setVerificationEmail('');
    setDevVerificationLink('');
    setResetEmail('');
    setDevResetLink('');
  }, [mode]);

  // Clear error when panel changes
  useEffect(() => {
    setError('');
  }, [panel]);

  // Resend countdown timer
  useEffect(() => {
    if (resendCountdown <= 0) return;
    const timer = setTimeout(() => setResendCountdown(resendCountdown - 1), 1000);
    return () => clearTimeout(timer);
  }, [resendCountdown]);

  // Close on Escape
  useEffect(() => {
    const handleEscape = (e) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };

    if (isOpen) {
      document.addEventListener('keydown', handleEscape);
      document.body.style.overflow = 'hidden';
    }

    return () => {
      document.removeEventListener('keydown', handleEscape);
      document.body.style.overflow = 'unset';
    };
  }, [isOpen, onClose]);

  const handleBackdropClick = (e) => {
    if (e.target === e.currentTarget) {
      onClose();
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      if (panel === 'login') {
        // Login
        if (!identifier || !password) {
          setError('Please fill in all fields');
          setLoading(false);
          return;
        }

        const result = await login(identifier, password);
        if (result.success) {
          onClose();
          setIdentifier('');
          setPassword('');
        } else if (result.code === 'email_not_verified') {
          // Show resend verification UI
          setError(`Please verify your email first: ${result.email}`);
          // Could also navigate to a resend panel here
        } else {
          setError(result.error || 'Login failed. Please try again.');
        }
      } else if (panel === 'signup') {
        // Register
        if (!email || !password || !username) {
          setError('Please fill in all required fields');
          setLoading(false);
          return;
        }

        if (password !== confirmPassword) {
          setError('Passwords do not match');
          setLoading(false);
          return;
        }

        if (password.length < 12) {
          setError(
            'Password must be at least 12 characters and include uppercase, lowercase, number, and special character.'
          );
          setLoading(false);
          return;
        }

        if (
          !/[A-Z]/.test(password) ||
          !/[a-z]/.test(password) ||
          !/[0-9]/.test(password) ||
          !/[!@#$%^&*()_+\-=[\]{}|;:,.<>?/`~]/.test(password)
        ) {
          setError(
            'Password must include uppercase, lowercase, number, and special character.'
          );
          setLoading(false);
          return;
        }

        const result = await register(email, password, username, fullName || undefined);
        if (result.success && result.requiresVerification) {
          // Show verification panel
          setVerificationEmail(result.email);
          setDevVerificationLink(result.dev_verification_link || '');
          setPanel('verify');
          setEmail('');
          setPassword('');
          setConfirmPassword('');
          setUsername('');
          setFullName('');
        } else if (result.success) {
          onClose();
          router.push('/onboarding');
          setEmail('');
          setPassword('');
          setConfirmPassword('');
          setUsername('');
          setFullName('');
        } else {
          setError(result.error || 'Registration failed. Please try again.');
        }
      }
    } catch (error) {
      setError(error.message || 'An unexpected error occurred');
    } finally {
      setLoading(false);
    }
  };

  const handleResendVerification = async () => {
    setError('');
    setLoading(true);
    setResendCountdown(60);

    try {
      const result = await authAPI.resendVerificationEmail(verificationEmail);
      if (result.dev_verification_link) {
        setDevVerificationLink(result.dev_verification_link);
      }
    } catch (error) {
      setError('Failed to resend verification email');
    } finally {
      setLoading(false);
    }
  };

  const handlePasswordResetRequest = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      if (!resetEmail) {
        setError('Please enter your email');
        setLoading(false);
        return;
      }

      const result = await authAPI.requestPasswordReset(resetEmail);
      if (result.dev_reset_link) {
        setDevResetLink(result.dev_reset_link);
      }
      setPanel('forgotSent');
    } catch (error) {
      setError(error.message || 'Failed to send password reset email');
    } finally {
      setLoading(false);
    }
  };

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center modal-backdrop p-4 sm:p-6"
      onClick={handleBackdropClick}
      role="dialog"
      aria-modal="true"
      aria-labelledby="modal-title"
    >
      <div className="bg-surface rounded-[20px] border border-line shadow-float animate-fade-in w-full max-w-md p-6 sm:p-7 max-h-[calc(100vh-2rem)] overflow-y-auto">
        {/* Header */}
        <div className="flex items-start justify-between mb-5">
          <h2
            id="modal-title"
            className="text-2xl tracking-tight"
          >
            {panel === 'login' && 'Log In'}
            {panel === 'signup' && 'Sign Up'}
            {panel === 'verify' && 'Verify Your Email'}
            {panel === 'forgotRequest' && 'Reset Password'}
            {panel === 'forgotSent' && 'Check Your Email'}
          </h2>
          <button
            onClick={onClose}
            className="flex items-center justify-center w-9 h-9 shrink-0 rounded-full border border-line hover:border-ink text-ink transition-colors duration-200"
            aria-label="Close modal"
          >
            <svg
              className="w-4 h-4"
              fill="none"
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth="2"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* Mode toggle */}
        {(panel === 'login' || panel === 'signup') && (
          <div className="flex bg-paper border border-line rounded-full p-1 mb-5">
            <button
              type="button"
              aria-label="Switch to login"
              onClick={() => {
                setPanel('login');
                setError('');
              }}
              className={`flex-1 py-2 rounded-full text-sm font-medium transition-colors duration-200 ${
                panel === 'login'
                  ? 'bg-ink text-paper'
                  : 'text-ink-soft hover:text-ink'
              }`}
            >
              Log&nbsp;In
            </button>
            <button
              type="button"
              aria-label="Switch to signup"
              onClick={() => {
                setPanel('signup');
                setError('');
              }}
              className={`flex-1 py-2 rounded-full text-sm font-medium transition-colors duration-200 ${
                panel === 'signup'
                  ? 'bg-ink text-paper'
                  : 'text-ink-soft hover:text-ink'
              }`}
            >
              Sign&nbsp;Up
            </button>
          </div>
        )}

        {/* Content */}
        <div>
          {/* Login Panel */}
          {panel === 'login' && (
            <form onSubmit={handleSubmit}>
              {error && (
                <div className="mb-4 bg-err-wash text-err rounded-[12px] px-4 py-3">
                  <p className="text-sm">{error}</p>
                </div>
              )}

              <div className="space-y-4">
                <div>
                  <label
                    htmlFor="identifier"
                    className="block microlabel text-ink-soft mb-1.5"
                  >
                    Email or Username *
                  </label>
                  <input
                    id="identifier"
                    type="text"
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    required
                    className="input-swapcircle"
                    placeholder="you@example.com or username"
                  />
                </div>

                <div>
                  <label
                    htmlFor="password"
                    className="block microlabel text-ink-soft mb-1.5"
                  >
                    Password *
                  </label>
                  <input
                    id="password"
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                    className="input-swapcircle"
                    placeholder="••••••••"
                  />
                </div>

                <div className="text-right">
                  <button
                    type="button"
                    onClick={() => {
                      setPanel('forgotRequest');
                      setResetEmail('');
                      setError('');
                    }}
                    className="text-xs text-accent hover:underline"
                  >
                    Forgot password?
                  </button>
                </div>
              </div>

              <div className="mt-6">
                <button
                  type="submit"
                  className="btn-primary w-full"
                  disabled={loading}
                >
                  {loading ? 'Logging in...' : 'Log In'}
                </button>
              </div>
            </form>
          )}

          {/* Signup Panel */}
          {panel === 'signup' && (
            <form onSubmit={handleSubmit}>
              {error && (
                <div className="mb-4 bg-err-wash text-err rounded-[12px] px-4 py-3">
                  <p className="text-sm">{error}</p>
                </div>
              )}

              <div className="space-y-4">
                <div>
                  <label
                    htmlFor="username"
                    className="block microlabel text-ink-soft mb-1.5"
                  >
                    Username *
                  </label>
                  <input
                    id="username"
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    required
                    className="input-swapcircle"
                    placeholder="johndoe"
                  />
                </div>

                <div>
                  <label
                    htmlFor="full-name"
                    className="block microlabel text-ink-soft mb-1.5"
                  >
                    Full Name (optional)
                  </label>
                  <input
                    id="full-name"
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="input-swapcircle"
                    placeholder="John Doe"
                  />
                </div>

                <div>
                  <label
                    htmlFor="email"
                    className="block microlabel text-ink-soft mb-1.5"
                  >
                    Email *
                  </label>
                  <input
                    id="email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                    className="input-swapcircle"
                    placeholder="you@example.com"
                  />
                </div>

                <div>
                  <label
                    htmlFor="password"
                    className="block microlabel text-ink-soft mb-1.5"
                  >
                    Password *
                  </label>
                  <input
                    id="password"
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                    className="input-swapcircle"
                    placeholder="••••••••"
                    minLength={12}
                  />
                  <p className="mt-1.5 text-xs text-ink-faint">
                    Must be 12+ chars with uppercase, lowercase, number, and special character.
                  </p>
                </div>

                <div>
                  <label
                    htmlFor="confirm-password"
                    className="block microlabel text-ink-soft mb-1.5"
                  >
                    Confirm Password *
                  </label>
                  <input
                    id="confirm-password"
                    type="password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    required
                    className="input-swapcircle"
                    placeholder="••••••••"
                    minLength={12}
                  />
                </div>
              </div>

              <div className="mt-6">
                <button
                  type="submit"
                  className="btn-primary w-full"
                  disabled={loading}
                >
                  {loading ? 'Signing up...' : 'Sign Up'}
                </button>
              </div>
            </form>
          )}

          {/* Verification Panel */}
          {panel === 'verify' && (
            <div className="space-y-4">
              {error && (
                <div className="bg-err-wash text-err rounded-[12px] px-4 py-3">
                  <p className="text-sm">{error}</p>
                </div>
              )}

              <p className="text-sm text-ink-soft">
                We sent a verification link to <strong className="text-ink font-medium">{verificationEmail}</strong>
              </p>

              {devVerificationLink && (
                <div className="bg-accent-wash rounded-[12px] px-4 py-3">
                  <p className="microlabel text-ink-soft mb-2">
                    [Dev] Verification link:
                  </p>
                  <a
                    href={devVerificationLink}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-xs text-accent hover:underline break-all"
                  >
                    {devVerificationLink}
                  </a>
                </div>
              )}

              <div className="space-y-3">
                <button
                  onClick={handleResendVerification}
                  disabled={resendCountdown > 0 || loading}
                  className="btn-secondary w-full"
                >
                  {resendCountdown > 0
                    ? `Resend in ${resendCountdown}s`
                    : 'Resend Verification'}
                </button>

                <button
                  onClick={() => {
                    setPanel('login');
                    setError('');
                  }}
                  className="text-sm text-accent w-full text-center hover:underline"
                >
                  Back to Login
                </button>
              </div>
            </div>
          )}

          {/* Forgot Password Request Panel */}
          {panel === 'forgotRequest' && (
            <form onSubmit={handlePasswordResetRequest}>
              {error && (
                <div className="mb-4 bg-err-wash text-err rounded-[12px] px-4 py-3">
                  <p className="text-sm">{error}</p>
                </div>
              )}

              <div className="space-y-4">
                <p className="text-sm text-ink-soft">
                  Enter your email address and we&apos;ll send you a link to reset your password.
                </p>

                <div>
                  <label
                    htmlFor="reset-email"
                    className="block microlabel text-ink-soft mb-1.5"
                  >
                    Email *
                  </label>
                  <input
                    id="reset-email"
                    type="email"
                    value={resetEmail}
                    onChange={(e) => setResetEmail(e.target.value)}
                    required
                    className="input-swapcircle"
                    placeholder="you@example.com"
                  />
                </div>
              </div>

              <div className="mt-6 space-y-3">
                <button
                  type="submit"
                  className="btn-primary w-full"
                  disabled={loading}
                >
                  {loading ? 'Sending...' : 'Send Reset Link'}
                </button>

                <button
                  type="button"
                  onClick={() => {
                    setPanel('login');
                    setError('');
                  }}
                  className="text-sm text-accent w-full text-center hover:underline"
                >
                  Back to Login
                </button>
              </div>
            </form>
          )}

          {/* Forgot Password Sent Panel */}
          {panel === 'forgotSent' && (
            <div className="space-y-4">
              <div className="bg-ok-wash text-ok rounded-[12px] px-4 py-3">
                <p className="text-sm">
                  Check your email for a password reset link.
                </p>
              </div>

              {devResetLink && (
                <div className="bg-accent-wash rounded-[12px] px-4 py-3">
                  <p className="microlabel text-ink-soft mb-2">
                    [Dev] Password reset link:
                  </p>
                  <a
                    href={devResetLink}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-xs text-accent hover:underline break-all"
                  >
                    {devResetLink}
                  </a>
                </div>
              )}

              <button
                onClick={() => {
                  setPanel('login');
                  setError('');
                  setResetEmail('');
                  setDevResetLink('');
                }}
                className="btn-primary w-full"
              >
                Back to Login
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
