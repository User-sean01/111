import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

import SyllabusSettingsView from '../SyllabusSettingsView';
import SyllabusOverview from '../SyllabusOverview';

describe('Syllabus settings + overview integration', () => {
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

    Object.defineProperty(window, 'localStorage', {
      value: storageMock,
      configurable: true,
    });
    Object.defineProperty(globalThis, 'localStorage', {
      value: storageMock,
      configurable: true,
    });
  });

  afterEach(() => {
    global.fetch = originalFetch as any;
    Object.defineProperty(window, 'localStorage', {
      value: originalLocalStorage,
      configurable: true,
    });
    Object.defineProperty(globalThis, 'localStorage', {
      value: originalLocalStorage,
      configurable: true,
    });
  });

  it('shows login prompts without token', () => {
    render(<SyllabusSettingsView />);
    expect(screen.getByText('Please login to configure syllabus settings.')).toBeInTheDocument();

    render(<SyllabusOverview />);
    expect(screen.getByText('Please login to view syllabus overview.')).toBeInTheDocument();
  });


  it('shows overview error text when stream-tree request is unauthorized', async () => {
    window.localStorage.setItem('token', 'jwt');

    global.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/syllabus/stream-tree')) {
        return {
          ok: false,
          json: async () => ({ ok: false, detail: 'unauthorized' }),
        } as Response;
      }
      throw new Error(`Unexpected URL: ${url}`);
    }) as any;

    render(<SyllabusOverview />);
    expect(await screen.findByText('unauthorized')).toBeInTheDocument();
  });

  it('renders N/A content point fallback for empty subtopic content', async () => {
    window.localStorage.setItem('token', 'jwt');

    global.fetch = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/syllabus/stream-tree')) {
        return {
          ok: true,
          json: async () => ({
            ok: true,
            context: { display_label: 'Stage 4 (Year 7-8) — Mathematics' },
            topics: [
              {
                id: 99,
                name: 'Topic NA',
                mastery: 0,
                subtopics: [
                  { id: 199, name: 'Subtopic NA', mastery: 0, content_points: [], subsubtopics: [] },
                ],
              },
            ],
          }),
        } as Response;
      }
      throw new Error(`Unexpected URL: ${url}`);
    }) as any;

    render(<SyllabusOverview />);
    fireEvent.click(await screen.findByLabelText('topic:99'));
    fireEvent.click(await screen.findByLabelText('subtopic:199'));

    expect(await screen.findByText('N/A')).toBeInTheDocument();
  });
  it('saving settings dispatches syllabus-settings-updated and overview reloads immediately', async () => {
    window.localStorage.setItem('token', 'jwt');

    let treeVersion = 'old';
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes('/syllabus/stream-tree')) {
        const topicName = treeVersion === 'old' ? 'Old Topic' : 'New Topic';
        return {
          ok: true,
          json: async () => ({
            ok: true,
            context: { display_label: 'Stage 4 (Year 7-8) — Mathematics' },
            topics: [{ id: 1, name: topicName, mastery: 0.1, subtopics: [] }],
          }),
        } as Response;
      }

      if (url.includes('/syllabus/settings') && init?.method === 'PUT') {
        treeVersion = 'new';
        return {
          ok: true,
          json: async () => ({ ok: true, settings: { curriculum_id: 1, year_level_id: -4001, stream_id: 1001 } }),
        } as Response;
      }

      if (url.includes('/syllabus/settings')) {
        return {
          ok: true,
          json: async () => ({
            ok: true,
            has_saved: true,
            settings: { curriculum_id: 1, year_level_id: -4001, stream_id: 1001, source: 'saved' },
          }),
        } as Response;
      }

      if (url.includes('/syllabus/options?curriculum_id=1&year_level_id=-4001')) {
        return { ok: true, json: async () => ({ ok: true, streams: [{ id: 1001, name: 'Mathematics' }] }) } as Response;
      }
      if (url.includes('/syllabus/options?curriculum_id=1')) {
        return { ok: true, json: async () => ({ ok: true, year_levels: [{ id: -4001, name: 'Stage 4 (Year 7-8)' }] }) } as Response;
      }
      if (url.includes('/syllabus/options')) {
        return { ok: true, json: async () => ({ ok: true, curricula: [{ id: 1, code: 'NSW', name: 'New South Wales' }] }) } as Response;
      }

      throw new Error(`Unexpected URL: ${url}`);
    });

    global.fetch = fetchMock as any;
    const dispatchSpy = vi.spyOn(window, 'dispatchEvent');

    render(
      <>
        <SyllabusSettingsView />
        <SyllabusOverview />
      </>
    );

    expect(await screen.findByText('Old Topic')).toBeInTheDocument();

    fireEvent.click(await screen.findByRole('button', { name: 'Save Syllabus Settings' }));

    await waitFor(() => expect(screen.getByText('New Topic')).toBeInTheDocument());

    expect(dispatchSpy).toHaveBeenCalledWith(expect.objectContaining({ type: 'syllabus-settings-updated' }));
  });
});