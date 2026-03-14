// components/tests/PracticeView.test.tsx
import {
  render,
  screen,
  fireEvent,
  waitFor,
} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import PracticeView from '../PracticeView';

// ---- 1. Mock child component: InputBar ----
// The questions in these tests go through the multiple-choice branch (derivedOptions).
// InputBar is only used for short-answer questions.
// We mock it here to avoid pulling in mathlive or other heavy dependencies.
vi.mock('../InputBar', () => ({
  __esModule: true,
  default: ({ onSendMessage, isLoading }: any) => (
    <button
      type="button"
      onClick={() =>
        onSendMessage({ type: 'text', content: 'short-answer-from-mock' })
      }
      disabled={isLoading}
    >
      mock-inputbar
    </button>
  ),
}));

describe('PracticeView', () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    vi.resetAllMocks();
    // Start with a clean browser storage state
    window.sessionStorage.clear();
    window.localStorage.clear();

    // jsdom does not provide a native alert implementation, so we stub it
    (window as any).alert = vi.fn();
  });

  afterEach(() => {
    global.fetch = originalFetch as any;
  });

  // =====================================================================
  // 1. Basic rendering: when there is no userYear and no cached practice,
  //    the year selection view should be shown (happy path)
  // =====================================================================
  it('renders year selection when no userYear and no cached practice (happy path)', () => {
    const addPoints = vi.fn();

    render(<PracticeView addPoints={addPoints} />);

    expect(
      screen.getByText(/Select Your Year/i),
    ).toBeInTheDocument();

    // Year buttons should also be visible
    expect(screen.getByText('Year 4')).toBeInTheDocument();
    expect(screen.getByText('Year 5')).toBeInTheDocument();
  });

  // =====================================================================
  // 2. Guest mode: clicking Standard Practice should show a login alert
  //    and must NOT call the backend (sad path)
  // =====================================================================
  it('as guest, clicking Standard Practice shows login alert and does not call backend (sad path)', async () => {
    const addPoints = vi.fn();

    // Ensure there is no token → isGuest = true
    window.localStorage.removeItem('token');

    const fetchSpy = vi.fn();
    global.fetch = fetchSpy as any;

    render(<PracticeView addPoints={addPoints} />);

    // 1) Select a year to trigger loadModules
    //    In guest mode, the component uses a Demo Module and does not hit the backend
    fireEvent.click(screen.getByText('Year 5'));

    // Demo Module should appear
    expect(
      await screen.findByText('Demo Module'),
    ).toBeInTheDocument();

    // 2) Clicking Standard Practice in guest mode should trigger alert but not fetch
    fireEvent.click(screen.getByText('Standard Practice'));

    expect(window.alert).toHaveBeenCalled();
    expect(window.alert).toHaveBeenCalledWith(
      expect.stringMatching(/Please login to practice/i),
    );

    // No backend calls should have been made
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(addPoints).not.toHaveBeenCalled();
  });

  // =====================================================================
  // 3. Logged-in user: load modules → generate worksheet → answer question
  //    → correct feedback → award points → results page (happy path)
  // =====================================================================
  it('for logged-in user, loads modules, generates worksheet, submits correct answer and shows results (happy path)', async () => {
    const addPoints = vi.fn();

    // Simulate a logged-in user
    window.localStorage.setItem('token', 'dummy-token');

    // Mock backend calls in order:
    // 1) GET /dashboard/modules
    // 2) POST /worksheet/generate
    // 3) POST /attempts
    // 4) POST /practice_history
    const fetchMock = vi
      .fn()
      // 1. Load modules list
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          ok: true,
          items: [
            { module_id: 1, module_name: 'Fractions' },
          ],
        }),
      } as any)
      // 2. Generate worksheet
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          ok: true,
          worksheet_id: 'ws-1',
          questions: [
            {
              id: 101,
              question_text: 'What is 1 + 1?',
              question_type: 'mcq',
              difficulty: 1,
              concept_code: 'NCY4',
              options: { A: '1', B: '2' },
              has_image: false,
              generate_diagram: 0,
            },
          ],
        }),
      } as any)
      // 3. Submit answer to /attempts
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          ok: true,
          correct: true,
          explanation: '1 + 1 = 2.',
          correct_answer: 'B',
          options: { A: '1', B: '2' },
        }),
      } as any)
      // 4. Save practice_history
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          ok: true,
        }),
      } as any);

    global.fetch = fetchMock as any;

    render(<PracticeView addPoints={addPoints} />);

    // Step 1: select Year 5, which triggers loadModules (first fetch)
    fireEvent.click(screen.getByText('Year 5'));

    // Wait for the module name to appear
    expect(
      await screen.findByText('Fractions'),
    ).toBeInTheDocument();

    // Step 2: click Standard Practice to generate a worksheet (second fetch)
    fireEvent.click(screen.getByText('Standard Practice'));

    // Question stem should appear
    expect(
      await screen.findByText('What is 1 + 1?'),
    ).toBeInTheDocument();

    // Step 3: select option B (the correct answer)
    fireEvent.click(screen.getByText(/B\)/));

    // Click "Check Answer" to trigger /attempts (third fetch)
    fireEvent.click(screen.getByText('Check Answer'));

    // "Correct" feedback should appear
    expect(
      await screen.findByText(/Correct! 🎉/),
    ).toBeInTheDocument();

    // Because correct = true, 10 points should be awarded
    await waitFor(() => {
      expect(addPoints).toHaveBeenCalledWith(10);
    });

    // Step 4: with only one question, the button label should change to "Check Result 📊"
    const checkResultBtn = screen.getByText(/Check Result/i);
    fireEvent.click(checkResultBtn);

    // Results page should appear, and practice_history should be saved (fourth fetch)
    expect(
      await screen.findByText(/Worksheet Results/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Your Score/i),
    ).toBeInTheDocument();

    // Verify that exactly 4 backend calls were made
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(4);
    });
  });
});