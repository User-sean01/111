// components/tests/RegisterView.test.tsx
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

import RegisterView from '../RegisterView';

// Simple icon mock to avoid importing real SVG logic
vi.mock('../Icons', () => ({
  __esModule: true,
  BookOpenIcon: (props: any) => <span data-testid="book-icon" {...props} />,
}));

describe('RegisterView', () => {
  const originalFetch = global.fetch;
  const originalDispatchEvent = window.dispatchEvent;

  beforeEach(() => {
    vi.resetAllMocks();
    window.localStorage.clear();
  });

  afterEach(() => {
    global.fetch = originalFetch as any;
    window.dispatchEvent = originalDispatchEvent;
  });

  it('renders title and helper text (unit test)', () => {
    const onRegistered = vi.fn();
    const onCancel = vi.fn();

    render(
      <RegisterView
        onRegistered={onRegistered}
        onCancel={onCancel}
      />,
    );

    expect(screen.getByText(/Create Account/i)).toBeInTheDocument();
    expect(screen.getByText(/Two-step registration/i)).toBeInTheDocument();
  });

  it('Request Code: calls backend and shows success message (integration step 1)', async () => {
    const onRegistered = vi.fn();
    const onCancel = vi.fn();

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ ok: true }),
    });
    global.fetch = fetchMock as any;

    render(
      <RegisterView
        onRegistered={onRegistered}
        onCancel={onCancel}
      />,
    );

    fireEvent.change(screen.getByPlaceholderText('Email Address'), {
      target: { value: 'foo@example.com' },
    });
    fireEvent.change(screen.getByPlaceholderText('Password'), {
      target: { value: 'secret' },
    });

    fireEvent.click(
      screen.getByRole('button', { name: /Request Code/i }),
    );

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalled();
    });

    const [url, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain('/auth/register/request-code');
    expect(options.method).toBe('POST');
    expect(options.body).toContain('foo@example.com');
    expect(
      await screen.findByText(/Code sent\. Check email or server log\./i),
    ).toBeInTheDocument();
  });

  it('Verify & Continue: on success writes token and calls onRegistered (integration step 2)', async () => {
    const onRegistered = vi.fn();
    const onCancel = vi.fn();

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ ok: true, jwt: 'registered-jwt' }),
    });
    global.fetch = fetchMock as any;

    const dispatchSpy = vi.spyOn(window, 'dispatchEvent');

    render(
      <RegisterView
        onRegistered={onRegistered}
        onCancel={onCancel}
      />,
    );

    // Fill verify email and code
    fireEvent.change(screen.getByPlaceholderText('Verify Email'), {
      target: { value: 'foo@example.com' },
    });
    fireEvent.change(screen.getByPlaceholderText('Code'), {
      target: { value: '123456' },
    });

    fireEvent.click(
      screen.getByRole('button', { name: /Verify & Continue/i }),
    );

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalled();
    });

    const [url, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain('/auth/register/verify-code');
    expect(options.body).toContain('foo@example.com');
    expect(options.body).toContain('123456');

    // Token is stored in localStorage
    expect(window.localStorage.getItem('token')).toBe('registered-jwt');
    expect(dispatchSpy).toHaveBeenCalled();

    // onRegistered receives the jwt
    expect(onRegistered).toHaveBeenCalledWith('registered-jwt');
  });

  it('Resend Code: calls corresponding endpoint with email', async () => {
    const onRegistered = vi.fn();
    const onCancel = vi.fn();

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ ok: true }),
    });
    global.fetch = fetchMock as any;

    render(
      <RegisterView
        onRegistered={onRegistered}
        onCancel={onCancel}
      />,
    );

    fireEvent.change(screen.getByPlaceholderText('Verify Email'), {
      target: { value: 'bar@example.com' },
    });

    fireEvent.click(
      screen.getByRole('button', { name: /Resend Code/i }),
    );

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalled();
    });

    const [url, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain('/auth/register/resend-code');
    expect(options.body).toContain('bar@example.com');
  });

  it('clicking Back to Login calls onCancel (unit test)', () => {
    const onRegistered = vi.fn();
    const onCancel = vi.fn();

    render(
      <RegisterView
        onRegistered={onRegistered}
        onCancel={onCancel}
      />,
    );

    fireEvent.click(
      screen.getByRole('button', { name: /Back to Login/i }),
    );

    expect(onCancel).toHaveBeenCalled();
  });
});