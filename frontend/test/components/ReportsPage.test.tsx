import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import ReportsPage from '@/app/[locale]/crm/reports/page';

const generateAsync = vi.fn().mockResolvedValue({});
const deleteAsync = vi.fn().mockResolvedValue({});
const sendAsync = vi.fn().mockResolvedValue({});

const REPORT = {
  id: 'rep-1',
  title: 'Report CRM',
  timeRange: '30d',
  generatedBy: 'user-1',
  generatedByName: 'Mario',
  createdAt: '2026-12-05T10:00:00Z',
  narrativeSnippet: 'Andamento positivo...',
};

const REPORT_FULL = {
  ...REPORT,
  data: {
    kpis: {
      totalLeads: 120,
      newLeads: 30,
      wonDeals: 5,
      lostDeals: 2,
      activeDeals: 8,
      pipelineValue: 50000,
      revenue: 20000,
      conversionRate: 12.5,
      topSources: [],
    },
    funnel: [
      { stage: 'new', count: 40 },
      { stage: 'proposal', count: 10 },
    ],
    velocity: [{ stage: 'new', avgDays: 3, count: 40 }],
    performance: [
      { userId: 'user-1', userName: 'Mario', leads: 10, dealsWon: 2, revenue: 8000, winRate: 20 },
    ],
    forecast: [{ stage: 'proposal', totalValue: 30000, weightedValue: 15000, count: 4 }],
    forecastTotal: { weighted: 15000, pipeline: 30000 },
    narrative: {
      narrative: 'La pipeline è in crescita.',
      highlights: ['Deal chiusi in aumento'],
      risks: ['Concentrazione su pochi clienti'],
      actions: ['Contattare i lead fermi'],
      source: 'llm',
    },
  },
};

let detailData: Record<string, unknown> | null = REPORT_FULL;

vi.mock('next-intl', () => ({
  useTranslations: () => (key: string) => key,
}));

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

vi.mock('@/hooks/useDashboard', () => ({
  useDashboardMetrics: () => ({ data: {}, isLoading: false }),
}));

vi.mock('@/hooks/useLeads', () => ({
  useLeads: () => ({ data: [], isLoading: false }),
}));

vi.mock('@/hooks/useDeals', () => ({
  useDeals: () => ({ data: [], isLoading: false }),
}));

vi.mock('@/hooks/useReports', () => ({
  useReports: () => ({ data: [REPORT], isLoading: false }),
  useReport: () => ({ data: detailData, isLoading: false }),
  useGenerateReport: () => ({ mutateAsync: generateAsync, isPending: false }),
  useDeleteReport: () => ({ mutateAsync: deleteAsync, isPending: false }),
  useSendReport: () => ({ mutateAsync: sendAsync, isPending: false }),
}));

global.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

describe('ReportsPage — vista dettaglio del report', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    detailData = REPORT_FULL;
  });

  it('nello storico mostra i report salvati', () => {
    render(<ReportsPage />);
    fireEvent.click(screen.getByRole('tab', { name: 'tabHistory' }));
    expect(screen.getByText('Report CRM')).toBeInTheDocument();
    expect(screen.getByText('Andamento positivo...')).toBeInTheDocument();
  });

  it('il bottone Apri mostra il dettaglio con KPI, funnel e narrativa', async () => {
    render(<ReportsPage />);
    fireEvent.click(screen.getByRole('tab', { name: 'tabHistory' }));
    fireEvent.click(screen.getByRole('button', { name: 'view' }));

    await waitFor(() => expect(screen.getByText('detailKpis')).toBeInTheDocument());
    expect(screen.getByText('sectionFunnel')).toBeInTheDocument();
    expect(screen.getByText('sectionVelocity')).toBeInTheDocument();
    expect(screen.getByText('sectionPerformance')).toBeInTheDocument();
    expect(screen.getByText('sectionForecast')).toBeInTheDocument();
    expect(screen.getByText('sectionNarrative')).toBeInTheDocument();
    // Contenuti
    expect(screen.getByText('La pipeline è in crescita.')).toBeInTheDocument();
    expect(screen.getByText('Deal chiusi in aumento')).toBeInTheDocument();
    expect(screen.getByText('120')).toBeInTheDocument(); // totalLeads
    expect(screen.getByText('narrLlm')).toBeInTheDocument();
  });

  it('chiudendo il dettaglio non resta nulla aperto', async () => {
    render(<ReportsPage />);
    fireEvent.click(screen.getByRole('tab', { name: 'tabHistory' }));
    fireEvent.click(screen.getByRole('button', { name: 'view' }));
    await screen.findByText('detailKpis');
    fireEvent.click(screen.getByRole('button', { name: 'close' }));
    await waitFor(() => expect(screen.queryByText('detailKpis')).not.toBeInTheDocument());
  });

  it('il bottone Apri porta al dettaglio anche con narrativa fallback', async () => {
    detailData = {
      ...REPORT_FULL,
      data: {
        ...REPORT_FULL.data,
        narrative: { narrative: 'Sintesi.', highlights: [], risks: [], actions: [], source: 'fallback' },
      },
    };
    render(<ReportsPage />);
    fireEvent.click(screen.getByRole('tab', { name: 'tabHistory' }));
    fireEvent.click(screen.getByRole('button', { name: 'view' }));
    expect(await screen.findByText('narrFallback')).toBeInTheDocument();
  });
});
