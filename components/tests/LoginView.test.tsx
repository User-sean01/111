
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

import LoginView from '../LoginView';

// Simple mock for the icon component to avoid pulling in real SVG logic
vi.mock('../Icons', () => ({
  __esModule: true,
  BookOpenIcon: (props: any) => <span data-testid="book-icon" {...props} />,
}));

describe('LoginView', () => {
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
    const onLogin = vi.fn();
    render(<LoginView onLogin={onLogin} />);

    expect(screen.getByText('AI Maths Tutor')).toBeInTheDocument();
    expect(
      screen.getByText(/Only verified emails can login/i),
    ).toBeInTheDocument();
    expect(screen.getByTestId('book-icon')).toBeInTheDocument();
  });

  it('successful login: calls backend, stores token, and triggers onLogin (integration happy path)', async () => {
    const onLogin = vi.fn();

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ ok: true, jwt: 'dummy-jwt' }),
    });
    global.fetch = fetchMock as any;

    // Spy on dispatchEvent (we just check that it is called)
    const dispatchSpy = vi.spyOn(window, 'dispatchEvent');

    render(<LoginView onLogin={onLogin} />);

    // Fill in email and password
    fireEvent.change(screen.getByPlaceholderText('Email Address'), {
      target: { value: 'foo@example.com' },
    });
    fireEvent.change(screen.getByPlaceholderText('Password'), {
      target: { value: 'secret' },
    });

    fireEvent.click(screen.getByRole('button', { name: /login/i }));

    // Wait for fetch to be called
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(1);
    });

    // Validate request payload
    const [url, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain('/auth/login');
    expect(options.method).toBe('POST');
    expect(options.headers).toMatchObject({
      'Content-Type': 'application/json',
    });
    expect(options.body).toContain('foo@example.com');
    expect(options.body).toContain('secret');

    // Token should be written to localStorage
    expect(window.localStorage.getItem('token')).toBe('dummy-jwt');

    // storage / auth-token-updated event (or similar) should be dispatched
    expect(dispatchSpy).toHaveBeenCalled();

    // onLogin callback should be invoked
    expect(onLogin).toHaveBeenCalled();
  });

  it('shows backend error message when login fails (sad path)', async () => {
    const onLogin = vi.fn();

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true, // the frontend checks data.ok instead
      json: async () => ({ ok: false, detail: 'Invalid credentials' }),
    });
    global.fetch = fetchMock as any;

    render(<LoginView onLogin={onLogin} />);

    fireEvent.change(screen.getByPlaceholderText('Email Address'), {
      target: { value: 'bad@example.com' },
    });
    fireEvent.change(screen.getByPlaceholderText('Password'), {
      target: { value: 'wrong' },
    });

    fireEvent.click(screen.getByRole('button', { name: /login/i }));

    expect(
      await screen.findByText('Invalid credentials'),
    ).toBeInTheDocument();

    // onLogin should NOT be called on failure
    expect(onLogin).not.toHaveBeenCalled();
  });

  it('shows a generic error message when network request fails (without hard-coding exact copy)', async () => {
    const onLogin = vi.fn();

    // Simulate a common network error
    const fetchMock = vi.fn().mockRejectedValue(new Error('Failed to fetch'));
    global.fetch = fetchMock as any;

    render(<LoginView onLogin={onLogin} />);

    fireEvent.change(screen.getByPlaceholderText('Email Address'), {
      target: { value: 'foo@example.com' },
    });
    fireEvent.change(screen.getByPlaceholderText('Password'), {
      target: { value: 'secret' },
    });

    fireEvent.click(screen.getByRole('button', { name: /login/i }));

    // Use a fuzzy matcher: any text containing error / failed / network / fetch is acceptable
    const errorNode = await screen.findByText((content) =>
      /error|failed|network|fetch/i.test(content),
    );

    expect(errorNode).toBeInTheDocument();
    expect(onLogin).not.toHaveBeenCalled();
  });

  it('calls onGoRegister when Register button is clicked (unit test)', () => {
    const onLogin = vi.fn();
    const onGoRegister = vi.fn();

    render(<LoginView onLogin={onLogin} onGoRegister={onGoRegister} />);

    fireEvent.click(
      screen.getByRole('button', {
        name: /Don't have an account\? Register/i,
      }),
    );

    expect(onGoRegister).toHaveBeenCalled();
  });
});