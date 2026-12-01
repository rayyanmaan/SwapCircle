'use client';

import { useEffect, useState } from 'react';
import { useSearchParams, useRouter } from 'next/navigation';
import { authAPI } from '@/services/api';
import Link from 'next/link';
import { Check, Spinner } from '@/components/icons';

export default function ResetPasswordContent() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const token = searchParams.get('token');

  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [status, setStatus] = useState('form');
  const [message, setMessage] = useState('');
  const [errors, setErrors] = useState([]);

  const validatePassword = (pwd) => {
    const errs = [];
    if (pwd.length < 12) errs.push('At least 12 characters');
    if (!/[A-Z]/.test(pwd)) errs.push('Uppercase letter');
    if (!/[a-z]/.test(pwd)) errs.push('Lowercase letter');
    if (!/[0-9]/.test(pwd)) errs.push('Number');
    if (!/[!@#$%^&*()_+\-=[\]{}|;:,.<>?/`~]/.test(pwd)) errs.push('Special character');
    return errs;
  };

  const passwordErrors = password ? validatePassword(password) : [];
  const isPasswordValid = passwordErrors.length === 0;
  const isFormValid = isPasswordValid && password === confirmPassword && password.length > 0;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!token) { setStatus('error'); setMessage('No reset token provided.'); return; }
    if (!isFormValid) { setMessage('Please fix the errors above.'); return; }
    setStatus('loading');
    try {
      await authAPI.confirmPasswordReset(token, password);
      setStatus('success');
      setMessage('Password reset successfully! You can now log in with your new password.');
    } catch (error) {
      setStatus('error');
      setMessage(error.message || 'Failed to reset password. Link may be invalid or expired.');
    }
  };

  if (!token) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-paper py-16 px-4">
        <div className="max-w-md w-full mx-auto bg-surface border border-line rounded-[20px] p-8 text-center">
          <div className="mx-auto flex items-center justify-center h-12 w-12 rounded-full bg-err-wash">
            <svg className="h-6 w-6 text-err" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </div>
          <div className="mt-4 bg-err-wash text-err rounded-[12px] px-4 py-3">
            <p className="text-sm">No reset token provided.</p>
          </div>
          <Link href="/?login=true" className="mt-6 btn-secondary">Back to Login</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-paper py-16 px-4 sm:px-6 lg:px-8">
      <div className="max-w-md w-full mx-auto bg-surface border border-line rounded-[20px] p-8">
        <div className="text-center">
          <h1 className="text-3xl md:text-4xl tracking-tight">Reset Your Password</h1>
        </div>

        <div className="mt-8">
          {status === 'form' && (
            <form onSubmit={handleSubmit} className="space-y-4">
              {message && (
                <div className="bg-err-wash text-err rounded-[12px] px-4 py-3">
                  <p className="text-sm">{message}</p>
                </div>
              )}
              <div>
                <label htmlFor="password" className="block microlabel text-ink-soft mb-1.5">New Password *</label>
                <input id="password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} className="input-swapcircle" placeholder="••••••••" />
                {password && !isPasswordValid && (
                  <div className="mt-2 text-xs text-err">
                    <p>Password must include:</p>
                    <ul className="list-disc list-inside">{passwordErrors.map((err) => <li key={err}>{err}</li>)}</ul>
                  </div>
                )}
                {isPasswordValid && password && <p className="mt-2 text-xs text-ok"><Check className="w-3.5 h-3.5 inline-block mr-1" />Password is strong</p>}
              </div>
              <div>
                <label htmlFor="confirm-password" className="block microlabel text-ink-soft mb-1.5">Confirm Password *</label>
                <input id="confirm-password" type="password" value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} className="input-swapcircle" placeholder="••••••••" />
                {confirmPassword && password !== confirmPassword && <p className="mt-1 text-xs text-err">Passwords do not match</p>}
                {confirmPassword && password === confirmPassword && <p className="mt-1 text-xs text-ok"><Check className="w-3.5 h-3.5 inline-block mr-1" />Passwords match</p>}
              </div>
              <button type="submit" disabled={!isFormValid || status === 'loading'} className="btn-primary w-full">
                {status === 'loading' ? 'Resetting...' : 'Reset Password'}
              </button>
              <Link href="/?login=true" className="block text-center text-sm text-accent hover:underline">Back to Login</Link>
            </form>
          )}

          {status === 'loading' && (
            <div className="text-center">
              <Spinner className="w-8 h-8 mx-auto" />
              <p className="mt-4 microlabel text-ink-soft">Resetting your password...</p>
            </div>
          )}

          {status === 'success' && (
            <div className="text-center">
              <div className="mx-auto flex items-center justify-center h-12 w-12 rounded-full bg-ok-wash">
                <svg className="h-6 w-6 text-ok" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                </svg>
              </div>
              <div className="mt-4 bg-ok-wash text-ok rounded-[12px] px-4 py-3"><p className="text-sm">{message}</p></div>
              <Link href="/?login=true" className="mt-6 btn-primary">Go to Login</Link>
            </div>
          )}

          {status === 'error' && (
            <div className="text-center">
              <div className="mx-auto flex items-center justify-center h-12 w-12 rounded-full bg-err-wash">
                <svg className="h-6 w-6 text-err" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </div>
              <div className="mt-4 bg-err-wash text-err rounded-[12px] px-4 py-3"><p className="text-sm">{message}</p></div>
              <Link href="/?login=true" className="mt-6 btn-secondary">Back to Login</Link>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
