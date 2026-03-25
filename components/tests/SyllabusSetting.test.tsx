import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

import SyllabusSettingsView from '../SyllabusSettingsView';

describe('SyllabusSettingsView', () => {
  const originalFetch = global.fetch;
  const originalLocalStorage = window.localStorage;

  beforeEach(() => {
    vi.resetAllMocks();

    const store: Record<string, string> = {};
    const storageMock: Storage = {
      get length() {
        return Object.keys(store).length;
      },
      clear: () => {
        for (const key of Object.keys(store)) delete store[key];
      },
      getItem: (key: string) => (key in store ? store[key] : null),
      key: (index: number) => Object.keys(store)[index] ?? null,
      removeItem: (key: string) => {
        delete store[key];
      },
      setItem: (key: string, value: string) => {
        store[key] = String(value);
      },
    };

    Object.defineProperty(window, 'localStorage', { value: storageMock, configurable: true });
    Object.defineProperty(globalThis, 'localStorage', { value: storageMock, configurable: true });
  });

  afterEach(() => {
    global.fetch = originalFetch as any;
    Object.defineProperty(window, 'localStorage', { value: originalLocalStorage, configurable: true });
    Object.defineProperty(globalThis, 'localStorage', { value: originalLocalStorage, configurable: true });
  });

  it('shows login message when token is absent', () => {
    render(<SyllabusSettingsView />);
    expect(screen.getByText('Please login to configure syllabus settings.')).toBeInTheDocument();
  });

  it('loads saved settings and pre-populates curriculum/year/stream selectors', async () => {
    window.localStorage.setItem('token', 'jwt');

    global.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/syllabus/settings')) {
        return {
          ok: true,
          json: async () => ({ ok: true, has_saved: true, settings: { curriculum_id: 1, year_level_id: -4001, stream_id: 1001, source: 'saved' } }),
        } as Response;
      }
      if (url.endsWith('/syllabus/options')) {
        return { ok: true, json: async () => ({ ok: true, curricula: [{ id: 1, name: 'New South Wales', code: 'NSW' }] }) } as Response;
      }
      if (url.includes('/syllabus/options?curriculum_id=1&year_level_id=-4001')) {
        return { ok: true, json: async () => ({ ok: true, streams: [{ id: 1001, name: 'Mathematics' }] }) } as Response;
      }
      if (url.includes('/syllabus/options?curriculum_id=1')) {
        return { ok: true, json: async () => ({ ok: true, year_levels: [{ id: -4001, name: 'Stage 4 (Year 7-8)' }] }) } as Response;
      }
      throw new Error(`Unexpected URL: ${url}`);
    }) as any;

    render(<SyllabusSettingsView />);

    await screen.findByText('Syllabus Settings');

    const [curriculumSelect, yearSelect, streamSelect] = screen.getAllByRole('combobox') as HTMLSelectElement[];
    expect(curriculumSelect.value).toBe('1');
    expect(yearSelect.value).toBe('-4001');
    expect(streamSelect.value).toBe('1001');
  });


  it('loads year levels when curriculum selection changes', async () => {
    window.localStorage.setItem('token', 'jwt');

    global.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/syllabus/settings')) {
        return { ok: true, json: async () => ({ ok: true, has_saved: false, settings: null }) } as Response;
      }
      if (url.endsWith('/syllabus/options')) {
        return {
          ok: true,
          json: async () => ({ ok: true, curricula: [{ id: 1, name: 'New South Wales', code: 'NSW' }] }),
        } as Response;
      }
      if (url.includes('/syllabus/options?curriculum_id=1')) {
        return {
          ok: true,
          json: async () => ({ ok: true, year_levels: [{ id: -4001, name: 'Stage 4 (Year 7-8)' }] }),
        } as Response;
      }
      throw new Error(`Unexpected URL: ${url}`);
    }) as any;

    render(<SyllabusSettingsView />);

    const [curriculumSelect] = await screen.findAllByRole('combobox');
    fireEvent.change(curriculumSelect, { target: { value: '1' } });

    expect(await screen.findByRole('option', { name: 'Stage 4 (Year 7-8)' })).toBeInTheDocument();
  });

  it('loads stream options after selecting stage/year level', async () => {
    window.localStorage.setItem('token', 'jwt');

    global.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/syllabus/settings')) {
        return { ok: true, json: async () => ({ ok: true, has_saved: false, settings: null }) } as Response;
      }
      if (url.endsWith('/syllabus/options')) {
        return {
          ok: true,
          json: async () => ({ ok: true, curricula: [{ id: 1, name: 'New South Wales', code: 'NSW' }] }),
        } as Response;
      }
      if (url.includes('/syllabus/options?curriculum_id=1&year_level_id=-4001')) {
        return { ok: true, json: async () => ({ ok: true, streams: [{ id: 1001, name: 'Mathematics' }] }) } as Response;
      }
      if (url.includes('/syllabus/options?curriculum_id=1')) {
        return {
          ok: true,
          json: async () => ({ ok: true, year_levels: [{ id: -4001, name: 'Stage 4 (Year 7-8)' }] }),
        } as Response;
      }
      throw new Error(`Unexpected URL: ${url}`);
    }) as any;

    render(<SyllabusSettingsView />);
    let [curriculumSelect, yearSelect] = await screen.findAllByRole('combobox');

    fireEvent.change(curriculumSelect, { target: { value: '1' } });
    await screen.findByRole('option', { name: 'Stage 4 (Year 7-8)' });

    [curriculumSelect, yearSelect] = screen.getAllByRole('combobox') as HTMLSelectElement[];
    fireEvent.change(yearSelect, { target: { value: '-4001' } });

    expect(await screen.findByRole('option', { name: 'Mathematics' })).toBeInTheDocument();
  });

  it('shows backend error text when save fails', async () => {
    window.localStorage.setItem('token', 'jwt');

    global.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes('/syllabus/settings') && init?.method === 'PUT') {
        return {
          ok: false,
          json: async () => ({ ok: false, detail: 'stream does not belong to year_level' }),
        } as Response;
      }
      if (url.includes('/syllabus/settings')) {
        return {
          ok: true,
          json: async () => ({ ok: true, has_saved: true, settings: { curriculum_id: 1, year_level_id: -4001, stream_id: 1001, source: 'saved' } }),
        } as Response;
      }
      if (url.includes('/syllabus/options?curriculum_id=1&year_level_id=-4001')) {
        return { ok: true, json: async () => ({ ok: true, streams: [{ id: 1001, name: 'Mathematics' }] }) } as Response;
      }
      if (url.includes('/syllabus/options?curriculum_id=1')) {
        return { ok: true, json: async () => ({ ok: true, year_levels: [{ id: -4001, name: 'Stage 4 (Year 7-8)' }] }) } as Response;
      }
      if (url.endsWith('/syllabus/options')) {
        return { ok: true, json: async () => ({ ok: true, curricula: [{ id: 1, name: 'New South Wales', code: 'NSW' }] }) } as Response;
      }
      throw new Error(`Unexpected URL: ${url}`);
    }) as any;

    render(<SyllabusSettingsView />);
    fireEvent.click(await screen.findByRole('button', { name: 'Save Syllabus Settings' }));

    expect(await screen.findByText('stream does not belong to year_level')).toBeInTheDocument();
  });
  it('saves settings and dispatches syllabus-settings-updated event', async () => {
    window.localStorage.setItem('token', 'jwt');
    const dispatchSpy = vi.spyOn(window, 'dispatchEvent');

    global.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes('/syllabus/settings') && init?.method === 'PUT') {
        return { ok: true, json: async () => ({ ok: true }) } as Response;
      }
      if (url.includes('/syllabus/settings')) {
        return {
          ok: true,
          json: async () => ({ ok: true, has_saved: true, settings: { curriculum_id: 1, year_level_id: -4001, stream_id: 1001, source: 'saved' } }),
        } as Response;
      }
      if (url.includes('/syllabus/options?curriculum_id=1&year_level_id=-4001')) {
        return { ok: true, json: async () => ({ ok: true, streams: [{ id: 1001, name: 'Mathematics' }] }) } as Response;
      }
      if (url.includes('/syllabus/options?curriculum_id=1')) {
        return { ok: true, json: async () => ({ ok: true, year_levels: [{ id: -4001, name: 'Stage 4 (Year 7-8)' }] }) } as Response;
      }
      if (url.endsWith('/syllabus/options')) {
        return { ok: true, json: async () => ({ ok: true, curricula: [{ id: 1, name: 'New South Wales', code: 'NSW' }] }) } as Response;
      }
      throw new Error(`Unexpected URL: ${url}`);
    }) as any;

    render(<SyllabusSettingsView />);

    fireEvent.click(await screen.findByRole('button', { name: 'Save Syllabus Settings' }));

    await waitFor(() => {
      expect(dispatchSpy).toHaveBeenCalledWith(expect.objectContaining({ type: 'syllabus-settings-updated' }));
    });
  });
});