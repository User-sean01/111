
import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import "./global.css";
import "katex/dist/katex.min.css";

// When a new session opens the page for the first time: Require re-login/Guest mode (clear persistent token)
try {
  const started = sessionStorage.getItem('session_started');
  if (!started) {
    sessionStorage.setItem('session_started', '1');
    localStorage.removeItem('token');
    window.dispatchEvent(new Event('auth-token-updated'));
  }
} catch {}

const rootElement = document.getElementById('root');
if (!rootElement) {
  throw new Error("Could not find root element to mount to");
}

const root = ReactDOM.createRoot(rootElement);
root.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
