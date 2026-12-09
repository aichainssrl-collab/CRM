import { renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import {
  useEmailOutbox,
  useEditOutboxItem,
  useApproveOutboxItem,
  useRejectOutboxItem,
} from '@/hooks/useEmailOutbox';
import { useEmailReplies } from '@/hooks/useEmailReplies';
import { apiFetch } from '@/lib/api';

vi.mock('@/lib/api', () => ({
  apiFetch: vi.fn(),
}));

describe('useEmailOutbox hooks', () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    vi.clearAllMocks();
  });

  const wrapper = ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={queryClient}>
      {children}
    </QueryClientProvider>
  );

  it('useEmailOutbox fetches pending list', async () => {
    const mockList = { items: [{ id: 'o1', to: 'a@b.it', subject: 'S', status: 'pending' }], count: 1 };
    vi.mocked(apiFetch).mockResolvedValueOnce(mockList);

    const { result } = renderHook(() => useEmailOutbox('pending'), { wrapper });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toEqual(mockList);
    expect(apiFetch).toHaveBeenCalledWith('/api/v1/outbox?status=pending');
  });

  it('useApproveOutboxItem posts approve and invalidates', async () => {
    vi.mocked(apiFetch).mockResolvedValueOnce({ ok: true, status: 'sent' });

    const { result } = renderHook(() => useApproveOutboxItem(), { wrapper });
    result.current.mutate('o1');

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiFetch).toHaveBeenCalledWith('/api/v1/outbox/o1/approve', { method: 'POST' });
  });

  it('useRejectOutboxItem posts reject and invalidates', async () => {
    vi.mocked(apiFetch).mockResolvedValueOnce({ ok: true, status: 'rejected' });

    const { result } = renderHook(() => useRejectOutboxItem(), { wrapper });
    result.current.mutate('o1');

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiFetch).toHaveBeenCalledWith('/api/v1/outbox/o1/reject', { method: 'POST' });
  });

  it('useEditOutboxItem patches subject and body', async () => {
    vi.mocked(apiFetch).mockResolvedValueOnce({ id: 'o1', subject: 'Nuovo' });

    const { result } = renderHook(() => useEditOutboxItem(), { wrapper });
    result.current.mutate({ id: 'o1', subject: 'Nuovo', bodyHtml: '<p>Ciao</p>' });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiFetch).toHaveBeenCalledWith('/api/v1/outbox/o1', {
      method: 'PATCH',
      body: JSON.stringify({ subject: 'Nuovo', bodyHtml: '<p>Ciao</p>' }),
    });
  });
});

describe('useEmailReplies hooks', () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    vi.clearAllMocks();
  });

  const wrapper = ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={queryClient}>
      {children}
    </QueryClientProvider>
  );

  it('useEmailReplies fetches list without filters', async () => {
    const mockList = { items: [], count: 0 };
    vi.mocked(apiFetch).mockResolvedValueOnce(mockList);

    const { result } = renderHook(() => useEmailReplies(), { wrapper });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiFetch).toHaveBeenCalledWith('/api/v1/email-replies');
  });

  it('useEmailReplies passes classification filter', async () => {
    const mockList = { items: [], count: 0 };
    vi.mocked(apiFetch).mockResolvedValueOnce(mockList);

    const { result } = renderHook(
      () => useEmailReplies({ classification: 'opt_out' }),
      { wrapper },
    );

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiFetch).toHaveBeenCalledWith('/api/v1/email-replies?classification=opt_out');
  });
});
