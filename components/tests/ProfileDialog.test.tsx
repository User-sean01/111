// components/tests/ProfileDialog.test.tsx
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

import ProfileDialog from '../ProfileDialog';

const API_BASE = (import.meta as any).env?.VITE_API_BASE || '/api';

describe('ProfileDialog', () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
    window.localStorage.setItem('token', 'test-token');
  });

  afterEach(() => {
    global.fetch = originalFetch as any;
  });

  it('loads profile on mount and populates the form fields (GET /profile integration)', async () => {
    const fetchMock = vi.fn(async (url: string, options?: RequestInit) => {
      if (
        url === `${API_BASE}/profile` &&
        (!options || !options.method || options.method === 'GET')
      ) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            ok: true,
            profile: {
              username: 'Alice',
              email: 'alice@example.com',
              age: 11,
              grade_level: 5,
              school: 'Sunny Primary',
            },
          }),
        } as Response;
      }
      return {
        ok: false,
        status: 404,
        json: async () => ({}),
      } as Response;
    });

    global.fetch = fetchMock as any;

    render(<ProfileDialog onClose={() => {}} />);

    // Wait for useEffect to load profile and populate inputs
    expect(await screen.findByDisplayValue('Alice')).toBeInTheDocument();
    expect(screen.getByDisplayValue('alice@example.com')).toBeInTheDocument();
    expect(screen.getByDisplayValue('11')).toBeInTheDocument();
    expect(screen.getByDisplayValue('5')).toBeInTheDocument();
    expect(screen.getByDisplayValue('Sunny Primary')).toBeInTheDocument();

    // Verify Authorization header is sent
    const call = fetchMock.mock.calls.find(
      ([url]) => url === `${API_BASE}/profile`,
    );
    expect(call).toBeTruthy();
    const [, options] = call as [string, RequestInit];
    expect(options.headers).toMatchObject({
      Authorization: 'Bearer test-token',
    });
  });

  it('on Save, calls PUT /profile and triggers onSaved and onClose (integration)', async () => {
    const fetchMock = vi.fn(async (url: string, options?: RequestInit) => {
      // First GET /profile
      if (
        url === `${API_BASE}/profile` &&
        (!options || !options.method || options.method === 'GET')
      ) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            ok: true,
            profile: {
              username: 'OldName',
              email: 'old@example.com',
              age: 10,
              grade_level: 4,
              school: 'Old School',
            },
          }),
        } as Response;
      }

      // Save via PUT /profile
      if (
        url === `${API_BASE}/profile` &&
        options &&
        options.method === 'PUT'
      ) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ ok: true }),
        } as Response;
      }

      return {
        ok: false,
        status: 404,
        json: async () => ({}),
      } as Response;
    });

    global.fetch = fetchMock as any;

    const onClose = vi.fn();
    const onSaved = vi.fn();

    render(<ProfileDialog onClose={onClose} onSaved={onSaved} />);

    // Wait for profile to load
    await screen.findByDisplayValue('OldName');

    // Change username and grade
    const nameInput = screen.getByPlaceholderText('Username') as HTMLInputElement;
    fireEvent.change(nameInput, { target: { value: 'NewName' } });

    const gradeInput = screen.getByPlaceholderText('Grade') as HTMLInputElement;
    fireEvent.change(gradeInput, { target: { value: '7' } });

    // Click Save
    const saveButton = screen.getByRole('button', { name: /Save/i });
    fireEvent.click(saveButton);

    await waitFor(() => {
      expect(onSaved).toHaveBeenCalled();
      expect(onClose).toHaveBeenCalled();
    });

    // Find the PUT call and verify the request body
    const putCall = fetchMock.mock.calls.find(
      ([url, options]) =>
        url === `${API_BASE}/profile` &&
        options &&
        (options as RequestInit).method === 'PUT',
    );
    expect(putCall).toBeTruthy();
    const [, putOptions] = putCall as [string, RequestInit];
    const body = JSON.parse(String(putOptions.body));

    expect(body).toMatchObject({
      username: 'NewName',
      grade_level: 7,
    });
  });

  it('shows error message when saving fails (unit: error handling)', async () => {
    const fetchMock = vi.fn(async (url: string, options?: RequestInit) => {
      // GET /profile returns an empty profile (not important for this test)
      if (
        url === `${API_BASE}/profile` &&
        (!options || !options.method || options.method === 'GET')
      ) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ ok: true, profile: {} }),
        } as Response;
      }

      // PUT /profile returns failure
      if (
        url === `${API_BASE}/profile` &&
        options &&
        options.method === 'PUT'
      ) {
        return {
          ok: false,
          status: 400,
          json: async () => ({ ok: false, detail: 'Oops backend error' }),
        } as Response;
      }

      return {
        ok: false,
        status: 404,
        json: async () => ({}),
      } as Response;
    });

    global.fetch = fetchMock as any;

    render(<ProfileDialog onClose={() => {}} />);

    // Wait for the form to render
    await screen.findByPlaceholderText('Username');

    // Fill a required field so we are sure the save is actually triggered
    fireEvent.change(screen.getByPlaceholderText('Username'), {
      target: { value: 'Bob' },
    });

    const saveButton = screen.getByRole('button', { name: /Save/i });
    fireEvent.click(saveButton);

    // The backend error message should be displayed
    expect(
      await screen.findByText('Oops backend error'),
    ).toBeInTheDocument();
  });
});