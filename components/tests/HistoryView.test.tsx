// components/tests/HistoryView.test.tsx
import React from 'react';
import {
  render,
  screen,
  fireEvent,
  waitFor,
  within,
} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

import HistoryView from '../HistoryView';

// ---- Mock dependencies: Icons / MarkdownRenderer / ImagePreview ----
vi.mock('../Icons', () => ({
  __esModule: true,
  ChevronDownIcon: (props: any) => <span data-testid="chevron" {...props} />,
  SparklesIcon: (props: any) => <span data-testid="sparkles" {...props} />,
  UserCircleIcon: (props: any) => <span data-testid="user-icon" {...props} />,
  TrashIcon: (props: any) => <span data-testid="trash-icon" {...props} />,
}));

vi.mock('../MarkdownRenderer', () => ({
  __esModule: true,
  default: ({ children }: { children: React.ReactNode }) => (
    <span data-testid="markdown">{children}</span>
  ),
}));

vi.mock('../ImagePreview', () => ({
  __esModule: true,
  default: (props: any) => (
    <div data-testid="image-preview">{props.className || 'image'}</div>
  ),
}));

describe('HistoryView', () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
    window.localStorage.setItem('token', 'test-token');
  });

  afterEach(() => {
    global.fetch = originalFetch as any;
  });

  /**
   * Helper: mock both /chat/history and /practice_history list endpoints
   * so they return empty lists.
   */
  function mockEmptyLists() {
    const fetchMock = vi.fn(async (url: string, _options?: RequestInit) => {
      if (url.includes('/chat/history') && !/\/chat\/history\/\d+$/.test(url)) {
        // /chat/history list
        return {
          status: 200,
          ok: true,
          json: async () => ({ items: [] }),
        } as Response;
      }
      if (
        url.includes('/practice_history') &&
        !/\/practice_history\/\d+$/.test(url)
      ) {
        // /practice_history list
        return {
          status: 200,
          ok: true,
          json: async () => ({ items: [] }),
        } as Response;
      }
      return {
        status: 404,
        ok: false,
        json: async () => ({}),
      } as Response;
    });
    global.fetch = fetchMock as any;
    return fetchMock;
  }

  it('shows empty state when both chat & practice history lists are empty (list loading + UI state)', async () => {
    mockEmptyLists();

    render(<HistoryView isActive />);

    // Chat tab is selected by default
    expect(await screen.findByText(/No chat history/i)).toBeInTheDocument();

    // Switch to Practice tab
    fireEvent.click(screen.getByRole('button', { name: /Practice History/i }));
    expect(
      await screen.findByText(/No practice history/i),
    ).toBeInTheDocument();
  });

  it('renders chat history list and can preview a conversation (integration: /chat/history & /chat/history/:id)', async () => {
    const fetchMock = vi.fn(async (url: string, options?: RequestInit) => {
      const method = ((options?.method as string) || 'GET').toUpperCase();

      // List endpoint
      if (url.endsWith('/chat/history') && method === 'GET') {
        return {
          status: 200,
          ok: true,
          json: async () => ({
            items: [
              {
                history_id: 1,
                title: 'Chat',
                updated_at: '2025-01-01T00:00:00Z',
              },
            ],
          }),
        } as Response;
      }

      // Preview endpoint (used both for inline preview and modal)
      if (/\/chat\/history\/1$/.test(url) && method === 'GET') {
        return {
          status: 200,
          ok: true,
          json: async () => ({
            history_id: 1,
            title: 'Chat',
            messages: [
              {
                role: 'user',
                type: 'text',
                content: 'What is 2 + 3?',
              },
              {
                role: 'assistant',
                type: 'text',
                content: '2 + 3 = 5.',
              },
            ],
          }),
        } as Response;
      }

      if (url.includes('/practice_history') && method === 'GET') {
        // practice list stays empty in this scenario
        return {
          status: 200,
          ok: true,
          json: async () => ({ items: [] }),
        } as Response;
      }

      return {
        status: 404,
        ok: false,
        json: async () => ({}),
      } as Response;
    });

    global.fetch = fetchMock as any;

    render(<HistoryView isActive />);

    // Wait for the first preview item to show (derived from first user message)
    const previewText = await screen.findByText('What is 2 + 3?');
    expect(previewText).toBeInTheDocument();

    // That row should contain a Preview button
    const row = previewText.closest('li') ?? previewText.closest('div');
    expect(row).not.toBeNull();

    const previewButton = within(row as HTMLElement).getByRole('button', {
      name: /Preview/i,
    });
    fireEvent.click(previewButton);

    // Conversation preview modal should appear
    expect(
      await screen.findByText(/Conversation for:/i),
    ).toBeInTheDocument();

    // Use getAllByText to avoid errors when multiple nodes contain the same text
    const questionNodes = screen.getAllByText('What is 2 + 3?');
    expect(questionNodes.length).toBeGreaterThan(0);

    const answerNodes = screen.getAllByText('2 + 3 = 5.');
    expect(answerNodes.length).toBeGreaterThan(0);
  });

  it('deletes a chat history item after confirmation and calls DELETE endpoint (integration)', async () => {
    const fetchMock = vi.fn(async (url: string, options?: RequestInit) => {
      const method = ((options?.method as string) || 'GET').toUpperCase();

      // Chat history list
      if (url.endsWith('/chat/history') && method === 'GET') {
        return {
          status: 200,
          ok: true,
          json: async () => ({
            items: [
              {
                history_id: 1,
                title: 'Chat',
                updated_at: '2025-01-01T00:00:00Z',
              },
            ],
          }),
        } as Response;
      }

      // Single history preview (used to derive title/first user message)
      if (/\/chat\/history\/1$/.test(url) && method === 'GET') {
        return {
          status: 200,
          ok: true,
          json: async () => ({
            history_id: 1,
            title: 'Chat',
            messages: [
              { role: 'user', type: 'text', content: 'What is 2 + 3?' },
            ],
          }),
        } as Response;
      }

      // Delete history
      if (/\/chat\/history\/1$/.test(url) && method === 'DELETE') {
        return {
          status: 204,
          ok: true,
          json: async () => ({}),
        } as Response;
      }

      if (url.includes('/practice_history') && method === 'GET') {
        return {
          status: 200,
          ok: true,
          json: async () => ({ items: [] }),
        } as Response;
      }

      return {
        status: 404,
        ok: false,
        json: async () => ({}),
      } as Response;
    });
    global.fetch = fetchMock as any;

    render(<HistoryView isActive />);

    // Do not rely on specific text; use the Delete button for interaction
    const deleteButtons = await screen.findAllByTitle('Delete');
    expect(deleteButtons.length).toBeGreaterThan(0);

    // Click Delete on the first record
    fireEvent.click(deleteButtons[0]);

    // Confirmation modal should appear
    expect(
      await screen.findByText(/Confirm Deletion/i),
    ).toBeInTheDocument();

    // Click the "Delete" button inside the confirmation dialog
    const confirmButton = screen.getByRole('button', { name: /^Delete$/i });
    fireEvent.click(confirmButton);

    // After deletion, there should be no Delete buttons left (item removed)
    await waitFor(() => {
      expect(screen.queryByTitle('Delete')).not.toBeInTheDocument();
    });

    // Ensure at least one DELETE /chat/history/1 call was made
    const hasDeleteCall = fetchMock.mock.calls.some(
      ([url, options]) =>
        typeof url === 'string' &&
        url.endsWith('/chat/history/1') &&
        options &&
        ((options as RequestInit).method || 'GET').toUpperCase() === 'DELETE',
    );
    expect(hasDeleteCall).toBe(true);
  });

  it('renders Practice History list and can preview worksheet results (integration: /practice_history & /practice_history/:id)', async () => {
    const fetchMock = vi.fn(async (url: string, options?: RequestInit) => {
      const method = ((options?.method as string) || 'GET').toUpperCase();

      if (url.endsWith('/chat/history') && method === 'GET') {
        // Chat list is empty in this scenario
        return {
          status: 200,
          ok: true,
          json: async () => ({ items: [] }),
        } as Response;
      }

      // Practice history list
      if (
        url.includes('/practice_history') &&
        !/\/practice_history\/\d+$/.test(url) &&
        method === 'GET'
      ) {
        return {
          status: 200,
          ok: true,
          json: async () => ({
            items: [
              {
                id: 10,
                module_name: 'Number',
                year: 5,
                score_percentage: 80,
                correct_count: 4,
                total_count: 5,
                created_at: '2025-01-02T12:00:00Z',
              },
            ],
          }),
        } as Response;
      }

      // Practice history detail
      if (/\/practice_history\/10$/.test(url) && method === 'GET') {
        return {
          status: 200,
          ok: true,
          json: async () => ({
            ok: true,
            item: {
              id: 10,
              module_name: 'Number',
              year: 5,
              score_percentage: 80,
              correct_count: 4,
              total_count: 5,
              created_at: '2025-01-02T12:00:00Z',
              items: [
                {
                  question_id: 1,
                  question_text: '2 + 3 = ?',
                  question_type: 'mcq',
                  options: { A: '5', B: '4' },
                  user_answer: 'A',
                  correct_answer: 'A',
                  is_correct: true,
                  difficulty: 1,
                  concept_code: 'NCY5',
                  explanation: '2 plus 3 equals 5.',
                },
              ],
            },
          }),
        } as Response;
      }

      return {
        status: 404,
        ok: false,
        json: async () => ({}),
      } as Response;
    });
    global.fetch = fetchMock as any;

    render(<HistoryView isActive />);

    // Switch to Practice tab
    fireEvent.click(screen.getByRole('button', { name: /Practice History/i }));

    // Row text that includes module + score
    const rowText = await screen.findByText(/Number .*80%/i);
    const row = rowText.closest('li') ?? rowText.closest('div');
    expect(row).not.toBeNull();

    const previewBtn = within(row as HTMLElement).getByRole('button', {
      name: /Preview/i,
    });
    fireEvent.click(previewBtn);

    // Worksheet Results modal
    expect(
      await screen.findByText(/Worksheet Results/i),
    ).toBeInTheDocument();
    expect(screen.getByText('2 + 3 = ?')).toBeInTheDocument();
    expect(screen.getByText(/Question 1/i)).toBeInTheDocument();
    expect(screen.getByText(/4 out of 5 correct/i)).toBeInTheDocument();
  });
});