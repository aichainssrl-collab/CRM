"use client";

import { useEffect, useState } from "react";
import { useLocale } from "next-intl";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import { ChevronLeft, ChevronRight, ExternalLink, Search } from "lucide-react";
import { useProspects } from "@/hooks/useProspects";

const PER_PAGE = 50;
const ALL = "__all__";

const STRINGS = {
  it: {
    title: "Prospect importati",
    description: "Contatti caricati dalle liste prospect (LinkedIn e studi). Per lavorarli aprili dalla sezione Lead.",
    search: "Cerca per nome, azienda, ruolo, città…",
    allSegments: "Tutti i segmenti",
    name: "Nome",
    company: "Azienda",
    role: "Ruolo",
    segment: "Segmento",
    location: "Località",
    status: "Stato",
    total: (n: number) => `${n} prospect`,
    range: (a: number, b: number, n: number) => `${a}–${b} di ${n}`,
    empty: "Nessun prospect con questi filtri",
    error: "Impossibile caricare i prospect",
    prev: "Precedente",
    next: "Successiva",
  },
  en: {
    title: "Imported prospects",
    description: "Contacts loaded from the prospect lists (LinkedIn and firms). Work them from the Leads section.",
    search: "Search by name, company, role, city…",
    allSegments: "All segments",
    name: "Name",
    company: "Company",
    role: "Role",
    segment: "Segment",
    location: "Location",
    status: "Status",
    total: (n: number) => `${n} prospects`,
    range: (a: number, b: number, n: number) => `${a}–${b} of ${n}`,
    empty: "No prospects match these filters",
    error: "Could not load prospects",
    prev: "Previous",
    next: "Next",
  },
};

export function ImportedProspectsCard() {
  const locale = useLocale();
  const s = locale.startsWith("it") ? STRINGS.it : STRINGS.en;

  const [draft, setDraft] = useState("");
  const [search, setSearch] = useState("");
  const [segment, setSegment] = useState<string>(ALL);
  const [page, setPage] = useState(1);

  // Debounce della ricerca testuale
  useEffect(() => {
    const id = setTimeout(() => {
      setSearch(draft.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(id);
  }, [draft]);

  const { data, isLoading, isError, isFetching } = useProspects(
    { search: search || undefined, segment: segment === ALL ? undefined : segment },
    page,
    PER_PAGE,
  );

  const total = data?.total ?? 0;
  const items = data?.items ?? [];
  const pages = Math.max(1, Math.ceil(total / PER_PAGE));
  const from = total === 0 ? 0 : (page - 1) * PER_PAGE + 1;
  const to = Math.min(page * PER_PAGE, total);

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle className="text-base">{s.title}</CardTitle>
            <CardDescription>{s.description}</CardDescription>
          </div>
          <Badge variant="secondary" data-testid="prospects-total">{s.total(total)}</Badge>
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <Input
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder={s.search}
              className="pl-8"
              aria-label={s.search}
            />
          </div>
          <Select
            value={segment}
            onValueChange={(v) => { setSegment(v ?? ALL); setPage(1); }}
          >
            <SelectTrigger className="sm:w-56" aria-label={s.segment}>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>{s.allSegments}</SelectItem>
              {(data?.segments ?? []).map((seg) => (
                <SelectItem key={seg} value={seg}>{seg}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className="rounded-md border overflow-x-auto">
          <Table className="min-w-[750px]">
            <TableHeader>
              <TableRow>
                <TableHead>{s.name}</TableHead>
                <TableHead>{s.company}</TableHead>
                <TableHead>{s.role}</TableHead>
                <TableHead>{s.segment}</TableHead>
                <TableHead>{s.location}</TableHead>
                <TableHead>LinkedIn</TableHead>
                <TableHead>{s.status}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isLoading ? (
                Array.from({ length: 5 }).map((_, i) => (
                  <TableRow key={i}>
                    <TableCell colSpan={7}><Skeleton className="h-5 w-full" /></TableCell>
                  </TableRow>
                ))
              ) : isError ? (
                <TableRow>
                  <TableCell colSpan={7} className="text-center text-destructive py-8">{s.error}</TableCell>
                </TableRow>
              ) : items.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={7} className="text-center text-muted-foreground py-8">{s.empty}</TableCell>
                </TableRow>
              ) : (
                items.map((p) => {
                  const cf = p.customFields ?? {};
                  const loc = cf.citta || cf.location || "—";
                  return (
                    <TableRow key={p.id}>
                      <TableCell className="font-medium whitespace-nowrap">
                        {[p.firstName, p.lastName].filter(Boolean).join(" ")}
                      </TableCell>
                      <TableCell className="max-w-[220px] truncate" title={p.companyName ?? ""}>
                        {p.companyName || "—"}
                      </TableCell>
                      <TableCell className="max-w-[260px] truncate" title={p.roleTitle ?? ""}>
                        {p.roleTitle || "—"}
                      </TableCell>
                      <TableCell>
                        {cf.segmento ? <Badge variant="outline">{cf.segmento}</Badge> : "—"}
                      </TableCell>
                      <TableCell className="whitespace-nowrap">{loc}</TableCell>
                      <TableCell>
                        {p.linkedinUrl ? (
                          <a
                            href={p.linkedinUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 text-primary hover:underline"
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                            Profilo
                          </a>
                        ) : "—"}
                      </TableCell>
                      <TableCell><Badge variant="secondary">{p.status}</Badge></TableCell>
                    </TableRow>
                  );
                })
              )}
            </TableBody>
          </Table>
        </div>

        <div className="flex items-center justify-between gap-2 text-sm text-muted-foreground">
          <span>{s.range(from, to, total)}{isFetching && !isLoading ? " …" : ""}</span>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page <= 1}
            >
              <ChevronLeft className="h-4 w-4" />
              {s.prev}
            </Button>
            <span>{page} / {pages}</span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setPage((p) => Math.min(pages, p + 1))}
              disabled={page >= pages}
            >
              {s.next}
              <ChevronRight className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
