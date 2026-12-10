import React from 'react';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import LeadsPage from '@/app/[locale]/crm/leads/page';

const bulkAssignAsync = vi.fn().mockResolvedValue({});
const bulkStatusAsync = vi.fn().mockResolvedValue({});
const deleteAsync = vi.fn().mockResolvedValue({});
const createAsync = vi.fn().mockResolvedValue({});
const updateAsync = vi.fn().mockResolvedValue({});

// Cattura le props del LeadTable per pilotare la selezione
let tableProps: any = null;

vi.mock('next-intl', () => ({
  useTranslations: () => (key: string, params?: Record<string, unknown>) =>
    params ? `${key}:${JSON.stringify(params)}` : key,
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

vi.mock('@/i18n/navigation', () => ({
  useRouter: () => ({ push: vi.fn() }),
  Link: ({ href, children }: { href: string; children: React.ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

vi.mock('@/hooks/useLeads', () => ({
  useLeads: () => ({
    data: [
      { id: 'l1', email: 'mario@studio.it', firstName: 'Mario', lastName: 'Rossi', pipelineStage: 'new', leadScore: 50 },
    ],
    isLoading: false,
  }),
  useCreateLead: () => ({ mutateAsync: createAsync, isPending: false }),
  useUpdateLead: () => ({ mutateAsync: updateAsync, isPending: false }),
  useDeleteLead: () => ({ mutateAsync: deleteAsync, isPending: false }),
}));

vi.mock('@/hooks/useUsers', () => ({
  useUsers: () => ({
    data: [{ uid: 'user-1', email: 'user@test.it', displayName: 'User One', role: 'sales', isActive: true }],
  }),
}));

vi.mock('@/hooks/useCalendar', () => ({
  useBulkAssign: () => ({ mutateAsync: bulkAssignAsync, isPending: false }),
  useBulkStatus: () => ({ mutateAsync: bulkStatusAsync, isPending: false }),
}));

vi.mock('@/components/crm/LeadTable', () => ({
  LeadTable: (props: any) => {
    tableProps = props;
    return (
      <div>
        <button onClick={() => props.onToggleSelect('l1')}>toggle-l1</button>
      </div>
    );
  },
}));

vi.mock('@/components/crm/LeadFilters', () => ({ LeadFilters: () => null }));
vi.mock('@/components/crm/LeadForm', () => ({ LeadForm: () => null }));
vi.mock('@/components/crm/CsvImportDialog', () => ({ CsvImportDialog: () => null }));
vi.mock('@/components/crm/BulkEnrichDialog', () => ({ BulkEnrichDialog: () => null }));
vi.mock('@/components/crm/ConfirmDialog', () => ({ ConfirmDialog: () => null }));
vi.mock('@/lib/export', () => ({ downloadCSV: vi.fn() }));

global.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
window.HTMLElement.prototype.hasPointerCapture = vi.fn();
window.HTMLElement.prototype.releasePointerCapture = vi.fn();

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <LeadsPage />
    </QueryClientProvider>,
  );
}

describe('LeadsPage — azioni di massa (assegna, cambia stato)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    tableProps = null;
  });

  it('senza selezione non mostra i controlli di massa', () => {
    renderPage();
    expect(screen.queryByTestId('bulk-assign')).not.toBeInTheDocument();
    expect(screen.queryByTestId('bulk-status')).not.toBeInTheDocument();
  });

  it('con la selezione mostra Assegna a e Cambia stato', () => {
    renderPage();
    fireEvent.click(screen.getByText('toggle-l1'));
    expect(screen.getByTestId('bulk-assign')).toBeInTheDocument();
    expect(screen.getByTestId('bulk-status')).toBeInTheDocument();
    expect(tableProps.selectedIds.has('l1')).toBe(true);
  });

  it('assegna i lead selezionati a un utente', async () => {
    renderPage();
    fireEvent.click(screen.getByText('toggle-l1'));
    fireEvent.click(screen.getByTestId('bulk-assign'));
    fireEvent.click(await screen.findByText('User One'));

    await waitFor(() => expect(bulkAssignAsync).toHaveBeenCalledWith({
      leadIds: ['l1'],
      assignedTo: 'user-1',
    }));
  });

  it('cambia lo stato pipeline dei lead selezionati', async () => {
    renderPage();
    fireEvent.click(screen.getByText('toggle-l1'));
    fireEvent.click(screen.getByTestId('bulk-status'));
    fireEvent.click(await screen.findByText('stages.contacted'));

    await waitFor(() => expect(bulkStatusAsync).toHaveBeenCalledWith({
      leadIds: ['l1'],
      status: 'contacted',
    }));
  });
});
