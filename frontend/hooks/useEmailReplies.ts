import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";

export type ReplyClassification =
  | "interested"
  | "objection"
  | "not_now"
  | "opt_out"
  | "out_of_office"
  | "bounce"
  | "other";

export interface EmailReply {
  id: string;
  emailId?: string | null;
  messageId?: string | null;
  leadId?: string | null;
  fromEmail?: string | null;
  to: string[];
  subject: string;
  textSnippet: string;
  classification: ReplyClassification;
  needsHuman: boolean;
  source: string;
  createdAt: string;
}

export interface ReplyList {
  items: EmailReply[];
  count: number;
}

// ── List ───────────────────────────────────────────────────────
export function useEmailReplies(filters?: { classification?: string; leadId?: string }) {
  const params = new URLSearchParams();
  if (filters?.classification) params.set("classification", filters.classification);
  if (filters?.leadId) params.set("leadId", filters.leadId);
  const qs = params.toString();
  return useQuery({
    queryKey: ["email-replies", filters?.classification ?? "", filters?.leadId ?? ""],
    queryFn: async () =>
      apiFetch(`/api/v1/email-replies${qs ? `?${qs}` : ""}`) as Promise<ReplyList>,
  });
}
