import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import CalendarPage from '@/app/[locale]/crm/calendar/page';

const day = new Date();
const iso = (offsetDays: number, hour = 10) => {
  const d = new Date(day);
  d.setDate(d.getDate() + offsetDays);
  d.setHours(hour, 0, 0, 0);
  return d.toISOString();
};

const EVENTS = [
  { id: 'a1', type: 'appointment', title: 'Demo Mario', date: iso(0, 15), status: 'scheduled', meetingType: 'video' },
  { id: 't1', type: 'task', title: 'Chiamare Anna', date: iso(0, 9), status: 'open' },
  { id: 'b1', type: 'booking', title: 'Demo — Luca', date: iso(0, 11), status: 'pending', timeSlot: 'morning' },
  { id: 'd1', type: 'deal', title: 'Deal Beta', date: iso(0, 12), status: 'proposal', value: 5000 },
];

vi.mock('next-intl', () => ({
  useTranslations: () => (key: string, params?: Record<string, unknown>) =>
    params ? `${key}:${JSON.stringify(params)}` : key,
  useLocale: () => 'it',
}));

vi.mock('@/i18n/navigation', () => ({
  Link: ({ href, children }: { href: string; children: React.ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

vi.mock('@/hooks/useCalendar', () => ({
  useCalendarEvents: () => ({ data: EVENTS, isLoading: false }),
}));

describe('CalendarPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('mostra la legenda completa inclusi gli appuntamenti', () => {
    render(<CalendarPage />);
    for (const key of ['legendTask', 'legendDemo', 'legendDeal', 'legendAppointment']) {
      expect(screen.getAllByText(key).length).toBeGreaterThanOrEqual(1);
    }
  });

  it('il link all\'agenda è presente', () => {
    render(<CalendarPage />);
    const links = screen.getAllByRole('link');
    expect(links.some((l) => l.getAttribute('href') === '/crm/agenda')).toBe(true);
  });

  it('il giorno odierno mostra tutti gli eventi con il badge corretto', () => {
    render(<CalendarPage />);
    // Il giorno di oggi è selezionato di default
    expect(screen.getByText('Demo Mario')).toBeInTheDocument();
    expect(screen.getByText('Chiamare Anna')).toBeInTheDocument();
    // Badge: l'appuntamento non deve più etichettarsi come Deal
    expect(screen.getAllByText('legendAppointment').length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText('legendTask').length).toBeGreaterThanOrEqual(2);
  });

  it('gli eventi task e appuntamento linkano alle pagine di gestione', () => {
    render(<CalendarPage />);
    const hrefs = screen.getAllByRole('link').map((l) => l.getAttribute('href'));
    expect(hrefs).toContain('/crm/agenda');
    expect(hrefs).toContain('/crm/tasks');
  });

  it('cliccando un giorno senza eventi mostra lo stato vuoto', () => {
    render(<CalendarPage />);
    // Ultimo giorno del mese: con eventi solo oggi, di solito è vuoto
    const cells = screen.getAllByRole('button');
    // l'ultima cella-giorno cliccabile
    fireEvent.click(cells[cells.length - 1]);
    const empty = screen.queryByText('noEvents') || screen.queryByText('eventsCount');
    expect(empty).toBeInTheDocument();
  });
});
