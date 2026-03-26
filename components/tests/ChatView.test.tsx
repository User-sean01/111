import React from 'react';
import {
  render,
  screen,
  waitFor,
} from '@testing-library/react';
import { fireEvent } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { describe, it, expect, vi, beforeAll, beforeEach, afterEach } from 'vitest';
import ChatView from '../ChatView';

// Mock InputBar so we can trigger onSendMessage without dealing with real UI
vi.mock('../InputBar', () => ({
  __esModule: true,
  default: ({ onSendMessage, isLoading }: any) => (
    <button
      type="button"
      onClick={() => onSendMessage({ type: 'text', content: '2 + 2 = 4' })}
      disabled={isLoading}
    >
      mock-send
    </button>
  ),
}));

// Simple stub for image preview
vi.mock('../ImagePreview', () => ({
  __esModule: true,
  default: () => <div data-testid="image-preview" />,
}));

// Render markdown content as plain span for testing
vi.mock('../MarkdownRenderer', () => ({
  __esModule: true,
  default: ({ children }: { children: React.ReactNode }) => (
    <span>{children}</span>
  ),
}));

// Replace icons with simple spans for easier querying
vi.mock('../Icons', () => ({
  __esModule: true,
  SparklesIcon: () => <span data-testid="sparkles-icon" />,
  UserCircleIcon: () => <span data-testid="user-icon" />,
}));

// Avoid errors when the component calls scrollIntoView in jsdom
beforeAll(() => {
  (window.HTMLElement.prototype as any).scrollIntoView = vi.fn();
});

describe('ChatView', () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    vi.resetAllMocks();
    window.sessionStorage.clear();
    window.localStorage.clear();
  });

  afterEach(() => {
    global.fetch = originalFetch as any;
  });

  // =====================================================================
  // Unit tests: basic rendering & guest mode (no backend dependency)
  // =====================================================================

  it('renders initial greeting when no cached chat exists (happy path)', () => {
    const addPoints = vi.fn();
    render(<ChatView addPoints={addPoints} />);

    expect(
      screen.getByText(/Hi there! I'm Sparky, your AI math tutor/i),
    ).toBeInTheDocument();
  });

  it('in guest mode, sending a message shows user text and demo reply without calling backend', async () => {
    const addPoints = vi.fn();
    window.localStorage.removeItem('token');

    const fetchSpy = vi.fn();
    global.fetch = fetchSpy as any;

    render(<ChatView addPoints={addPoints} />);

    // Click mocked InputBar button, which calls onSendMessage with "2 + 2 = 4"
    fireEvent.click(screen.getByText('mock-send'));

    // User message appears
    expect(screen.getByText('2 + 2 = 4')).toBeInTheDocument();

    // Demo reply should be rendered (make sure ChatView uses exactly this text)
    expect(
      await screen.findByText(
        /\[Demo] This is a demo reply. Please log in to unlock full conversations and history\./,
      ),
    ).toBeInTheDocument();

    // Guest mode should not hit backend or award points
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(addPoints).not.toHaveBeenCalled();
  });

  // =====================================================================
  // Integration tests (with mocked fetch):
  // logged-in user sends message, success & failure flows
  // =====================================================================

  it('for logged-in user, sends message to backend and renders AI reply, also awards points when reply contains "correct" (happy path)', async () => {
    const addPoints = vi.fn();

    window.localStorage.setItem('token', 'dummy-token');
    window.sessionStorage.setItem('chat_history_id', '123');

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        ok: true,
        reply: 'That is correct, well done!',
      }),
    });
    global.fetch = fetchMock as any;

    render(<ChatView addPoints={addPoints} />);

    fireEvent.click(screen.getByText('mock-send'));

    expect(
      await screen.findByText(/That is correct, well done!/),
    ).toBeInTheDocument();

    expect(fetchMock).toHaveBeenCalled();

    await waitFor(() => {
      expect(addPoints).toHaveBeenCalledWith(10);
    });
  });

  it('shows friendly error message when backend call fails (sad path)', async () => {
    const addPoints = vi.fn();

    window.localStorage.setItem('token', 'dummy-token');
    window.sessionStorage.setItem('chat_history_id', '123');

    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 500,
      json: async () => ({
        ok: false,
        error: 'Internal server error',
      }),
    });
    global.fetch = fetchMock as any;

    render(<ChatView addPoints={addPoints} />);

    fireEvent.click(screen.getByText('mock-send'));

    expect(
      await screen.findByText(/Oops! Something went wrong. Please try again./i),
    ).toBeInTheDocument();

    expect(addPoints).not.toHaveBeenCalled();
  });

  // =====================================================================
  // Integration tests: initialProblem pre-fills a problem into ChatView
  // (with basic business logic)
  // =====================================================================

  it('when initialProblem is provided, it pre-fills a formatted problem into the chat (happy path)', async () => {
    const addPoints = vi.fn();
    const onProblemConsumed = vi.fn();

    // Guest mode is enough for this scenario
    window.localStorage.removeItem('token');

    const initialProblem: any = {
      question_id: 1,
      question_text: 'What is 1 + 1?',
      correct_answer: '2',
      options: { A: '1', B: '2' },
      has_image: false,
    };

    render(
      <ChatView
        addPoints={addPoints}
        initialProblem={initialProblem}
        onProblemConsumed={onProblemConsumed}
      />,
    );

    expect(
      await screen.findByText(/Let's discuss the following problem:/i),
    ).toBeInTheDocument();

    expect(onProblemConsumed).toHaveBeenCalled();
  });
});