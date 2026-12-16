import { useQuery, keepPreviousData } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";

export interface ImportedProspect {
  id: string;
  firstName: string;
  lastName: string;
  email?: string | null;
  companyName?: string | null;
  roleTitle?: string | null;
  linkedinUrl?: string | null;
  status: string;
  tags?: string[];
  customFields?: {
    segmento?: string;
    location?: string;
    citta?: string;
    sito?: string;
    [key: string]: unknown;
  };
}

export interface ProspectsPage {
  items: ImportedProspect[];
  total: number;
  page: number;
  perPage: number;
  segments: string[];
}

export interface ProspectsFilters {
  search?: string;
  segment?: string;
}

export function useProspects(filters: ProspectsFilters, page = 1, perPage = 50) {
  return useQuery({
    queryKey: ["leads", "prospects", filters, page, perPage],
    placeholderData: keepPreviousData,
    queryFn: async () => {
      const params = new URLSearchParams();
      if (filters.search) params.set("search", filters.search);
      if (filters.segment) params.set("segment", filters.segment);
      params.set("page", String(page));
      params.set("per_page", String(perPage));
      return apiFetch(`/api/v1/leads/prospects?${params.toString()}`) as Promise<ProspectsPage>;
    },
  });
}
