import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";

export interface OutboxContext {
  companyName?: string | null;
  source?: string | null;
  enrichmentSource?: string | null;
  emailStatus?: string | null;
  score?: number | null;
  painPoints?: string | null;
  timeline?: string | null;
}

export interface OutboxItem {
  id: string;
  sequenceId: string;
  enrollmentId: string;
  stepIndex: number;
  leadId?: string | null;
  to: string;
  subject: string;
  bodyHtml: string;
  status: "pending" | "approved" | "sent" | "rejected" | "cancelled";
  context: OutboxContext;
  createdAt: string;
  updatedAt: string;
  decidedAt?: string | null;
  decidedBy?: string | null;
  sentAt?: string | null;
  emailId?: string | null;
}

export interface OutboxList {
  items: OutboxItem[];
  count: number;
}

// ── List ───────────────────────────────────────────────────────
export function useEmailOutbox(status: string = "pending") {
  return useQuery({
    queryKey: ["outbox", status],
    queryFn: async () =>
      apiFetch(`/api/v1/outbox?status=${encodeURIComponent(status)}`) as Promise<OutboxList>,
    // La coda di lavoro è condivisa: si aggiorna da sola
    refetchInterval: status === "pending" ? 30_000 : false,
  });
}

// ── Edit (tasto E) ────────────────────────────────────────────
export function useEditOutboxItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, subject, bodyHtml }: { id: string; subject: string; bodyHtml: string }) =>
      apiFetch(`/api/v1/outbox/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ subject, bodyHtml }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["outbox"] }),
  });
}

// ── Approve (tasto A) ─────────────────────────────────────────
export function useApproveOutboxItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/api/v1/outbox/${id}/approve`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["outbox"] }),
  });
}

// ── Reject (tasto R) ──────────────────────────────────────────
export function useRejectOutboxItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/api/v1/outbox/${id}/reject`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["outbox"] }),
  });
}
