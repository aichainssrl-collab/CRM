import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";

export interface DeliverabilityStatus {
  suspended: boolean;
  rate: number;
  total: number;
  bounced: number;
}

export interface SchedulerJobStatus {
  job: string;
  interval: number;
  nextRunAt?: string | null;
  lastRunAt?: string | null;
  lastStatus?: string | null;
  lastResult?: unknown;
  lastError?: string | null;
  runs: number;
}

// ── Stato invii email (F2: bounce rate, sospensione marketing) ──
export function useDeliverabilityStatus() {
  return useQuery({
    queryKey: ["deliverability"],
    queryFn: async () =>
      apiFetch("/api/v1/bounces/status") as Promise<DeliverabilityStatus>,
  });
}

export function useResumeMarketing() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch("/api/v1/bounces/resume", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["deliverability"] }),
  });
}

// ── Scheduler (P13): stato dei job periodici — solo admin ──
export function useSchedulerStatus() {
  return useQuery({
    queryKey: ["scheduler-status"],
    queryFn: async () =>
      apiFetch("/api/v1/admin/scheduler") as Promise<{ jobs: SchedulerJobStatus[] }>,
    retry: false,
  });
}
