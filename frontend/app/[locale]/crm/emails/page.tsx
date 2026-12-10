"use client";

import { useMemo, useState } from "react";
import { useTranslations } from "next-intl";
import { toast } from "sonner";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Checkbox } from "@/components/ui/checkbox";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle,
  DialogDescription, DialogFooter,
} from "@/components/ui/dialog";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  useEmailSequences, useCreateEmailSequence,
  useUpdateEmailSequence, useDeleteEmailSequence,
  useToggleEmailSequence, useEnrollLead,
  useEnrollmentAction,
  type EmailSequence, type SequenceStep,
} from "@/hooks/useEmailSequences";
import { useEmailOutbox } from "@/hooks/useEmailOutbox";
import { useLeads } from "@/hooks/useLeads";
import { Link } from "@/i18n/navigation";
import {
  Mail, Plus, Play, Pause, Trash2, MoreHorizontal,
  Users, Clock, CheckCircle2, Send, Loader2,
  ChevronRight, ChevronDown, Edit, UserPlus, Inbox,
} from "lucide-react";

// ── Helpers ───────────────────────────────────────────────────
function formatDate(iso: string | null) {
  if (!iso) return "—";
  try { return new Date(iso).toLocaleDateString("it-IT", { day: "2-digit", month: "short", year: "numeric" }); }
  catch { return iso; }
}

function formatDateTime(iso: string | null) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("it-IT", {
      day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
    });
  } catch { return iso; }
}

const STATUS_STYLES: Record<string, string> = {
  active: "bg-success/10 text-success",
  paused: "bg-warning/10 text-warning",
  completed: "bg-info/10 text-info",
  unsubscribed: "bg-destructive/10 text-destructive",
};

// ── Step Editor Row ───────────────────────────────────────────
function StepEditor({ step, index, onChange, onRemove, t }: {
  step: SequenceStep;
  index: number;
  onChange: (s: SequenceStep) => void;
  onRemove: () => void;
  t: ReturnType<typeof useTranslations>;
}) {
  return (
    <div className="rounded-lg border p-4 space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-full bg-primary/10 text-primary text-xs font-bold">
            {index + 1}
          </div>
          <span className="text-sm font-medium">{t("stepLabel")} {index + 1}</span>
        </div>
        <Button variant="ghost" size="icon" className="h-7 w-7 text-destructive" onClick={onRemove}>
          <Trash2 className="h-3.5 w-3.5" />
        </Button>
      </div>
      <div className="grid gap-3 sm:grid-cols-[1fr_120px]">
        <div className="space-y-1">
          <Label className="text-xs">{t("subject")}</Label>
          <Input
            value={step.subject}
            onChange={(e) => onChange({ ...step, subject: e.target.value })}
            placeholder={t("subjectPlaceholder")}
          />
        </div>
        <div className="space-y-1">
          <Label className="text-xs">{t("delayDays")}</Label>
          <Input
            type="number"
            min={0}
            max={365}
            value={step.delayDays}
            onChange={(e) => onChange({ ...step, delayDays: parseInt(e.target.value) || 0 })}
          />
        </div>
      </div>
      <div className="space-y-1">
        <Label className="text-xs">{t("bodyHtml")}</Label>
        <Textarea
          value={step.bodyHtml}
          onChange={(e) => onChange({ ...step, bodyHtml: e.target.value })}
          rows={4}
          placeholder="<p>Ciao {firstName},...</p>"
          className="font-mono text-xs"
        />
      </div>
    </div>
  );
}

