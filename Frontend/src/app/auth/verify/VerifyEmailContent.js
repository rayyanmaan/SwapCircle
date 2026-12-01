'use client';

import { useEffect, useState } from 'react';
import { useSearchParams, useRouter } from 'next/navigation';
import { authAPI } from '@/services/api';
import Link from 'next/link';

export default function VerifyEmailContent() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const token = searchParams.get('token');

  const [status, setStatus] = useState('loading');
  const [message, setMessage] = useState('');

  useEffect(() => {
    if (!token) {
      setStatus('error');
      setMessage('No verification token provided.');
      return;
    }

    const verifyEmail = async () => {
      try {
        await authAPI.verifyEmail(token);
        setStatus('success');
        setMessage('Email verified successfully! You can now log in.');
      } catch (error) {
        setStatus('error');
        setMessage(error.message || 'Failed to verify email. Link may be invalid or expired.');
      }
    };

    verifyEmail();
  }, [token]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-paper py-16 px-4 sm:px-6 lg:px-8">
      <div className="max-w-md w-full mx-auto bg-surface border border-line rounded-[20px] p-8">
        <div className="text-center">
          <h1 className="text-3xl md:text-4xl tracking-tight">Email Verification</h1>
        </div>

        <div className="mt-8">
          {status === 'loading' && (
            <div className="text-center">
              <div className="w-8 h-8 is-round rounded-full border-2 border-line border-t-ink animate-spin mx-auto"></div>
              <p className="mt-4 microlabel text-ink-soft">Verifying your email...</p>
            </div>
          )}

          {status === 'success' && (
            <div className="text-center">
              <div className="mx-auto flex items-center justify-center h-12 w-12 rounded-full bg-ok-wash">
                <svg className="h-6 w-6 text-ok" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                </svg>
              </div>
              <div className="mt-4 bg-ok-wash text-ok rounded-[12px] px-4 py-3">
                <p className="text-sm">{message}</p>
              </div>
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
              <div className="mt-4 bg-err-wash text-err rounded-[12px] px-4 py-3">
                <p className="text-sm">{message}</p>
              </div>
              <Link href="/?login=true" className="mt-6 btn-secondary">Back to Login</Link>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
