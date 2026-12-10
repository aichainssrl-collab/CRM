import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import SettingsPage from '@/app/[locale]/crm/settings/page';

const reauthAsync = vi.fn().mockResolvedValue({});
const updatePwAsync = vi.fn().mockResolvedValue({});
const sendResetAsync = vi.fn().mockResolvedValue({});
const resumeAsync = vi.fn().mockResolvedValue({});

let deliverability: Record<string, unknown> | null = {
  suspended: true,
  rate: 5.2,
  total: 100,
  bounced: 5,
};
let scheduler: Record<string, unknown> | null = {
  jobs: [
    {
      job: 'email_sequences',
      interval: 900,
      nextRunAt: '2026-12-05T11:00:00Z',
      lastRunAt: '2026-12-05T10:00:00Z',
      lastStatus: 'ok',
      runs: 3,
    },
  ],
};

vi.mock('next-intl', () => ({
  useTranslations: () => (key: string, params?: Record<string, unknown>) =>
    params ? `${key}:${JSON.stringify(params)}` : key,
}));

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

vi.mock('@/lib/firebase', () => ({
  auth: { currentUser: { email: 'user@test.it' } },
}));

vi.mock('@/lib/auth', () => ({
  getAuthToken: vi.fn().mockResolvedValue('token'),
}));

vi.mock('firebase/auth', () => ({
  EmailAuthProvider: { credential: vi.fn((e: string, p: string) => ({ e, p })) },
  reauthenticateWithCredential: (...a: unknown[]) => reauthAsync(...a),
  updatePassword: (...a: unknown[]) => updatePwAsync(...a),
  sendPasswordResetEmail: (...a: unknown[]) => sendResetAsync(...a),
  updateProfile: vi.fn(),
}));

vi.mock('@/hooks/useUsers', () => ({
  useCurrentUser: () => ({ data: { uid: 'u1', email: 'user@test.it', displayName: 'User One', role: 'admin' } }),
  useUpdateUser: () => ({ mutateAsync: vi.fn(), isPending: false }),
}));

vi.mock('@/hooks/useAuth', () => ({
  useAuth: () => ({ user: null, loading: false }),
}));

vi.mock('@/hooks/useSystemStatus', () => ({
  useDeliverabilityStatus: () => ({ data: deliverability }),
  useResumeMarketing: () => ({ mutateAsync: resumeAsync, isPending: false }),
  useSchedulerStatus: () => ({ data: scheduler }),
}));

vi.mock('@/components/crm/LlmSettingsForm', () => ({ LlmSettingsForm: () => null }));
vi.mock('@/components/crm/AgentSettingsForm', () => ({ AgentSettingsForm: () => null }));
vi.mock('@/components/crm/AgentSkillsManager', () => ({ AgentSkillsManager: () => null }));
vi.mock('@/components/crm/AgentGoalsManager', () => ({ AgentGoalsManager: () => null }));

global.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

function openTab(name: string) {
  fireEvent.click(screen.getByRole('tab', { name }));
}

describe('SettingsPage — sicurezza e stato sistema', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    deliverability = { suspended: true, rate: 5.2, total: 100, bounced: 5 };
    scheduler = {
      jobs: [
        {
          job: 'email_sequences',
          interval: 900,
          nextRunAt: '2026-12-05T11:00:00Z',
          lastRunAt: '2026-12-05T10:00:00Z',
          lastStatus: 'ok',
          runs: 3,
        },
      ],
    };
  });

  it('il tab sicurezza mostra il form cambio password', () => {
    render(<SettingsPage />);
    openTab('security');
    expect(screen.getByLabelText('securityForm.current')).toBeInTheDocument();
    expect(screen.getByLabelText('securityForm.new')).toBeInTheDocument();
    expect(screen.getByLabelText('securityForm.confirm')).toBeInTheDocument();
  });

  it('rifiuta password che non coincidono', async () => {
    const { toast } = await import('sonner');
    render(<SettingsPage />);
    openTab('security');
    fireEvent.change(screen.getByLabelText('securityForm.current'), { target: { value: 'old-pw' } });
    fireEvent.change(screen.getByLabelText('securityForm.new'), { target: { value: 'new-pw-1' } });
    fireEvent.change(screen.getByLabelText('securityForm.confirm'), { target: { value: 'other' } });
    fireEvent.click(screen.getByRole('button', { name: 'securityForm.change' }));

    expect(toast.error).toHaveBeenCalledWith('securityForm.pwMismatch');
    expect(updatePwAsync).not.toHaveBeenCalled();
  });

  it('cambia la password dopo la riautenticazione', async () => {
    render(<SettingsPage />);
    openTab('security');
    fireEvent.change(screen.getByLabelText('securityForm.current'), { target: { value: 'old-pw' } });
    fireEvent.change(screen.getByLabelText('securityForm.new'), { target: { value: 'new-pw-1' } });
    fireEvent.change(screen.getByLabelText('securityForm.confirm'), { target: { value: 'new-pw-1' } });
    fireEvent.click(screen.getByRole('button', { name: 'securityForm.change' }));

    await waitFor(() => expect(reauthAsync).toHaveBeenCalled());
    await waitFor(() => expect(updatePwAsync).toHaveBeenCalled());
  });

  it('invia l\'email di recupero password', async () => {
    render(<SettingsPage />);
    openTab('security');
    fireEvent.click(screen.getByRole('button', { name: 'securityForm.sendReset' }));
    await waitFor(() => expect(sendResetAsync).toHaveBeenCalled());
  });

  it('integrazioni: mostra bounce rate, sospensione e scheduler', () => {
    render(<SettingsPage />);
    openTab('integrations');
    expect(screen.getByText('deliverability.suspended')).toBeInTheDocument();
    expect(screen.getByText(/rate/)).toBeInTheDocument();
    expect(screen.getByText('email_sequences')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'deliverability.resume' })).toBeInTheDocument();
  });

  it('con invii attivi non mostra il bottone di riattivazione', () => {
    deliverability = { suspended: false, rate: 0.5, total: 200, bounced: 1 };
    render(<SettingsPage />);
    openTab('integrations');
    expect(screen.getByText('deliverability.active')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'deliverability.resume' })).not.toBeInTheDocument();
  });
});
