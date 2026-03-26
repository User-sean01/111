import React, { useState } from 'react';
import { BookOpenIcon } from './Icons';

interface RegisterViewProps {
  onRegistered: (jwt: string) => void;
  onCancel: () => void;
  embedded?: boolean;
}

const API_BASE = (import.meta as any).env?.VITE_API_BASE || '/api';

const RegisterView: React.FC<RegisterViewProps> = ({ onRegistered, onCancel, embedded }) => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [verifyEmail, setVerifyEmail] = useState('');
  const [code, setCode] = useState('');
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function requestCode() {
    setLoading(true);
    setMessage(null);
    try {
      const res = await fetch(`${API_BASE}/auth/register/request-code`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password })
      });
      const data = await res.json();
      if (data.ok) {
        setVerifyEmail(email);
        setMessage('Code sent. Check email or server log.');
      } else {
        setMessage(data.detail || JSON.stringify(data));
      }
    } catch (e: any) {
      setMessage(e?.message || 'Request failed');
    } finally {
      setLoading(false);
    }
  }

  async function verifyCode() {
    setLoading(true);
    setMessage(null);
    try {
      const res = await fetch(`${API_BASE}/auth/register/verify-code`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: verifyEmail || email, code })
      });
      const data = await res.json();
      if (data.ok) {
        if (data.jwt) {
          localStorage.setItem('token', data.jwt);
          try {
            window.dispatchEvent(new Event('storage'));
            window.dispatchEvent(new Event('auth-token-updated'));
          } catch {}
        }
        onRegistered(data.jwt || '');
      } else {
        setMessage(data.detail || JSON.stringify(data));
      }
    } catch (e: any) {
      setMessage(e?.message || 'Verify failed');
    } finally {
      setLoading(false);
    }
  }

  async function resendCode() {
    setLoading(true);
    setMessage(null);
    try {
      const res = await fetch(`${API_BASE}/auth/register/resend-code`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: verifyEmail || email })
      });
      const data = await res.json();
      if (data.ok) setMessage('Code resent.'); else setMessage(data.detail || JSON.stringify(data));
    } catch (e: any) {
      setMessage(e?.message || 'Resend failed');
    } finally { setLoading(false); }
  }

  const containerClass = embedded ? "" : "min-h-screen bg-gradient-to-br from-[#3DADFF] to-[#0897FF] flex items-center justify-center p-4";
  const cardClass = embedded ? "w-full p-6 space-y-6" : "w-full max-w-md bg-white rounded-2xl shadow-2xl p-8 space-y-6";

  return (
    <div className={containerClass}>
      <div className={cardClass}>
        <div className="text-center">
          <div className="flex justify-center items-center gap-3 mb-4">
            <BookOpenIcon className="w-12 h-12 text-[#3DADFF]" />
            <h1 className="text-3xl font-bold text-gray-800">Create Account</h1>
          </div>
          <p className="text-gray-500">Two-step registration with email code</p>
        </div>

        {message && (
          <div className="text-sm text-center text-red-500">{message}</div>
        )}

        <div className="space-y-4">
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="Email Address"
            className="w-full px-4 py-3 border border-gray-200 rounded-lg focus:ring-2 focus:ring-[#3DADFF] focus:outline-none transition"
          />
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password"
            className="w-full px-4 py-3 border border-gray-200 rounded-lg focus:ring-2 focus:ring-[#3DADFF] focus:outline-none transition"
          />
          {/* The age field has been removed */}
          <button
            onClick={requestCode}
            disabled={loading}
            className="w-full bg-[#3DADFF] text-white font-bold py-3 rounded-lg hover:bg-[#0897FF] focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-[#3DADFF] transition"
          >
            {loading ? 'Requesting...' : 'Request Code'}
          </button>
        </div>

        <hr className="my-2" />

        <div className="space-y-4">
          <input
            type="email"
            value={verifyEmail}
            onChange={(e) => setVerifyEmail(e.target.value)}
            placeholder="Verify Email"
            className="w-full px-4 py-3 border border-gray-200 rounded-lg focus:ring-2 focus:ring-[#3DADFF] focus:outline-none transition"
          />
          <input
            type="text"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="Code"
            className="w-full px-4 py-3 border border-gray-200 rounded-lg focus:ring-2 focus:ring-[#3DADFF] focus:outline-none transition"
          />
          <div className="flex gap-2">
            <button
              onClick={verifyCode}
              disabled={loading}
              className="flex-1 bg-green-500 text-white font-bold py-3 rounded-lg hover:bg-green-600 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-green-500 transition"
            >
              {loading ? 'Verifying...' : 'Verify & Continue'}
            </button>
            <button
              onClick={resendCode}
              disabled={loading}
              className="flex-1 bg-gray-200 text-gray-800 font-bold py-3 rounded-lg hover:bg-gray-300 focus:outline-none transition"
            >
              Resend Code
            </button>
          </div>
          <button
            onClick={onCancel}
            className="w-full text-sm text-[#0897FF] hover:underline font-semibold"
          >
            Back to Login
          </button>
        </div>
      </div>
    </div>
  );
};

export default RegisterView;


