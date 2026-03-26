
import React, { useState } from 'react';
import { BookOpenIcon } from './Icons';

interface LoginViewProps {
  onLogin: () => void;
  onGoRegister?: () => void;
  embedded?: boolean;
}

const API_BASE = (import.meta as any).env?.VITE_API_BASE || '/api';

const LoginView: React.FC<LoginViewProps> = ({ onLogin, onGoRegister, embedded }) => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function doLogin() {
    setLoading(true);
    setMessage(null);
    try {
      const res = await fetch(`${API_BASE}/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password })
      });
      const data = await res.json();
      if (data.ok) {
        if (data.jwt) {
          localStorage.setItem('token', data.jwt);
          // Broadcast token update (storage does not automatically trigger on the same page, manual trigger + custom event)
          try {
            window.dispatchEvent(new Event("storage"));
            window.dispatchEvent(new Event("auth-token-updated"));
          } catch {}
        }
        onLogin();
      } else {
        setMessage(data.detail || 'Login failed. Make sure email is verified.');
      }
    } catch (e: any) {
      setMessage(e?.message || 'Network error');
    } finally {
      setLoading(false);
    }
  }

  const containerClass = embedded ? "" : "min-h-screen bg-gradient-to-br from-[#3DADFF] to-[#0897FF] flex items-center justify-center p-4";
  const cardClass = embedded ? "w-full p-6 space-y-6" : "w-full max-w-md bg-white rounded-2xl shadow-2xl p-8 space-y-6";

  return (
    <div className={containerClass}>
      <div className={cardClass}>
        <div className="text-center">
          <div className="flex justify-center items-center gap-3 mb-4">
            <BookOpenIcon className="w-12 h-12 text-[#3DADFF]" />
            <h1 className="text-3xl font-bold text-gray-800">AI Maths Tutor</h1>
          </div>
          <p className="text-gray-500">Only verified emails can login</p>
        </div>

        {message && <div className="text-sm text-center text-red-500">{message}</div>}

        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); doLogin(); }}>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="Email Address"
            className="w-full px-4 py-3 border border-gray-200 rounded-lg focus:ring-2 focus:ring-[#3DADFF] focus:outline-none transition"
            required
          />
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password"
            className="w-full px-4 py-3 border border-gray-200 rounded-lg focus:ring-2 focus:ring-[#3DADFF] focus:outline-none transition"
            required
          />
          <button
            type="submit"
            disabled={loading}
            className="w-full bg-[#3DADFF] text-white font-bold py-3 rounded-lg hover:bg-[#0897FF] focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-[#3DADFF] transition transform hover:scale-105"
          >
            {loading ? 'Logging in...' : 'Login'}
          </button>
        </form>

        <div className="text-center">
          <button
            onClick={() => onGoRegister?.()}
            className="text-sm text-[#0897FF] hover:underline font-semibold"
          >
            Don't have an account? Register
          </button>
        </div>
      </div>
    </div>
  );
};

export default LoginView;
