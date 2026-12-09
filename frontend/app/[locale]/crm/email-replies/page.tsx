"use client";

import { useMemo, useState } from "react";
import { useTranslations } from "next-intl";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Link } from "@/i18n/navigation";
import { useEmailReplies, type EmailReply, type ReplyClassification } from "@/hooks/useEmailReplies";
import {
  Mail, MailOpen, Reply, UserCheck, AlertCircle, Clock,
  Ban, Plane, Undo2, CircleHelp,
} from "lucide-react";

const CLASSES: (ReplyClassification | "all")[] = [
  "all", "interested", "objection", "not_now", "opt_out", "out_of_office", "bounce", "other",
];

const CLASS_STYLES: Record<string, string> = {
  interested: "bg-success/10 text-success",
  objection: "bg-warning/10 text-warning",
  not_now: "bg-info/10 text-info",
  opt_out: "bg-destructive/10 text-destructive",
  out_of_office: "bg-muted text-muted-foreground",
  bounce: "bg-destructive/10 text-destructive",
  other: "bg-muted text-muted-foreground",
};

const CLASS_ICONS: Record<string, typeof Mail> = {
  interested: UserCheck,
  objection: AlertCircle,
  not_now: Clock,
  opt_out: Ban,
  out_of_office: Plane,
  bounce: Undo2,
  other: CircleHelp,
};

function formatDate(iso: string) {
  try {
    return new Date(iso).toLocaleString("it-IT", {
      day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
    });
  } catch { return iso; }
}

export default function EmailRepliesPage() {
  const t = useTranslations("emailReplies");
  const [filter, setFilter] = useState<ReplyClassification | "all">("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const { data, isLoading } = useEmailReplies(
    filter === "all" ? undefined : { classification: filter },
  );
  const items = useMemo(() => data?.items ?? [], [data]);
  const selected = items.find((r) => r.id === selectedId) ?? items[0] ?? null;

  return (
    <div className="flex flex-1 flex-col gap-4 p-6 overflow-hidden max-w-[1400px] mx-auto w-full">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="page-title">{t("title")}</h1>
          <p className="text-sm text-muted-foreground">{t("subtitle")}</p>
        </div>
        <p className="text-sm text-muted-foreground">
          {t("count", { count: items.length })}
        </p>
      </div>

      {/* Filtri per classificazione */}
      <div className="flex flex-wrap gap-1.5">
        {CLASSES.map((c) => (
          <Button
            key={c}
            size="sm"
            variant={filter === c ? "default" : "outline"}
            className="h-7"
            onClick={() => { setFilter(c); setSelectedId(null); }}
          >
            {t(`class.${c}`)}
          </Button>
        ))}
      </div>

      {isLoading ? (
        <div className="grid gap-4 lg:grid-cols-[1fr_360px]">
          <Skeleton className="h-96 w-full rounded-xl" />
          <Skeleton className="h-96 w-full rounded-xl" />
        </div>
      ) : !items.length ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-16 gap-4">
            <Mail className="h-12 w-12 text-muted-foreground/25" />
            <p className="text-lg font-medium">{t("empty")}</p>
            <p className="text-sm text-muted-foreground">{t("emptyHint")}</p>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[1fr_360px] items-start">
          {/* Lista risposte */}
          <Card>
            <CardContent className="divide-y p-0">
              {items.map((r) => {
                const Icon = CLASS_ICONS[r.classification] ?? Mail;
                const active = selected?.id === r.id;
                return (
                  <button
                    key={r.id}
                    onClick={() => setSelectedId(r.id)}
                    className={`flex w-full items-start gap-3 px-4 py-3 text-left transition-colors ${
                      active ? "bg-primary/5" : "hover:bg-muted/50"
                    }`}
                  >
                    <Icon className="h-4 w-4 mt-0.5 text-muted-foreground/70 shrink-0" />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <p className={`truncate text-sm ${active ? "font-medium" : ""}`}>
                          {r.fromEmail || t("unknownSender")}
                        </p>
                        {r.needsHuman && (
                          <Badge variant="outline" className="h-5 text-[10px] text-warning border-warning/40">
                            {t("needsHuman")}
                          </Badge>
                        )}
                      </div>
                      <p className="truncate text-sm text-muted-foreground">{r.subject || t("noSubject")}</p>
                      <p className="truncate text-xs text-muted-foreground/70">{r.textSnippet}</p>
                    </div>
                    <div className="flex flex-col items-end gap-1 shrink-0">
                      <Badge className={`h-5 text-[10px] ${CLASS_STYLES[r.classification]}`}>
                        {t(`class.${r.classification}`)}
                      </Badge>
                      <span className="text-[10px] text-muted-foreground">{formatDate(r.createdAt)}</span>
                    </div>
                  </button>
                );
              })}
            </CardContent>
          </Card>

          {/* Dettaglio */}
          {selected && (
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="flex items-center gap-2 text-base">
                  <MailOpen className="h-4 w-4 text-muted-foreground" />
                  {selected.subject || t("noSubject")}
                </CardTitle>
                <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                  <Badge className={CLASS_STYLES[selected.classification]}>
                    {t(`class.${selected.classification}`)}
                  </Badge>
                  {selected.needsHuman && (
                    <Badge variant="outline" className="text-warning border-warning/40">
                      {t("needsHuman")}
                    </Badge>
                  )}
                  <span>{formatDate(selected.createdAt)}</span>
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-1 text-sm">
                  <p className="text-xs text-muted-foreground">{t("from")}</p>
                  <p className="font-medium">{selected.fromEmail || t("unknownSender")}</p>
                  {selected.leadId && (
                    <Link
                      href={`/crm/leads/${selected.leadId}`}
                      className="text-xs text-primary underline underline-offset-2"
                    >
                      {t("openLead")}
                    </Link>
                  )}
                </div>
                <div className="space-y-1 text-sm">
                  <p className="text-xs text-muted-foreground">{t("snippet")}</p>
                  <p className="whitespace-pre-wrap rounded-lg border bg-muted/30 p-3 text-sm">
                    {selected.textSnippet || t("noBody")}
                  </p>
                </div>
                <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                  <Reply className="h-3 w-3" /> {t("sequenceNote")}
                </p>
              </CardContent>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
