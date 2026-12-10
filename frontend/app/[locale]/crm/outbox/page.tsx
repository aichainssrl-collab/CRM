"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useTranslations } from "next-intl";
import { toast } from "sonner";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useEmailOutbox,
  useEditOutboxItem,
  useApproveOutboxItem,
  useRejectOutboxItem,
  type OutboxItem,
} from "@/hooks/useEmailOutbox";
import { useEmailSequences } from "@/hooks/useEmailSequences";
import { Link } from "@/i18n/navigation";
import {
  Send, Check, X, Pencil, ChevronUp, ChevronDown,
  Building2, Globe, ShieldCheck, Activity, Clock, Inbox,
} from "lucide-react";

const STATUS_TABS = ["pending", "sent", "rejected", "cancelled"] as const;

function formatDate(iso: string | null | undefined) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("it-IT", {
      day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
    });
  } catch { return iso; }
}

// ── Pannello contesto lead (F14: azienda, fonte, verifica, segnali) ──
function LeadContextPanel({ item, sequenceName, stepTotal, t }: {
  item: OutboxItem;
  sequenceName?: string;
  stepTotal?: number;
  t: ReturnType<typeof useTranslations>;
}) {
  const ctx = item.context || {};
  const rows = [
    { icon: Building2, label: t("company"), value: ctx.companyName },
    { icon: Globe, label: t("source"), value: ctx.source },
    { icon: Globe, label: t("enrichmentSource"), value: ctx.enrichmentSource },
    { icon: ShieldCheck, label: t("emailStatus"), value: ctx.emailStatus },
    { icon: Activity, label: t("score"), value: ctx.score != null ? String(ctx.score) : null },
    { icon: Activity, label: t("painPoints"), value: ctx.painPoints },
    { icon: Clock, label: t("timeline"), value: ctx.timeline },
  ];
  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-sm">{t("leadContext")}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="text-sm">
          <p className="font-medium">{item.to}</p>
          <p className="text-xs text-muted-foreground">
            {sequenceName ? `${sequenceName} · ` : ""}
            {stepTotal
              ? t("stepOf", { current: item.stepIndex + 1, total: stepTotal })
              : `${t("step")} ${item.stepIndex + 1}`}
          </p>
          {item.leadId && (
            <Link href={`/crm/leads/${item.leadId}`} className="text-xs text-primary underline underline-offset-2">
              {t("openLead")}
            </Link>
          )}
        </div>
        {rows.map((r) => (
          <div key={r.label} className="flex items-start gap-2 text-sm">
            <r.icon className="h-3.5 w-3.5 mt-0.5 text-muted-foreground/60 shrink-0" />
            <div className="min-w-0">
              <p className="text-xs text-muted-foreground">{r.label}</p>
              <p className="truncate">{r.value || "—"}</p>
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

export default function OutboxPage() {
  const t = useTranslations("emailOutbox");
  const [status, setStatus] = useState<string>("pending");
  const [index, setIndex] = useState(0);
  const [editing, setEditing] = useState(false);
  const [draftSubject, setDraftSubject] = useState("");
  const [draftBody, setDraftBody] = useState("");

  const { data, isLoading } = useEmailOutbox(status);
  const { data: sequences } = useEmailSequences();
  const seqById = useMemo(() => {
    const map: Record<string, { name: string; steps: unknown[] }> = {};
    for (const s of sequences ?? []) map[s.id] = { name: s.name, steps: s.steps ?? [] };
    return map;
  }, [sequences]);
  const editItem = useEditOutboxItem();
  const approveItem = useApproveOutboxItem();
  const rejectItem = useRejectOutboxItem();

  const items = useMemo(() => data?.items ?? [], [data]);
  const total = items.length;
  const current = items[Math.min(index, total - 1)];
  const busy = editItem.isPending || approveItem.isPending || rejectItem.isPending;

  // Tenerlo dentro l'intervallo quando la lista cambia (es. dopo una decisione).
  useEffect(() => {
    if (index > 0 && index >= total) setIndex(Math.max(total - 1, 0));
  }, [total, index]);

  const openEditor = useCallback(() => {
    if (!current || current.status !== "pending") return;
    setDraftSubject(current.subject);
    setDraftBody(current.bodyHtml);
    setEditing(true);
  }, [current]);

  const approve = useCallback(async () => {
    if (!current || current.status !== "pending" || busy) return;
    try {
      await approveItem.mutateAsync(current.id);
      toast.success(t("approved"));
      setEditing(false);
    } catch (e) {
      toast.error(t("error"), { description: String(e) });
    }
  }, [current, busy, approveItem, t]);

  const reject = useCallback(async () => {
    if (!current || current.status !== "pending" || busy) return;
    try {
      await rejectItem.mutateAsync(current.id);
      toast.success(t("rejected"));
      setEditing(false);
    } catch (e) {
      toast.error(t("error"), { description: String(e) });
    }
  }, [current, busy, rejectItem, t]);

  const saveEdit = useCallback(async () => {
    if (!current || busy) return;
    try {
      await editItem.mutateAsync({ id: current.id, subject: draftSubject, bodyHtml: draftBody });
      toast.success(t("saved"));
      setEditing(false);
    } catch (e) {
      toast.error(t("error"), { description: String(e) });
    }
  }, [current, busy, editItem, draftSubject, draftBody, t]);

  // ── Scorciatoie A/E/R/J/K (F14) ─────────────────────────────
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const target = e.target as HTMLElement | null;
      const typing = target && (
        target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable
      );
      if (typing) {
        if (e.key === "Escape") setEditing(false);
        return;
      }
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      switch (e.key.toLowerCase()) {
        case "a":
          e.preventDefault();
          void approve();
          break;
        case "r":
          e.preventDefault();
          void reject();
          break;
        case "e":
          e.preventDefault();
          openEditor();
          break;
        case "j":
          e.preventDefault();
          setEditing(false);
          setIndex((i) => Math.min(i + 1, Math.max(total - 1, 0)));
          break;
        case "k":
          e.preventDefault();
          setEditing(false);
          setIndex((i) => Math.max(i - 1, 0));
          break;
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [approve, reject, openEditor, total]);

  return (
    <div className="flex flex-col gap-4 p-6 max-w-[1400px] mx-auto w-full">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="page-title">{t("title")}</h1>
          <p className="text-sm text-muted-foreground">{t("subtitle")}</p>
        </div>
        <div className="flex items-center gap-2">
          {STATUS_TABS.map((s) => (
            <Button
              key={s}
              size="sm"
              variant={status === s ? "default" : "outline"}
              onClick={() => { setStatus(s); setIndex(0); setEditing(false); }}
            >
              {t(`status.${s}`)}
            </Button>
          ))}
        </div>
      </div>

      {/* Barra scorciatoie + posizione */}
      <div className="flex items-center justify-between rounded-lg border bg-card px-4 py-2 text-xs text-muted-foreground">
        <div className="flex items-center gap-3">
          <kbd className="rounded border bg-muted px-1.5 py-0.5 font-mono">A</kbd> {t("approve")}
          <kbd className="rounded border bg-muted px-1.5 py-0.5 font-mono">E</kbd> {t("edit")}
          <kbd className="rounded border bg-muted px-1.5 py-0.5 font-mono">R</kbd> {t("reject")}
          <kbd className="rounded border bg-muted px-1.5 py-0.5 font-mono">J</kbd>
          <kbd className="rounded border bg-muted px-1.5 py-0.5 font-mono">K</kbd> {t("navigate")}
        </div>
        <div className="flex items-center gap-1">
          <Button size="icon" variant="ghost" className="h-7 w-7" onClick={() => setIndex((i) => Math.max(i - 1, 0))}>
            <ChevronUp className="h-4 w-4" />
          </Button>
          <span className="tabular-nums">{total ? index + 1 : 0} / {total}</span>
          <Button size="icon" variant="ghost" className="h-7 w-7" onClick={() => setIndex((i) => Math.min(i + 1, Math.max(total - 1, 0)))}>
            <ChevronDown className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {isLoading ? (
        <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
          <Skeleton className="h-96 w-full rounded-xl" />
          <Skeleton className="h-96 w-full rounded-xl" />
        </div>
      ) : !current ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-16 gap-4">
            <Inbox className="h-12 w-12 text-muted-foreground/25" />
            <p className="text-lg font-medium">{t("empty")}</p>
            <p className="text-sm text-muted-foreground">{t("emptyHint")}</p>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
          <Card>
            <CardHeader className="pb-3">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0 space-y-1">
                  {editing ? (
                    <div className="space-y-2">
                      <Label htmlFor="outbox-subject" className="text-xs">{t("subject")}</Label>
                      <Input id="outbox-subject" value={draftSubject} onChange={(e) => setDraftSubject(e.target.value)} />
                    </div>
                  ) : (
                    <CardTitle className="text-base">{current.subject}</CardTitle>
                  )}
                  <p className="text-xs text-muted-foreground">
                    {t("to")}: {current.to} · {t("created")} {formatDate(current.createdAt)}
                  </p>
                </div>
                <Badge variant={current.status === "pending" ? "default" : "secondary"}>
                  {t(`status.${current.status}`)}
                </Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              {editing ? (
                <div className="space-y-2">
                  <Label htmlFor="outbox-body" className="text-xs">{t("bodyHtml")}</Label>
                  <Textarea
                    id="outbox-body"
                    value={draftBody}
                    onChange={(e) => setDraftBody(e.target.value)}
                    rows={16}
                    className="font-mono text-xs"
                  />
                  <div className="flex gap-2">
                    <Button size="sm" onClick={saveEdit} disabled={busy}>
                      {t("save")}
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => setEditing(false)}>
                      {t("cancel")}
                    </Button>
                  </div>
                </div>
              ) : (
                <iframe
                  sandbox=""
                  title={current.subject}
                  srcDoc={current.bodyHtml}
                  className="h-80 w-full rounded-lg border bg-white"
                />
              )}

              {current.status === "pending" && !editing && (
                <div className="flex gap-2">
                  <Button size="sm" className="gap-1.5" onClick={approve} disabled={busy}>
                    <Check className="h-3.5 w-3.5" /> {t("approve")}
                  </Button>
                  <Button size="sm" variant="outline" className="gap-1.5" onClick={openEditor} disabled={busy}>
                    <Pencil className="h-3.5 w-3.5" /> {t("edit")}
                  </Button>
                  <Button size="sm" variant="outline" className="gap-1.5 text-destructive" onClick={reject} disabled={busy}>
                    <X className="h-3.5 w-3.5" /> {t("reject")}
                  </Button>
                </div>
              )}
            </CardContent>
          </Card>

          <div className="space-y-4">
            <LeadContextPanel
              item={current}
              sequenceName={seqById[current.sequenceId]?.name}
              stepTotal={seqById[current.sequenceId]?.steps?.length}
              t={t}
            />
            {current.status !== "pending" && (
              <Card>
                <CardHeader className="pb-3">
                  <CardTitle className="text-sm">{t("decision")}</CardTitle>
                </CardHeader>
                <CardContent className="space-y-1.5 text-sm">
                  <p>
                    <span className="text-xs text-muted-foreground">{t("decidedAt")}: </span>
                    {formatDate(current.decidedAt)}
                  </p>
                  {current.decidedBy && (
                    <p>
                      <span className="text-xs text-muted-foreground">{t("decidedBy")}: </span>
                      {current.decidedBy}
                    </p>
                  )}
                  {current.sentAt && (
                    <p>
                      <span className="text-xs text-muted-foreground">{t("sentAt")}: </span>
                      {formatDate(current.sentAt)}
                    </p>
                  )}
                  {current.emailId && (
                    <p className="truncate">
                      <span className="text-xs text-muted-foreground">ID: </span>
                      {current.emailId}
                    </p>
                  )}
                </CardContent>
              </Card>
            )}
            {status === "pending" && total > 1 && (
              <Card>
                <CardContent className="py-4 space-y-2">
                  <p className="text-xs font-medium text-muted-foreground">{t("queue")}</p>
                  {items.slice(0, 8).map((it, i) => (
                    <button
                      key={it.id}
                      onClick={() => { setIndex(i); setEditing(false); }}
                      className={`block w-full truncate rounded-md px-2 py-1.5 text-left text-xs ${
                        i === index ? "bg-primary/10 text-primary font-medium" : "hover:bg-muted"
                      }`}
                    >
                      {it.to} — {it.subject}
                    </button>
                  ))}
                </CardContent>
              </Card>
            )}
            <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <Send className="h-3 w-3" /> {t("chokeNote")}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
