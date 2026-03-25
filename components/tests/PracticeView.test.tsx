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

// Test env helper, provide stable local/session storage APIs for Vitest/jsdom.
function createStorageMock(): Storage {
  const store: Record<string, string> = {};
  return {
    getItem: (key: string) => (key in store ? store[key] : null),
    setItem: (key: string, value: string) => {
      store[key] = String(value);
    },
    removeItem: (key: string) => {
      delete store[key];
    },
    clear: () => {
      Object.keys(store).forEach((key) => delete store[key]);
    },
    key: (index: number) => Object.keys(store)[index] ?? null,
    get length() {
      return Object.keys(store).length;
    },
  } as Storage;
}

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
  const originalCreateObjectURL = window.URL.createObjectURL;
  const originalRevokeObjectURL = window.URL.revokeObjectURL;

  beforeEach(() => {
    vi.resetAllMocks();
    Object.defineProperty(window, 'localStorage', {
      configurable: true,
      value: createStorageMock(),
    });
    Object.defineProperty(window, 'sessionStorage', {
      configurable: true,
      value: createStorageMock(),
    });
    // Start with a clean browser storage state
    window.sessionStorage.clear();
    window.localStorage.clear();

    // jsdom does not provide a native alert implementation, so we stub it
    (window as any).alert = vi.fn();
  });

  afterEach(() => {
    global.fetch = originalFetch as any;
    window.URL.createObjectURL = originalCreateObjectURL;
    window.URL.revokeObjectURL = originalRevokeObjectURL;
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
    // 2) GET /dashboard/concepts
    // 3) POST /worksheet/generate
    // 4) POST /attempts
    // 5) POST /practice_history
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
      // 2. Load module topics for printable PDF
      // new: PracticeView now auto loads module topics for the printable PDF dropdown.
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          ok: true,
          items: [{ topic: 'Topic A' }],
        }),
      } as any)
      // 3. Generate worksheet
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
      // 4. Submit answer to /attempts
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
      // 5. Save practice_history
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

    // Step 2: click Standard Practice to generate a worksheet (third fetch)
    // This is the third fetch because topics are auto fetched as the second call.
    fireEvent.click(screen.getByText('Standard Practice'));

    // Question stem should appear
    expect(
      await screen.findByText('What is 1 + 1?'),
    ).toBeInTheDocument();

    // Step 3: select option B (the correct answer)
    fireEvent.click(screen.getByText(/B\)/));

    // Click "Check Answer" to trigger /attempts (fourth fetch)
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

    // Results page should appear, and practice_history should be saved (fifth fetch)
    expect(
      await screen.findByText(/Worksheet Results/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Your Score/i),
    ).toBeInTheDocument();

    // update: total calls now include modules + topics + worksheet + attempts + practice_history.
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(5);
    });
  });

  // new feature test: user selects a topic and downloads printable PDF successfully.
  it('loads topics for module and downloads printable PDF after selecting a topic (happy path)', async () => {
    const addPoints = vi.fn();
    window.localStorage.setItem('token', 'dummy-token');

    // Mock browser download APIs used by blob-based PDF download flow.
    const createObjectURLMock = vi.fn(() => 'blob:mock-pdf-url');
    const revokeObjectURLMock = vi.fn();
    window.URL.createObjectURL = createObjectURLMock as any;
    window.URL.revokeObjectURL = revokeObjectURLMock as any;
    const anchorClickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});

    const fetchMock = vi
      .fn()
      // 1. modules
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          ok: true,
          items: [{ module_id: 1, module_name: 'Fractions' }],
        }),
      } as any)
      // 2. topics
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          ok: true,
          items: [
            { topic: 'Topic A' },
            { topic: 'Topic A' },
            { topic: 'Topic B' },
          ],
        }),
      } as any)
      // 3. topic pdf
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        headers: { get: (k: string) => k.toLowerCase() === 'content-disposition' ? 'attachment; filename="topic-topic-a.pdf"' : null },
        blob: async () => new Blob(['%PDF-1.4 mock'], { type: 'application/pdf' }),
      } as any);

    global.fetch = fetchMock as any;

    render(<PracticeView addPoints={addPoints} />);

    fireEvent.click(screen.getByText('Year 5'));
    expect(await screen.findByText('Fractions')).toBeInTheDocument();
    expect(await screen.findByText('Topic A')).toBeInTheDocument();

    const select = screen.getByRole('combobox') as HTMLSelectElement;
    const downloadButton = screen.getByRole('button', { name: /Download Printable PDF/i });
    expect(downloadButton).toBeDisabled();

    fireEvent.change(select, { target: { value: 'Topic A' } });
    await waitFor(() => expect(downloadButton).toBeEnabled());

    fireEvent.click(downloadButton);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(3);
      expect(createObjectURLMock).toHaveBeenCalledTimes(1);
      expect(anchorClickSpy).toHaveBeenCalledTimes(1);
      expect(revokeObjectURLMock).toHaveBeenCalledTimes(1);
    });

    anchorClickSpy.mockRestore();
  });

  // new feature test: show backend error message when topic PDF generation fails.
  it('shows error alert when printable PDF generation fails (sad path)', async () => {
    const addPoints = vi.fn();
    window.localStorage.setItem('token', 'dummy-token');

    const fetchMock = vi
      .fn()
      // 1. modules
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          ok: true,
          items: [{ module_id: 1, module_name: 'Fractions' }],
        }),
      } as any)
      // 2. topics
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          ok: true,
          items: [{ topic: 'Topic A' }],
        }),
      } as any)
      // 3. topic pdf error
      .mockResolvedValueOnce({
        ok: false,
        status: 404,
        json: async () => ({ detail: 'No questions found for this topic' }),
      } as any);

    global.fetch = fetchMock as any;

    render(<PracticeView addPoints={addPoints} />);
    fireEvent.click(screen.getByText('Year 5'));
    expect(await screen.findByText('Fractions')).toBeInTheDocument();
    expect(await screen.findByText('Topic A')).toBeInTheDocument();

    const select = screen.getByRole('combobox') as HTMLSelectElement;
    const downloadButton = screen.getByRole('button', { name: /Download Printable PDF/i });
    fireEvent.change(select, { target: { value: 'Topic A' } });
    fireEvent.click(downloadButton);

    await waitFor(() => {
      expect(window.alert).toHaveBeenCalledWith('No questions found for this topic');
    });
  });
});