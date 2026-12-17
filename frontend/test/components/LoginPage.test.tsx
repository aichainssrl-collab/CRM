import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import LoginPage from '@/app/[locale]/(auth)/login/page';

const loginAsync = vi.fn().mockResolvedValue({});
const resetAsync = vi.fn().mockResolvedValue({});
const pushMock = vi.fn();

vi.mock('next-intl', () => ({
  useTranslations: () => (key: string) => key,
}));

vi.mock('@/i18n/navigation', () => ({
  useRouter: () => ({ push: pushMock }),
}));

vi.mock('@/lib/auth', () => ({
  login: (...a: unknown[]) => loginAsync(...a),
  sendPasswordReset: (...a: unknown[]) => resetAsync(...a),
}));

describe('LoginPage — Password dimenticata (P17)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('il link Password dimenticata apre il dialog di recupero', () => {
    render(<LoginPage />);
    fireEvent.click(screen.getByRole('button', { name: 'forgotPassword' }));
    expect(screen.getByText('forgotTitle')).toBeInTheDocument();
    expect(document.getElementById('forgot-email')).toBeInTheDocument();
  });

  it('invia l\'email di recupero e mostra la conferma', async () => {
    render(<LoginPage />);
    fireEvent.click(screen.getByRole('button', { name: 'forgotPassword' }));
    fireEvent.change(document.getElementById('forgot-email')!, { target: { value: 'user@test.it' } });
    fireEvent.click(screen.getByRole('button', { name: 'forgotSubmit' }));

    await waitFor(() => expect(resetAsync).toHaveBeenCalledWith('user@test.it'));
    expect(await screen.findByText('forgotSent')).toBeInTheDocument();
  });

  it('il campo email della login precompila il dialog', () => {
    render(<LoginPage />);
    fireEvent.change(document.getElementById('email')!, { target: { value: 'pippo@x.it' } });
    fireEvent.click(screen.getByRole('button', { name: 'forgotPassword' }));
    expect((document.getElementById('forgot-email') as HTMLInputElement).value).toBe('pippo@x.it');
  });

  it('in caso di errore mostra l\'alert e chiude il dialog', async () => {
    resetAsync.mockRejectedValueOnce(new Error('boom'));
    render(<LoginPage />);
    fireEvent.click(screen.getByRole('button', { name: 'forgotPassword' }));
    fireEvent.change(document.getElementById('forgot-email')!, { target: { value: 'user@test.it' } });
    fireEvent.click(screen.getByRole('button', { name: 'forgotSubmit' }));

    await waitFor(() => expect(screen.getByText('forgotError')).toBeInTheDocument());
    expect(screen.queryByText('forgotTitle')).not.toBeInTheDocument();
  });

  it('se l\'email non esiste mostra lo stesso la conferma (anti-enumeration)', async () => {
    resetAsync.mockRejectedValueOnce({ code: 'auth/user-not-found' });
    render(<LoginPage />);
    fireEvent.click(screen.getByRole('button', { name: 'forgotPassword' }));
    fireEvent.change(document.getElementById('forgot-email')!, { target: { value: 'ghost@test.it' } });
    fireEvent.click(screen.getByRole('button', { name: 'forgotSubmit' }));

    await waitFor(() => expect(screen.getByText('forgotSent')).toBeInTheDocument());
    expect(screen.queryByText('forgotError')).not.toBeInTheDocument();
  });
});
