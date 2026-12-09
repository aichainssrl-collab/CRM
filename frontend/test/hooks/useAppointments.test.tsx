import { renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import {
  useAppointments,
  useCreateAppointment,
  useUpdateAppointment,
  useCancelAppointment,
  useCompleteAppointment,
} from '@/hooks/useAppointments';
import { apiFetch } from '@/lib/api';

vi.mock('@/lib/api', () => ({
  apiFetch: vi.fn(),
}));

describe('useAppointments hooks (F16)', () => {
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

  it('useAppointments fetches range', async () => {
    const mockList = { items: [], count: 0 };
    vi.mocked(apiFetch).mockResolvedValueOnce(mockList);

    const { result } = renderHook(
      () => useAppointments('2026-12-07T00:00:00Z', '2026-12-14T00:00:00Z'),
      { wrapper },
    );

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiFetch).toHaveBeenCalledWith(
      '/api/v1/appointments?start=2026-12-07T00%3A00%3A00Z&end=2026-12-14T00%3A00%3A00Z',
    );
  });

  it('useCreateAppointment posts the appointment', async () => {
    vi.mocked(apiFetch).mockResolvedValueOnce({ id: 'a1', title: 'Call' });

    const { result } = renderHook(() => useCreateAppointment(), { wrapper });
    result.current.mutate({
      title: 'Call',
      startTime: '2026-12-10T10:00:00Z',
      endTime: '2026-12-10T11:00:00Z',
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiFetch).toHaveBeenCalledWith('/api/v1/appointments', {
      method: 'POST',
      body: JSON.stringify({
        title: 'Call',
        startTime: '2026-12-10T10:00:00Z',
        endTime: '2026-12-10T11:00:00Z',
      }),
    });
  });

  it('useUpdateAppointment patches fields', async () => {
    vi.mocked(apiFetch).mockResolvedValueOnce({ id: 'a1', title: 'Nuovo' });

    const { result } = renderHook(() => useUpdateAppointment(), { wrapper });
    result.current.mutate({ id: 'a1', data: { title: 'Nuovo' } });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiFetch).toHaveBeenCalledWith('/api/v1/appointments/a1', {
      method: 'PATCH',
      body: JSON.stringify({ title: 'Nuovo' }),
    });
  });

  it('useCancelAppointment posts cancel', async () => {
    vi.mocked(apiFetch).mockResolvedValueOnce({ id: 'a1', status: 'cancelled' });

    const { result } = renderHook(() => useCancelAppointment(), { wrapper });
    result.current.mutate('a1');

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiFetch).toHaveBeenCalledWith('/api/v1/appointments/a1/cancel', { method: 'POST' });
  });

  it('useCompleteAppointment posts complete with noShow flag', async () => {
    vi.mocked(apiFetch).mockResolvedValueOnce({ id: 'a1', status: 'no_show' });

    const { result } = renderHook(() => useCompleteAppointment(), { wrapper });
    result.current.mutate({ id: 'a1', noShow: true });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiFetch).toHaveBeenCalledWith('/api/v1/appointments/a1/complete', {
      method: 'POST',
      body: JSON.stringify({ noShow: true }),
    });
  });
});
