import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import OutboxPage from '@/app/[locale]/crm/outbox/page';

const approveAsync = vi.fn().mockResolvedValue({ ok: true });
const rejectAsync = vi.fn().mockResolvedValue({ ok: true });
const editAsync = vi.fn().mockResolvedValue({ ok: true });

const ITEMS = [
  {
    id: 'o1',
    sequenceId: 'seq-1',
    enrollmentId: 'enr-1',
    stepIndex: 0,
    leadId: 'lead-1',
    to: 'mario@studio.it',
    subject: 'Primo contatto',
    bodyHtml: '<p>Ciao</p>',
    status: 'pending',
    context: { companyName: 'Studio Rossi', source: 'form', emailStatus: 'verified', score: 72 },
    createdAt: '2026-12-05T10:00:00Z',
    updatedAt: '2026-12-05T10:00:00Z',
  },
  {
    id: 'o2',
    sequenceId: 'seq-1',
    enrollmentId: 'enr-1',
    stepIndex: 1,
    leadId: 'lead-1',
    to: 'anna@studio.it',
    subject: 'Secondo contatto',
    bodyHtml: '<p>Ciao Anna</p>',
    status: 'pending',
    context: {},
    createdAt: '2026-12-05T11:00:00Z',
    updatedAt: '2026-12-05T11:00:00Z',
  },
];

let outboxItems: Array<Record<string, unknown>> = ITEMS;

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

vi.mock('@/hooks/useEmailOutbox', () => ({
  useEmailOutbox: () => ({ data: { items: outboxItems, count: outboxItems.length }, isLoading: false }),
  useEditOutboxItem: () => ({ mutateAsync: editAsync, isPending: false }),
  useApproveOutboxItem: () => ({ mutateAsync: approveAsync, isPending: false }),
  useRejectOutboxItem: () => ({ mutateAsync: rejectAsync, isPending: false }),
}));

vi.mock('@/hooks/useEmailSequences', () => ({
  useEmailSequences: () => ({
    data: [{ id: 'seq-1', name: 'Benvenuto', steps: [{}, {}] }],
    isLoading: false,
  }),
}));

describe('OutboxPage keyboard shortcuts (F14)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    outboxItems = ITEMS;
  });

  it('renders the first pending email with lead context', () => {
    render(<OutboxPage />);
    expect(screen.getByText('Primo contatto')).toBeInTheDocument();
    expect(screen.getByText('mario@studio.it')).toBeInTheDocument();
    expect(screen.getByText('Studio Rossi')).toBeInTheDocument();
  });

  it('A approves the current email', async () => {
    render(<OutboxPage />);
    fireEvent.keyDown(document, { key: 'a' });
    await waitFor(() => expect(approveAsync).toHaveBeenCalledWith('o1'));
  });

  it('R rejects the current email', async () => {
    render(<OutboxPage />);
    fireEvent.keyDown(document, { key: 'r' });
    await waitFor(() => expect(rejectAsync).toHaveBeenCalledWith('o1'));
  });

  it('J and K navigate the queue', () => {
    render(<OutboxPage />);
    fireEvent.keyDown(document, { key: 'j' });
    expect(screen.getByText('Secondo contatto')).toBeInTheDocument();
    fireEvent.keyDown(document, { key: 'k' });
    expect(screen.getByText('Primo contatto')).toBeInTheDocument();
  });

  it('shortcuts are ignored while typing', () => {
    render(<OutboxPage />);
    fireEvent.keyDown(document, { key: 'e' });
    const subjectInput = screen.getByLabelText('subject');
    fireEvent.keyDown(subjectInput, { key: 'a' });
    expect(approveAsync).not.toHaveBeenCalled();
    fireEvent.keyDown(subjectInput, { key: 'r' });
    expect(rejectAsync).not.toHaveBeenCalled();
  });
});

describe('OutboxPage — sequenza, lead e decisione', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    outboxItems = ITEMS;
  });

  it('mostra il nome della sequenza e lo step X/Y', () => {
    render(<OutboxPage />);
    expect(screen.getByText(/Benvenuto/)).toBeInTheDocument();
    expect(screen.getByText(/stepOf/)).toBeInTheDocument();
  });

  it('mostra il link alla scheda lead', () => {
    render(<OutboxPage />);
    expect(screen.getByRole('link')).toHaveAttribute('href', '/crm/leads/lead-1');
  });

  it('per le email decise mostra il pannello della decisione', () => {
    outboxItems = [
      {
        id: 'o9',
        sequenceId: 'seq-1',
        enrollmentId: 'enr-1',
        stepIndex: 0,
        leadId: 'lead-1',
        to: 'mario@studio.it',
        subject: 'Già inviata',
        bodyHtml: '<p>Hi</p>',
        status: 'sent',
        context: {},
        createdAt: '2026-12-05T10:00:00Z',
        updatedAt: '2026-12-05T10:05:00Z',
        decidedAt: '2026-12-05T10:05:00Z',
        decidedBy: 'user-1',
        sentAt: '2026-12-05T10:05:01Z',
        emailId: 'em-9',
      },
    ];
    render(<OutboxPage />);
    expect(screen.getByText('decision')).toBeInTheDocument();
    expect(screen.getByText('user-1')).toBeInTheDocument();
    expect(screen.getByText('em-9')).toBeInTheDocument();
    // Nessuna azione di approvazione su un'email già decisa
    expect(screen.queryByRole('button', { name: 'approve' })).not.toBeInTheDocument();
  });
});
