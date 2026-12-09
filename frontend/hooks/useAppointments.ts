import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";

export type AppointmentStatus = "scheduled" | "completed" | "no_show" | "cancelled";

export interface Appointment {
  id: string;
  title: string;
  description?: string | null;
  leadId?: string | null;
  dealId?: string | null;
  startTime: string;
  endTime: string;
  meetingType: string;
  location?: string | null;
  attendees: string[];
  assignedTo: string;
  reminderMinutesBefore: number;
  notes?: string | null;
  status: AppointmentStatus;
  createdBy: string;
  createdAt: string;
  updatedAt: string;
  completedAt?: string | null;
  cancelledAt?: string | null;
}

export interface AppointmentInput {
  title: string;
  description?: string;
  leadId?: string;
  dealId?: string;
  startTime: string;
  endTime: string;
  meetingType?: string;
  location?: string;
  attendees?: string[];
  assignedTo?: string;
  reminderMinutesBefore?: number;
  notes?: string;
}

export interface AppointmentList {
  items: Appointment[];
  count: number;
}

function rangeQuery(start: string, end: string, extra?: Record<string, string>) {
  const params = new URLSearchParams({ start, end });
  if (extra) for (const [k, v] of Object.entries(extra)) if (v) params.set(k, v);
  return params.toString();
}

// ── List per intervallo ───────────────────────────────────────
export function useAppointments(
  start: string,
  end: string,
  filters?: { assignedTo?: string; status?: string; leadId?: string },
) {
  return useQuery({
    queryKey: ["appointments", start, end, filters?.assignedTo ?? "", filters?.status ?? "", filters?.leadId ?? ""],
    queryFn: async () =>
      apiFetch(`/api/v1/appointments?${rangeQuery(start, end, filters)}`) as Promise<AppointmentList>,
  });
}

// ── Create ────────────────────────────────────────────────────
export function useCreateAppointment() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: AppointmentInput) =>
      apiFetch("/api/v1/appointments", { method: "POST", body: JSON.stringify(data) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["appointments"] }),
  });
}

// ── Update ────────────────────────────────────────────────────
export function useUpdateAppointment() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: Partial<AppointmentInput> }) =>
      apiFetch(`/api/v1/appointments/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["appointments"] }),
  });
}

// ── Cancel ────────────────────────────────────────────────────
export function useCancelAppointment() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/api/v1/appointments/${id}/cancel`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["appointments"] }),
  });
}

// ── Complete (noShow opzionale) ───────────────────────────────
export function useCompleteAppointment() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, noShow = false }: { id: string; noShow?: boolean }) =>
      apiFetch(`/api/v1/appointments/${id}/complete`, {
        method: "POST",
        body: JSON.stringify({ noShow }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["appointments"] }),
  });
}

// ── Promemoria ────────────────────────────────────────────────
export function useSendAppointmentReminders() {
  return useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/appointments/reminders/send", { method: "POST" }),
  });
}
