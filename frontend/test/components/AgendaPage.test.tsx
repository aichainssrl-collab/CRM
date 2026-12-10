import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import AgendaPage from '@/app/[locale]/crm/agenda/page';

const createAsync = vi.fn().mockResolvedValue({ id: 'a1' });
const updateAsync = vi.fn().mockResolvedValue({ id: 'a1' });
const cancelAsync = vi.fn().mockResolvedValue({ id: 'a1' });
const completeAsync = vi.fn().mockResolvedValue({ id: 'a1' });

const start = new Date();
start.setHours(10, 0, 0, 0);
const end = new Date();
end.setHours(11, 0, 0, 0);

const ITEMS = [
  {
    id: 'a1',
    title: 'Call con Mario',
    leadId: 'lead-1',
    startTime: start.toISOString(),
    endTime: end.toISOString(),
    meetingType: 'video',
    assignedTo: 'user-1',
    attendees: [],
    reminderMinutesBefore: 30,
    status: 'scheduled',
    createdBy: 'user-1',
    createdAt: '2026-12-05T10:00:00Z',
    updatedAt: '2026-12-05T10:00:00Z',
  },
];

vi.mock('next-intl', () => ({
  useTranslations: () => (key: string) => key,
}));

vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

vi.mock('@/hooks/useAppointments', () => ({
  useAppointments: () => ({ data: { items: ITEMS, count: 1 }, isLoading: false }),
  useCreateAppointment: () => ({ mutateAsync: createAsync, isPending: false }),
  useUpdateAppointment: () => ({ mutateAsync: updateAsync, isPending: false }),
  useCancelAppointment: () => ({ mutateAsync: cancelAsync, isPending: false }),
  useCompleteAppointment: () => ({ mutateAsync: completeAsync, isPending: false }),
  useSendAppointmentReminders: () => ({ mutateAsync: vi.fn().mockResolvedValue({ sent: 0, items: [] }), isPending: false }),
}));

vi.mock('@/hooks/useLeads', () => ({
  useLeads: () => ({ data: [] }),
}));

vi.mock('@/hooks/useUsers', () => ({
  useUsers: () => ({ data: [] }),
}));

global.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

describe('AgendaPage (F16)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders the week grid with an appointment', () => {
    render(<AgendaPage />);
    expect(screen.getAllByText('Call con Mario').length).toBeGreaterThan(0);
  });

  it('creates an appointment from the dialog', async () => {
    render(<AgendaPage />);
    fireEvent.click(screen.getAllByRole('button', { name: 'new' })[0]);

    const title = await screen.findByLabelText('titleField');
    fireEvent.change(title, { target: { value: 'Riunione' } });
    fireEvent.click(screen.getAllByRole('button', { name: 'create' })[0]);

    await waitFor(() => expect(createAsync).toHaveBeenCalled());
    const payload = createAsync.mock.calls[0][0];
    expect(payload.title).toBe('Riunione');
    expect(payload.startTime).toBeTruthy();
    expect(payload.endTime).toBeTruthy();
  });

  it('opens the edit dialog with actions for a scheduled appointment', async () => {
    render(<AgendaPage />);
    fireEvent.click(screen.getAllByText('Call con Mario')[0]);

    const title = await screen.findByLabelText('titleField');
    expect((title as HTMLInputElement).value).toBe('Call con Mario');
    expect(screen.getByRole('button', { name: 'complete' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'noShow' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'cancelAction' })).toBeInTheDocument();
  });

  it('cancels an appointment from the edit dialog', async () => {
    render(<AgendaPage />);
    fireEvent.click(screen.getAllByText('Call con Mario')[0]);
    fireEvent.click(await screen.findByRole('button', { name: 'cancelAction' }));
    await waitFor(() => expect(cancelAsync).toHaveBeenCalledWith('a1'));
  });
});


describe("AgendaPage miglioramenti", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("N apre il dialog di creazione", async () => {
    render(<AgendaPage />);
    fireEvent.keyDown(document, { key: "n" });
    expect(await screen.findByLabelText("titleField")).toBeInTheDocument();
  });

  it("D e W cambiano la vista", () => {
    render(<AgendaPage />);
    fireEvent.keyDown(document, { key: "d" });
    expect(screen.getByRole("button", { name: "day" }).className).toContain("bg-primary");
    expect(screen.getByRole("button", { name: "week" }).className).not.toContain("bg-primary");
    fireEvent.keyDown(document, { key: "w" });
    expect(screen.getByRole("button", { name: "week" }).className).toContain("bg-primary");
    expect(screen.getByRole("button", { name: "day" }).className).not.toContain("bg-primary");
  });

  it("mostra i filtri referente e stato", () => {
    render(<AgendaPage />);
    // 2 filtri + 2 nel dialog non aperti: almeno i combobox dei filtri ci sono
    const comboboxes = screen.getAllByRole("combobox");
    expect(comboboxes.length).toBeGreaterThanOrEqual(2);
  });

  it("drag&drop sposta l'appuntamento mantenendo la durata", async () => {
    render(<AgendaPage />);
    const block = screen.getAllByRole("button", { name: /Call con Mario/ })[0];
    const dataTransfer = {
      setData: vi.fn(),
      getData: vi.fn(() => "a1"),
      effectAllowed: "",
      dropEffect: "",
    };
    fireEvent.dragStart(block, { dataTransfer });

    // Il primo slot della griglia (dopo il bottone header "new")
    const slots = screen.getAllByRole("button", { name: "new" });
    fireEvent.drop(slots[1], { dataTransfer });

    await waitFor(() => expect(updateAsync).toHaveBeenCalled());
    const arg = updateAsync.mock.calls[0][0];
    expect(arg.id).toBe("a1");
    const s = new Date(arg.data.startTime).getTime();
    const e = new Date(arg.data.endTime).getTime();
    expect(e - s).toBe(60 * 60 * 1000);
  });

  it("il pannello prossimi mostra gli appuntamenti in arrivo", () => {
    render(<AgendaPage />);
    expect(screen.getByText("upcoming")).toBeInTheDocument();
  });
});
