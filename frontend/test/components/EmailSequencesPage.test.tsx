import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import EmailSequencesPage from '@/app/[locale]/crm/emails/page';

const createAsync = vi.fn().mockResolvedValue({ id: 's1' });
const updateAsync = vi.fn().mockResolvedValue({ id: 's1' });
const deleteAsync = vi.fn().mockResolvedValue({});
const toggleAsync = vi.fn().mockResolvedValue({});
const enrollAsync = vi.fn().mockResolvedValue({});
const enrollActionAsync = vi.fn().mockResolvedValue({});

const SEQ = {
  id: 'seq-1',
  name: 'Benvenuto',
  description: 'Onboarding',
  steps: [
    { subject: 'Ciao', bodyHtml: '<p>Hi</p>', delayDays: 0 },
    { subject: 'Follow', bodyHtml: '<p>Again</p>', delayDays: 3 },
  ],
  isActive: true,
  requiresApproval: true,
  enrollments: [
    {
      id: 'enr-1',
      leadId: 'lead-1',
      leadEmail: 'mario@studio.it',
      leadName: 'Mario Rossi',
      currentStep: 1,
      status: 'active',
      startedAt: '2026-12-01T10:00:00Z',
      nextSendAt: '2026-12-10T10:00:00Z',
      completedAt: null,
    },
  ],
  createdBy: 'u1',
  createdAt: '2026-12-01T10:00:00Z',
  updatedAt: '2026-12-01T10:00:00Z',
};

let seqData: Array<typeof SEQ> = [SEQ];

vi.mock('next-intl', () => ({
  useTranslations: () => (key: string, params?: Record<string, unknown>) =>
    params ? `${key}:${JSON.stringify(params)}` : key,
}));

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

vi.mock('@/i18n/navigation', () => ({
  Link: ({ href, children }: { href: string; children: React.ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

vi.mock('@/hooks/useEmailSequences', () => ({
  useEmailSequences: () => ({ data: seqData, isLoading: false }),
  useCreateEmailSequence: () => ({ mutateAsync: createAsync, isPending: false }),
  useUpdateEmailSequence: () => ({ mutateAsync: updateAsync, isPending: false }),
  useDeleteEmailSequence: () => ({ mutateAsync: deleteAsync, isPending: false }),
  useToggleEmailSequence: () => ({ mutateAsync: toggleAsync, isPending: false }),
  useEnrollLead: () => ({ mutateAsync: enrollAsync, isPending: false }),
  useEnrollmentAction: () => ({ mutateAsync: enrollActionAsync, isPending: false }),
}));

vi.mock('@/hooks/useEmailOutbox', () => ({
  useEmailOutbox: () => ({
    data: {
      items: [
        { id: 'obx-1', sequenceId: 'seq-1', status: 'pending' },
        { id: 'obx-2', sequenceId: 'seq-1', status: 'pending' },
      ],
      count: 2,
    },
  }),
}));

vi.mock('@/hooks/useLeads', () => ({
  useLeads: () => ({ data: [] }),
}));

global.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

describe('EmailSequencesPage — F14 requiresApproval e outbox', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    seqData = [SEQ];
  });

  it('mostra badge approvazione e conteggio outbox con link', () => {
    render(<EmailSequencesPage />);
    expect(screen.getByText('approvalBadge')).toBeInTheDocument();
    expect(screen.getByText(/outboxPending/)).toBeInTheDocument();
    expect(screen.getByRole('link')).toHaveAttribute('href', '/crm/outbox');
  });

  it('mostra il badge invio automatico quando requiresApproval è false', () => {
    seqData = [{ ...SEQ, requiresApproval: false }];
    render(<EmailSequencesPage />);
    expect(screen.getByText('autoSendBadge')).toBeInTheDocument();
    expect(screen.queryByText('approvalBadge')).not.toBeInTheDocument();
  });

  it('il dialog di creazione invia requiresApproval', async () => {
    render(<EmailSequencesPage />);
    fireEvent.click(screen.getAllByRole('button', { name: 'newSequence' })[0]);

    const name = await screen.findByLabelText('name');
    fireEvent.change(name, { target: { value: 'Nuova' } });

    // Di default richiede approvazione; lo si disattiva (scelta admin, F14)
    const checkbox = screen.getByRole('checkbox');
    expect(checkbox).toBeChecked();
    fireEvent.click(checkbox);
    fireEvent.click(screen.getAllByRole('button', { name: 'save' })[0]);

    await waitFor(() => expect(createAsync).toHaveBeenCalled());
    expect(createAsync.mock.calls[0][0].requiresApproval).toBe(false);
    expect(createAsync.mock.calls[0][0].name).toBe('Nuova');
    expect(createAsync.mock.calls[0][0].steps.length).toBe(1);
  });

  it('il save dell\'esistente invia requiresApproval a true di default', async () => {
    render(<EmailSequencesPage />);
    fireEvent.click(screen.getAllByRole('button', { name: 'newSequence' })[0]);
    const name = await screen.findByLabelText('name');
    fireEvent.change(name, { target: { value: 'Bozza' } });
    fireEvent.click(screen.getAllByRole('button', { name: 'save' })[0]);

    await waitFor(() => expect(createAsync).toHaveBeenCalled());
    expect(createAsync.mock.calls[0][0].requiresApproval).toBe(true);
  });

  it('mostra il progresso delle iscrizioni', () => {
    render(<EmailSequencesPage />);
    fireEvent.click(screen.getByText(/enrollments/));
    expect(screen.getByText(/stepProgress/)).toBeInTheDocument();
  });
});
