import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { describe, it, expect, beforeEach, vi } from 'vitest';

import DashboardApp from '../DashboardApp';

const API_BASE = '/api';

// Mock framer-motion so tests do not depend on animations
vi.mock('framer-motion', () => {
  const React = require('react');
  const wrap =
    (Tag: any) =>
    (props: any) =>
      <Tag {...props} />;

  return {
    __esModule: true,
    motion: {
      button: wrap('button'),
      section: wrap('section'),
      div: wrap('div'),
    },
    AnimatePresence: ({ children }: { children?: React.ReactNode }) => <>{children}</>,
  };
});

describe('DashboardApp', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    window.localStorage.clear();
    // Simulate logged-in user
    window.localStorage.setItem('token', 'dummy-token');
  });

  it('renders bubbles for modules and shows mastery percentages (unit test)', () => {
    const modules = [
      { module_id: 1, module_name: 'Number & Algebra', mastery: 0.5 },
      { module_id: 2, module_name: 'Space & Geometry', mastery: 0.9 },
    ];

    render(<DashboardApp profile={{ grade_level: 6 }} modules={modules} />);

    // Module name snippets should appear
    expect(screen.getByText('Number')).toBeInTheDocument();
    expect(screen.getByText('Space')).toBeInTheDocument();
    // A module that is not in the list should not appear
    expect(screen.queryByText('Measurement')).not.toBeInTheDocument();
    // Mastery percentages should be rendered as percentages
    expect(screen.getByText('50%')).toBeInTheDocument();
    expect(screen.getByText('90%')).toBeInTheDocument();
  });

  it('loads topics from backend and renders topic bubbles when a module bubble is clicked (integration-style test)', async () => {
    const modules = [
      { module_id: 1, module_name: 'Number & Algebra', mastery: 0.5 },
    ];

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        items: [
          {
            concept_code: 'NCY5NUM01',
            topic: 'Fractions',
            learning_objective: 'Compare fractions with the same denominator',
            mastery: 0.8,
          },
          {
            concept_code: 'NCY5NUM02',
            topic: 'Fractions',
            learning_objective: 'Add fractions with like denominators',
            mastery: 0.6,
          },
          {
            concept_code: 'NCY5NUM03',
            topic: 'Decimals',
            learning_objective: 'Read and write decimals',
            mastery: 0.4,
          },
        ],
      }),
    });

    global.fetch = fetchMock as any;

    render(<DashboardApp profile={{ grade_level: 5 }} modules={modules} />);

    // Click on the "Number & Algebra" module bubble (it is rendered as "Number")
    fireEvent.click(screen.getByText('Number'));

    // Ensure the backend has been called
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalled();
    });

    const calledUrl = (fetchMock.mock.calls[0][0] as string) || '';
    expect(calledUrl).toContain(`${API_BASE}/dashboard/concepts`);
    expect(calledUrl).toContain('module_id=1');

    // Topic bubbles should be rendered based on the mocked response
    expect(await screen.findByText('Fractions')).toBeInTheDocument();
    expect(await screen.findByText('Decimals')).toBeInTheDocument();
  });
});