// ── Sequence Card ─────────────────────────────────────────────
function SequenceCard({ seq, outboxPending, onEdit, onDelete, onToggle, onEnroll, t }: {
  seq: EmailSequence;
  outboxPending: number;
  onEdit: () => void;
  onDelete: () => void;
  onToggle: (active: boolean) => void;
  onEnroll: () => void;
  t: ReturnType<typeof useTranslations>;
}) {
  const [showEnrollments, setShowEnrollments] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const enrollAction = useEnrollmentAction();
  const stats = seq.stats;

  return (
    <Card>
      <CardContent className="p-5">
        {/* Header */}
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <h3 className="font-semibold text-base truncate">{seq.name}</h3>
              <Badge variant={seq.isActive ? "default" : "secondary"} className="text-[10px] shrink-0">
                {seq.isActive ? t("active") : t("inactive")}
              </Badge>
              <Badge variant="outline" className="text-[10px] shrink-0">
                {seq.requiresApproval === false ? t("autoSendBadge") : t("approvalBadge")}
              </Badge>
              {outboxPending > 0 && (
                <Link href="/crm/outbox" className="shrink-0">
                  <Badge className="text-[10px] gap-1 cursor-pointer">
                    <Inbox className="h-3 w-3" /> {t("outboxPending", { count: outboxPending })}
                  </Badge>
                </Link>
              )}
            </div>
            <p className="text-sm text-muted-foreground mt-0.5 line-clamp-1">{seq.description}</p>
            <div className="flex items-center gap-3 mt-2 text-xs text-muted-foreground">
              <span className="flex items-center gap-1">
                <Mail className="h-3 w-3" /> {seq.steps.length} {t("steps")}
              </span>
              <span className="flex items-center gap-1">
                <Users className="h-3 w-3" /> {stats?.total ?? seq.enrollments?.length ?? 0} {t("enrolled")}
              </span>
              <span className="flex items-center gap-1">
                <Clock className="h-3 w-3" /> {formatDate(seq.createdAt)}
              </span>
            </div>
          </div>
          <DropdownMenu>
            <DropdownMenuTrigger render={<Button variant="ghost" size="icon" className="h-8 w-8 shrink-0" />}>
              <MoreHorizontal className="h-4 w-4 text-muted-foreground" />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem onClick={onEnroll}>
                <UserPlus className="mr-2 h-4 w-4" />
                {t("enrollLead")}
              </DropdownMenuItem>
              <DropdownMenuItem onClick={onEdit}>
                <Edit className="mr-2 h-4 w-4" />
                {t("editSequence")}
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem onClick={() => onToggle(!seq.isActive)}>
                {seq.isActive ? <Pause className="mr-2 h-4 w-4" /> : <Play className="mr-2 h-4 w-4" />}
                {seq.isActive ? t("deactivate") : t("activate")}
              </DropdownMenuItem>
              {!confirmDelete ? (
                <DropdownMenuItem variant="destructive" onClick={() => setConfirmDelete(true)}>
                  <Trash2 className="mr-2 h-4 w-4" />
                  {t("delete")}
                </DropdownMenuItem>
              ) : (
                <DropdownMenuItem variant="destructive" onClick={() => { onDelete(); setConfirmDelete(false); }}>
                  <CheckCircle2 className="mr-2 h-4 w-4" />
                  {t("confirmDelete")}
                </DropdownMenuItem>
              )}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>

        {/* Stats bar */}
        {stats && stats.total > 0 && (
          <div className="mt-4 flex gap-2">
            <div className="flex-1 rounded-md bg-success/10 px-3 py-2 text-center">
              <p className="text-lg font-bold text-success">{stats.active}</p>
              <p className="text-[10px] text-muted-foreground">{t("statsActive")}</p>
            </div>
            <div className="flex-1 rounded-md bg-info/10 px-3 py-2 text-center">
              <p className="text-lg font-bold text-info">{stats.completed}</p>
              <p className="text-[10px] text-muted-foreground">{t("statsCompleted")}</p>
            </div>
            <div className="flex-1 rounded-md bg-warning/10 px-3 py-2 text-center">
              <p className="text-lg font-bold text-warning">{stats.paused}</p>
              <p className="text-[10px] text-muted-foreground">{t("statsPaused")}</p>
            </div>
            <div className="flex-1 rounded-md bg-muted px-3 py-2 text-center">
              <p className="text-lg font-bold">{stats.completionRate}%</p>
              <p className="text-[10px] text-muted-foreground">{t("statsRate")}</p>
            </div>
          </div>
        )}

        {/* Steps preview */}
        <div className="mt-4 flex items-center gap-1">
          {seq.steps.map((step, i) => (
            <div key={i} className="flex items-center">
              <div className="flex h-6 items-center rounded-full bg-primary/10 px-2 text-[10px] font-medium text-primary">
                {i + 1}
                {step.delayDays > 0 && (
                  <span className="ml-1 text-muted-foreground">+{step.delayDays}g</span>
                )}
              </div>
              {i < seq.steps.length - 1 && <ChevronRight className="h-3 w-3 text-muted-foreground/40 mx-0.5" />}
            </div>
          ))}
        </div>

        {/* Enrollments toggle */}
        {seq.enrollments && seq.enrollments.length > 0 && (
          <div className="mt-4">
            <button
              onClick={() => setShowEnrollments(!showEnrollments)}
              className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors"
            >
              {showEnrollments ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
              {seq.enrollments.length} {t("enrollments")}
            </button>
            {showEnrollments && (
              <div className="mt-2 space-y-1.5 max-h-48 overflow-y-auto">
                {seq.enrollments.map((en) => (
                  <div key={en.id} className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm">
                    <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary text-[10px] font-bold">
                      {en.leadName?.charAt(0).toUpperCase() || "?"}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs font-medium">{en.leadName || en.leadEmail}</p>
                      <p className="text-[10px] text-muted-foreground">
                        {t("stepProgress", { current: en.currentStep + 1, total: seq.steps.length })}
                        {en.status === "active" && en.nextSendAt && (
                          <> · {t("nextSend")} {formatDateTime(en.nextSendAt)}</>
                        )}
                      </p>
                    </div>
                    <Badge className={`text-[9px] ${STATUS_STYLES[en.status] || ""}`} variant="secondary">
                      {t(`status.${en.status}`)}
                    </Badge>
                    {en.status === "active" && (
                      <div className="flex gap-0.5">
                        <Button variant="ghost" size="icon" className="h-6 w-6" title={t("advanceStep")}
                          onClick={() => enrollAction.mutate({ sequenceId: seq.id, enrollmentId: en.id, action: "advance" })}>
                          <Send className="h-3 w-3" />
                        </Button>
                        <Button variant="ghost" size="icon" className="h-6 w-6" title={t("pause")}
                          onClick={() => enrollAction.mutate({ sequenceId: seq.id, enrollmentId: en.id, action: "pause" })}>
                          <Pause className="h-3 w-3" />
                        </Button>
                      </div>
                    )}
                    {en.status === "paused" && (
                      <Button variant="ghost" size="icon" className="h-6 w-6" title={t("resume")}
                        onClick={() => enrollAction.mutate({ sequenceId: seq.id, enrollmentId: en.id, action: "resume" })}>
                        <Play className="h-3 w-3" />
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

// ── Main Page ─────────────────────────────────────────────────
export default function EmailSequencesPage() {
  const t = useTranslations("emailSequences");
  const { data: sequences, isLoading } = useEmailSequences();
  const { data: outboxData } = useEmailOutbox("pending");
  const { data: leads = [] } = useLeads();
  const createSeq = useCreateEmailSequence();
  const updateSeq = useUpdateEmailSequence();
  const deleteSeq = useDeleteEmailSequence();
  const toggleSeq = useToggleEmailSequence();
  const enrollLead = useEnrollLead();

  const [editOpen, setEditOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  const [steps, setSteps] = useState<SequenceStep[]>([{ subject: "", bodyHtml: "", delayDays: 0 }]);
  const [requiresApproval, setRequiresApproval] = useState(true);
  const [enrollOpen, setEnrollOpen] = useState(false);
  const [enrollSeqId, setEnrollSeqId] = useState<string | null>(null);
  const [enrollLeadId, setEnrollLeadId] = useState("");

  // Conteggio email in outbox per sequenza (badge F14)
  const outboxBySeq = useMemo(() => {
    const map: Record<string, number> = {};
    for (const item of outboxData?.items ?? []) {
      if (item.sequenceId) map[item.sequenceId] = (map[item.sequenceId] || 0) + 1;
    }
    return map;
  }, [outboxData]);

  function openCreate() {
    setEditingId(null);
    setName("");
    setDesc("");
    setSteps([{ subject: "", bodyHtml: "", delayDays: 0 }]);
    setRequiresApproval(true);
    setEditOpen(true);
  }

  function openEdit(seq: EmailSequence) {
    setEditingId(seq.id);
    setName(seq.name);
    setDesc(seq.description);
    setSteps(seq.steps.map(s => ({ ...s })));
    setRequiresApproval(seq.requiresApproval !== false);
    setEditOpen(true);
  }

  function addStep() {
    setSteps(prev => [...prev, { subject: "", bodyHtml: "", delayDays: 3 }]);
  }

  function removeStep(index: number) {
    setSteps(prev => prev.filter((_, i) => i !== index));
  }

  function updateStep(index: number, step: SequenceStep) {
    setSteps(prev => prev.map((s, i) => i === index ? step : s));
  }

  async function handleSave() {
    const data = { name, description: desc, steps, requiresApproval };
    try {
      if (editingId) {
        await updateSeq.mutateAsync({ id: editingId, data });
      } else {
        await createSeq.mutateAsync(data);
      }
      setEditOpen(false);
    } catch (e) {
      toast.error(t("error"), { description: String(e) });
    }
  }

  async function handleEnroll() {
    if (!enrollSeqId || !enrollLeadId) return;
    try {
      await enrollLead.mutateAsync({ sequenceId: enrollSeqId, leadId: enrollLeadId });
      setEnrollOpen(false);
      setEnrollLeadId("");
    } catch (e) {
      toast.error(t("error"), { description: String(e) });
    }
  }

  return (
    <div className="flex flex-col gap-6 p-6 max-w-[1400px] mx-auto w-full">
      {/* Header */}
      <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="page-title">{t("title")}</h1>
          <p className="text-sm text-muted-foreground">{t("subtitleFull")}</p>
        </div>
        <Button size="sm" className="gap-1.5" onClick={openCreate}>
          <Plus className="h-3.5 w-3.5" />
          {t("newSequence")}
        </Button>
      </div>

      {/* Sequences list */}
      {isLoading ? (
        <div className="space-y-4">
          {[1, 2, 3].map(i => <Skeleton key={i} className="h-48 w-full rounded-xl" />)}
        </div>
      ) : !sequences?.length ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-16 gap-4">
            <Mail className="h-12 w-12 text-muted-foreground/25" />
            <div className="text-center">
              <p className="text-lg font-medium">{t("noSequences")}</p>
              <p className="text-sm text-muted-foreground mt-1">{t("noSequencesDesc")}</p>
            </div>
            <Button onClick={openCreate}>
              <Plus className="h-4 w-4 mr-1.5" />
              {t("createFirst")}
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {sequences.map((seq) => (
            <SequenceCard
              key={seq.id}
              seq={seq}
              outboxPending={outboxBySeq[seq.id] || 0}
              t={t}
              onEdit={() => openEdit(seq)}
              onDelete={() => deleteSeq.mutate(seq.id)}
              onToggle={(active) => toggleSeq.mutate({ id: seq.id, active })}
              onEnroll={() => { setEnrollSeqId(seq.id); setEnrollOpen(true); }}
            />
          ))}
        </div>
      )}

      {/* ── Create/Edit Dialog ── */}
      <Dialog open={editOpen} onOpenChange={setEditOpen}>
        <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{editingId ? t("editSequence") : t("newSequence")}</DialogTitle>
            <DialogDescription>{t("dialogDescription")}</DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="seq-name">{t("name")}</Label>
              <Input id="seq-name" value={name} onChange={(e) => setName(e.target.value)} placeholder={t("namePlaceholder")} />
            </div>
            <div className="space-y-2">
              <Label htmlFor="seq-desc">{t("description")}</Label>
              <Input id="seq-desc" value={desc} onChange={(e) => setDesc(e.target.value)} placeholder={t("descriptionPlaceholder")} />
            </div>

            {/* F14: approvazione obbligatoria vs invio automatico */}
            <div className="flex items-start gap-3 rounded-lg border p-3">
              <Checkbox
                id="seq-requires-approval"
                checked={requiresApproval}
                onCheckedChange={(v) => setRequiresApproval(v === true)}
              />
              <div className="space-y-0.5">
                <Label htmlFor="seq-requires-approval" className="text-sm font-medium">
                  {t("requiresApproval")}
                </Label>
                <p className="text-xs text-muted-foreground">{t("requiresApprovalHint")}</p>
              </div>
            </div>

            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <Label>{t("steps")}</Label>
                <Button variant="outline" size="sm" onClick={addStep}>
                  <Plus className="h-3 w-3 mr-1" /> {t("addStep")}
                </Button>
              </div>
              {steps.map((step, i) => (
                <StepEditor
                  key={i}
                  step={step}
                  index={i}
                  t={t}
                  onChange={(s) => updateStep(i, s)}
                  onRemove={() => removeStep(i)}
                />
              ))}
              {steps.length === 0 && (
                <p className="text-sm text-muted-foreground text-center py-4">{t("noSteps")}</p>
              )}
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setEditOpen(false)}>{t("cancel")}</Button>
            <Button onClick={handleSave} disabled={!name || steps.length === 0 || createSeq.isPending || updateSeq.isPending}>
              {(createSeq.isPending || updateSeq.isPending) && <Loader2 className="h-4 w-4 animate-spin mr-2" />}
              {t("save")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* ── Enroll Dialog ── */}
      <Dialog open={enrollOpen} onOpenChange={setEnrollOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("enrollTitle")}</DialogTitle>
            <DialogDescription>{t("enrollDesc")}</DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label>{t("selectLead")}</Label>
            <select
              value={enrollLeadId}
              onChange={(e) => setEnrollLeadId(e.target.value)}
              className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
            >
              <option value="">{t("selectLeadPlaceholder")}</option>
              {leads.map((lead) => (
                <option key={lead.id} value={lead.id}>
                  {lead.firstName} {lead.lastName} ({lead.email})
                </option>
              ))}
            </select>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setEnrollOpen(false)}>{t("cancel")}</Button>
            <Button onClick={handleEnroll} disabled={!enrollLeadId || enrollLead.isPending}>
              {enrollLead.isPending ? <Loader2 className="h-4 w-4 animate-spin mr-2" /> : <UserPlus className="h-4 w-4 mr-2" />}
              {t("enroll")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
