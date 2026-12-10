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
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from "@/components/ui/dialog";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import {
  useAppointments, useCreateAppointment, useUpdateAppointment,
  useCancelAppointment, useCompleteAppointment, useSendAppointmentReminders,
  type Appointment, type AppointmentInput,
} from "@/hooks/useAppointments";
import { useLeads } from "@/hooks/useLeads";
import { useUsers } from "@/hooks/useUsers";
import {
  ChevronLeft, ChevronRight, CalendarDays, Plus, Clock,
  Check, X, Video, Phone, MapPin, Loader2, CalendarClock,
} from "lucide-react";

const DAY_START = 8;
const DAY_END = 20;
const HOUR_HEIGHT = 48;
const STATUS_STYLES: Record<string, string> = {
  scheduled: "bg-info/15 text-info border-info/20",
  completed: "bg-success/15 text-success border-success/20",
  no_show: "bg-warning/15 text-warning border-warning/20",
  cancelled: "bg-destructive/10 text-destructive border-destructive/20",
};

function startOfDay(d: Date) {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate());
}
function addDays(d: Date, n: number) {
  const c = new Date(d);
  c.setDate(c.getDate() + n);
  return c;
}
function mondayOf(d: Date) {
  const c = startOfDay(d);
  const dow = (c.getDay() + 6) % 7;
  return addDays(c, -dow);
}
function fmtDateKey(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
function fmtTime(d: Date) {
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}
function fmtDayLabel(d: Date) {
  return d.toLocaleDateString("it-IT", { weekday: "short", day: "numeric", month: "short" });
}
function toInputValue(iso: string) {
  const d = new Date(iso);
  return `${fmtDateKey(d)}T${fmtTime(d)}`;
}

interface FormState {
  title: string;
  meetingType: string;
  startTime: string;
  endTime: string;
  location: string;
  assignedTo: string;
  leadId: string;
  reminderMinutesBefore: string;
  description: string;
  notes: string;
}

const EMPTY_FORM: FormState = {
  title: "", meetingType: "call", startTime: "", endTime: "",
  location: "", assignedTo: "", leadId: "", reminderMinutesBefore: "30",
  description: "", notes: "",
};

export default function AgendaPage() {
  const t = useTranslations("agenda");
  const [view, setView] = useState<"week" | "day">("week");
  const [anchor, setAnchor] = useState<Date>(new Date());
  const [editing, setEditing] = useState<Appointment | null>(null);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [ownerFilter, setOwnerFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const [dropKey, setDropKey] = useState<string | null>(null);

  const rangeStart = view === "week" ? mondayOf(anchor) : startOfDay(anchor);
  const rangeEnd = view === "week" ? addDays(rangeStart, 7) : addDays(rangeStart, 1);

  const filters = {
    assignedTo: ownerFilter !== "all" ? ownerFilter : undefined,
    status: statusFilter !== "all" ? statusFilter : undefined,
  };
  const { data, isLoading } = useAppointments(rangeStart.toISOString(), rangeEnd.toISOString(), filters);

  const nowIso = new Date().toISOString();
  const soonIso = addDays(new Date(), 7).toISOString();
  const { data: upcomingData, isLoading: upcomingLoading } = useAppointments(nowIso, soonIso, {
    status: "scheduled",
    assignedTo: filters.assignedTo,
  });

  const { data: leads } = useLeads();
  const { data: users } = useUsers();

  const createAppt = useCreateAppointment();
  const updateAppt = useUpdateAppointment();
  const cancelAppt = useCancelAppointment();
  const completeAppt = useCompleteAppointment();
  const sendReminders = useSendAppointmentReminders();

  const items = useMemo(() => data?.items ?? [], [data]);
  const upcoming = useMemo(() => (upcomingData?.items ?? []).slice(0, 8), [upcomingData]);
  const days = useMemo(
    () => (view === "week"
      ? Array.from({ length: 7 }, (_, i) => addDays(rangeStart, i))
      : [rangeStart]),
    [view, rangeStart],
  );

  const byDay = useMemo(() => {
    const map: Record<string, Appointment[]> = {};
    for (const a of items) {
      const key = fmtDateKey(new Date(a.startTime));
      (map[key] ||= []).push(a);
    }
    return map;
  }, [items]);

  const todayKey = fmtDateKey(new Date());

  const openCreate = useCallback((day: Date, hour?: number) => {
    const start = new Date(day);
    if (hour != null) start.setHours(hour, 0, 0, 0);
    const end = new Date(start.getTime() + 30 * 60 * 1000);
    setForm({
      ...EMPTY_FORM,
      startTime: toInputValue(start.toISOString()),
      endTime: toInputValue(end.toISOString()),
    });
    setEditing(null);
    setCreating(true);
  }, []);

  const openEdit = useCallback((a: Appointment) => {
    setForm({
      title: a.title,
      meetingType: a.meetingType || "call",
      startTime: toInputValue(a.startTime),
      endTime: toInputValue(a.endTime),
      location: a.location || "",
      assignedTo: a.assignedTo || "",
      leadId: a.leadId || "",
      reminderMinutesBefore: String(a.reminderMinutesBefore ?? 30),
      description: a.description || "",
      notes: a.notes || "",
    });
    setCreating(false);
    setEditing(a);
  }, []);

  const save = useCallback(async () => {
    if (!form.title.trim() || !form.startTime || !form.endTime) {
      toast.error(t("error"), { description: t("requiredFields") });
      return;
    }
    setSaving(true);
    const payload: AppointmentInput = {
      title: form.title.trim(),
      meetingType: form.meetingType,
      startTime: new Date(form.startTime).toISOString(),
      endTime: new Date(form.endTime).toISOString(),
      location: form.location || undefined,
      assignedTo: form.assignedTo || undefined,
      leadId: form.leadId || undefined,
      reminderMinutesBefore: Number(form.reminderMinutesBefore) || 0,
      description: form.description || undefined,
      notes: form.notes || undefined,
    };
    try {
      if (editing) {
        await updateAppt.mutateAsync({ id: editing.id, data: payload });
        toast.success(t("updated"));
      } else {
        await createAppt.mutateAsync(payload);
        toast.success(t("created"));
      }
      setEditing(null);
      setCreating(false);
    } catch (e) {
      toast.error(t("error"), { description: String(e) });
    } finally {
      setSaving(false);
    }
  }, [form, editing, createAppt, updateAppt, t]);

  const complete = useCallback(async (noShow = false) => {
    if (!editing) return;
    try {
      await completeAppt.mutateAsync({ id: editing.id, noShow });
      toast.success(noShow ? t("markedNoShow") : t("markedDone"));
      setEditing(null);
    } catch (e) {
      toast.error(t("error"), { description: String(e) });
    }
  }, [editing, completeAppt, t]);

  const cancel = useCallback(async () => {
    if (!editing) return;
    try {
      await cancelAppt.mutateAsync(editing.id);
      toast.success(t("cancelled"));
      setEditing(null);
    } catch (e) {
      toast.error(t("error"), { description: String(e) });
    }
  }, [editing, cancelAppt, t]);

  // ── Drag & drop: sposta l'appuntamento su un'altra fascia ──
  const handleDrop = useCallback(async (day: Date, hour: number) => {
    setDropKey(null);
    const id = draggingId;
    setDraggingId(null);
    if (!id) return;
    const appt = items.find((a) => a.id === id);
    if (!appt || appt.status !== "scheduled") return;

    const oldStart = new Date(appt.startTime);
    const oldEnd = new Date(appt.endTime);
    const newStart = new Date(day);
    newStart.setHours(hour, oldStart.getMinutes(), 0, 0);
    const durationMs = oldEnd.getTime() - oldStart.getTime();
    const newEnd = new Date(newStart.getTime() + durationMs);

    try {
      await updateAppt.mutateAsync({
        id,
        data: { startTime: newStart.toISOString(), endTime: newEnd.toISOString() },
      });
      toast.success(t("rescheduled"));
    } catch (e) {
      toast.error(t("error"), { description: String(e) });
    }
  }, [draggingId, items, updateAppt, t]);

  // ── Scorciatoie tastiera ──
  const dialogOpen = creating || !!editing;
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const target = e.target as HTMLElement | null;
      const typing = target && (
        target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable
      );
      if (typing || dialogOpen || e.metaKey || e.ctrlKey || e.altKey) return;
      switch (e.key.toLowerCase()) {
        case "n":
          e.preventDefault();
          openCreate(new Date());
          break;
        case "t":
          e.preventDefault();
          setAnchor(new Date());
          break;
        case "d":
          e.preventDefault();
          setView("day");
          break;
        case "w":
          e.preventDefault();
          setView("week");
          break;
        case "arrowleft":
          e.preventDefault();
          setAnchor((d) => addDays(d, view === "week" ? -7 : -1));
          break;
        case "arrowright":
          e.preventDefault();
          setAnchor((d) => addDays(d, view === "week" ? 7 : 1));
          break;
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [dialogOpen, openCreate, view]);

  return (
    <div className="flex flex-col gap-4 p-6 max-w-[1400px] mx-auto w-full">
      {/* Header */}
      <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="page-title">{t("title")}</h1>
          <p className="text-sm text-muted-foreground">{t("subtitle")}</p>
        </div>
        <div className="flex items-center gap-2">
          <Button size="sm" variant="outline" onClick={() => setAnchor(new Date())}>{t("today")}</Button>
          <Button size="sm" variant="outline" className="h-8 w-8 p-0"
            onClick={() => setAnchor((d) => addDays(d, view === "week" ? -7 : -1))}>
            <ChevronLeft className="h-4 w-4" />
          </Button>
          <Button size="sm" variant="outline" className="h-8 w-8 p-0"
            onClick={() => setAnchor((d) => addDays(d, view === "week" ? 7 : 1))}>
            <ChevronRight className="h-4 w-4" />
          </Button>
          <Button size="sm" variant={view === "week" ? "default" : "outline"} onClick={() => setView("week")}>
            {t("week")}
          </Button>
          <Button size="sm" variant={view === "day" ? "default" : "outline"} onClick={() => setView("day")}>
            {t("day")}
          </Button>
          <Button size="sm" variant="outline" disabled={sendReminders.isPending}
            onClick={async () => {
              const res = await sendReminders.mutateAsync();
              toast.success(t("remindersSent"), { description: `${res.sent ?? 0} / ${(res.items ?? []).length}` });
            }}>
            {t("sendReminders")}
          </Button>
          <Button size="sm" className="gap-1.5" onClick={() => openCreate(new Date())}>
            <Plus className="h-3.5 w-3.5" /> {t("new")}
          </Button>
        </div>
      </div>

      {/* Filtri + intervallo */}
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-sm font-medium">
          {fmtDayLabel(rangeStart)}
          {view === "week" && ` — ${fmtDayLabel(addDays(rangeStart, 6))}`}
        </p>
        <div className="flex items-center gap-2 ml-auto">
          <Select value={ownerFilter} onValueChange={(v) => setOwnerFilter(v ?? "all")}>
            <SelectTrigger className="h-8 w-[160px] text-xs">
              <SelectValue placeholder={t("filterOwner")} />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{t("allOwners")}</SelectItem>
              {(users ?? []).map((u) => (
                <SelectItem key={u.uid} value={u.uid}>{u.displayName || u.email}</SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Select value={statusFilter} onValueChange={(v) => setStatusFilter(v ?? "all")}>
            <SelectTrigger className="h-8 w-[150px] text-xs">
              <SelectValue placeholder={t("filterStatus")} />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{t("allStatuses")}</SelectItem>
              <SelectItem value="scheduled">{t("status.scheduled")}</SelectItem>
              <SelectItem value="completed">{t("status.completed")}</SelectItem>
              <SelectItem value="no_show">{t("status.no_show")}</SelectItem>
              <SelectItem value="cancelled">{t("status.cancelled")}</SelectItem>
            </SelectContent>
          </Select>
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-[1fr_280px] items-start">
        <div className="flex flex-col gap-4 min-w-0">
          {isLoading ? (
            <Skeleton className="h-[560px] w-full rounded-xl" />
          ) : (
            <Card>
              <CardContent className="p-0 overflow-x-auto">
                <div className="grid" style={{ gridTemplateColumns: `56px repeat(${days.length}, minmax(120px, 1fr))` }}>
                  <div className="h-10" />
                  {days.map((d) => {
                    const isToday = fmtDateKey(d) === todayKey;
                    return (
                      <div key={fmtDateKey(d)}
                        className={`h-10 flex items-center justify-center text-xs font-medium ${isToday ? "text-primary" : "text-muted-foreground"}`}>
                        {fmtDayLabel(d)}
                      </div>
                    );
                  })}

                  {/* Colonna ore + colonne giorni */}
                  <div className="relative" style={{ height: (DAY_END - DAY_START) * HOUR_HEIGHT }}>
                    {Array.from({ length: DAY_END - DAY_START }, (_, i) => (
                      <div key={i} className="h-[48px] border-t text-right pr-2 text-[10px] text-muted-foreground">
                        {String(DAY_START + i).padStart(2, "0")}:00
                      </div>
                    ))}
                  </div>
                  {days.map((d) => {
                    const key = fmtDateKey(d);
                    const list = byDay[key] ?? [];
                    const isToday = key === todayKey;
                    return (
                      <div
                        key={key}
                        className={`relative border-l ${isToday ? "bg-primary/[0.04]" : ""}`}
                        style={{ height: (DAY_END - DAY_START) * HOUR_HEIGHT }}
                      >
                        {Array.from({ length: DAY_END - DAY_START }, (_, i) => {
                          const slotKey = `${key}-${DAY_START + i}`;
                          return (
                            <button
                              key={i}
                              onClick={() => openCreate(d, DAY_START + i)}
                              onDragOver={(e) => { e.preventDefault(); e.dataTransfer.dropEffect = "move"; setDropKey(slotKey); }}
                              onDragLeave={() => setDropKey((k) => (k === slotKey ? null : k))}
                              onDrop={(e) => { e.preventDefault(); void handleDrop(d, DAY_START + i); }}
                              className={`absolute left-0 right-0 border-t transition-colors ${
                                dropKey === slotKey ? "bg-primary/15" : "hover:bg-muted/40"
                              }`}
                              style={{ top: i * HOUR_HEIGHT, height: HOUR_HEIGHT }}
                              aria-label={t("new")}
                            />
                          );
                        })}
                        {list.map((a) => {
                          const s = new Date(a.startTime);
                          const e = new Date(a.endTime);
                          const startMin = (s.getHours() - DAY_START) * 60 + s.getMinutes();
                          const durMin = Math.max(30, (e.getTime() - s.getTime()) / 60000);
                          return (
                            <button
                              key={a.id}
                              draggable={a.status === "scheduled"}
                              onDragStart={(ev) => {
                                ev.dataTransfer.setData("text/plain", a.id);
                                ev.dataTransfer.effectAllowed = "move";
                                setDraggingId(a.id);
                              }}
                              onDragEnd={() => { setDraggingId(null); setDropKey(null); }}
                              onClick={() => openEdit(a)}
                              className={`absolute left-1 right-1 overflow-hidden rounded-md border px-2 py-1 text-left text-[11px] leading-tight ${
                                STATUS_STYLES[a.status] ?? "bg-muted"
                              } ${draggingId === a.id ? "opacity-50" : ""}`}
                              style={{
                                top: (startMin / 60) * HOUR_HEIGHT,
                                height: Math.max(24, (durMin / 60) * HOUR_HEIGHT - 2),
                              }}
                            >
                              <p className="font-medium truncate">{a.title}</p>
                              <p className="truncate opacity-80">{fmtTime(s)} · {a.meetingType}</p>
                            </button>
                          );
                        })}
                      </div>
                    );
                  })}
                </div>
              </CardContent>
            </Card>
          )}

          {/* Scorciatoie + legenda */}
          <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
            <span className="flex items-center gap-1"><Phone className="h-3 w-3" /> {t("typeCall")}</span>
            <span className="flex items-center gap-1"><Video className="h-3 w-3" /> {t("typeVideo")}</span>
            <span className="flex items-center gap-1"><MapPin className="h-3 w-3" /> {t("typeInPerson")}</span>
            <span className="flex items-center gap-1"><CalendarDays className="h-3 w-3" /> {t("clickHint")}</span>
            <span className="flex items-center gap-1"><Clock className="h-3 w-3" /> {t("dragHint")}</span>
          </div>
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <kbd className="rounded border bg-muted px-1.5 py-0.5 font-mono">N</kbd> {t("new")}
            <kbd className="rounded border bg-muted px-1.5 py-0.5 font-mono">T</kbd> {t("today")}
            <kbd className="rounded border bg-muted px-1.5 py-0.5 font-mono">D</kbd>
            <kbd className="rounded border bg-muted px-1.5 py-0.5 font-mono">W</kbd> {t("day")}/{t("week")}
            <kbd className="rounded border bg-muted px-1.5 py-0.5 font-mono">←</kbd>
            <kbd className="rounded border bg-muted px-1.5 py-0.5 font-mono">→</kbd> {t("navigate")}
          </div>
        </div>

        {/* Prossimi appuntamenti */}
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-sm">
              <CalendarClock className="h-4 w-4 text-muted-foreground" /> {t("upcoming")}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-1">
            {upcomingLoading ? (
              <Skeleton className="h-32 w-full" />
            ) : !upcoming.length ? (
              <p className="text-xs text-muted-foreground">{t("upcomingEmpty")}</p>
            ) : (
              upcoming.map((a) => {
                const s = new Date(a.startTime);
                return (
                  <button
                    key={a.id}
                    onClick={() => openEdit(a)}
                    className="block w-full rounded-md px-2 py-1.5 text-left text-xs hover:bg-muted"
                  >
                    <p className="font-medium truncate">{a.title}</p>
                    <p className="text-muted-foreground">
                      {fmtDayLabel(s)} · {fmtTime(s)}
                    </p>
                  </button>
                );
              })
            )}
          </CardContent>
        </Card>
      </div>

      {/* Dialog crea / modifica */}
      <Dialog open={dialogOpen} onOpenChange={(open) => { if (!open) { setEditing(null); setCreating(false); } }}>
        <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{editing ? t("editTitle") : t("newTitle")}</DialogTitle>
          </DialogHeader>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1 sm:col-span-2">
              <Label htmlFor="agenda-title">{t("titleField")}</Label>
              <Input id="agenda-title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="agenda-start">{t("start")}</Label>
              <Input id="agenda-start" type="datetime-local" value={form.startTime}
                onChange={(e) => setForm({ ...form, startTime: e.target.value })} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="agenda-end">{t("end")}</Label>
              <Input id="agenda-end" type="datetime-local" value={form.endTime}
                onChange={(e) => setForm({ ...form, endTime: e.target.value })} />
            </div>
            <div className="space-y-1">
              <Label>{t("meetingType")}</Label>
              <Select value={form.meetingType} onValueChange={(v) => setForm({ ...form, meetingType: v ?? "call" })}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="call">{t("typeCall")}</SelectItem>
                  <SelectItem value="video">{t("typeVideo")}</SelectItem>
                  <SelectItem value="in_person">{t("typeInPerson")}</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="agenda-location">{t("location")}</Label>
              <Input id="agenda-location" value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />
            </div>
            <div className="space-y-1">
              <Label>{t("assignedTo")}</Label>
              <Select value={form.assignedTo || "none"} onValueChange={(v) => setForm({ ...form, assignedTo: !v || v === "none" ? "" : v })}>
                <SelectTrigger><SelectValue placeholder={t("selectUser")} /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">{t("selectUser")}</SelectItem>
                  {(users ?? []).map((u) => (
                    <SelectItem key={u.uid} value={u.uid}>{u.displayName || u.email}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label>{t("lead")}</Label>
              <Select value={form.leadId || "none"} onValueChange={(v) => setForm({ ...form, leadId: !v || v === "none" ? "" : v })}>
                <SelectTrigger><SelectValue placeholder={t("selectLead")} /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">{t("selectLead")}</SelectItem>
                  {(leads ?? []).map((l) => (
                    <SelectItem key={l.id} value={l.id}>
                      {l.firstName || ""} {l.lastName || ""} — {l.email}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="agenda-reminder">{t("reminder")}</Label>
              <Input id="agenda-reminder" type="number" min={0} value={form.reminderMinutesBefore}
                onChange={(e) => setForm({ ...form, reminderMinutesBefore: e.target.value })} />
            </div>
            <div className="space-y-1 sm:col-span-2">
              <Label htmlFor="agenda-description">{t("description")}</Label>
              <Textarea id="agenda-description" rows={2} value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </div>
            <div className="space-y-1 sm:col-span-2">
              <Label htmlFor="agenda-notes">{t("notes")}</Label>
              <Textarea id="agenda-notes" rows={2} value={form.notes}
                onChange={(e) => setForm({ ...form, notes: e.target.value })} />
            </div>
          </div>
          <DialogFooter className="flex-wrap gap-2">
            {editing && editing.status === "scheduled" && (
              <>
                <Button variant="outline" size="sm" className="gap-1.5" onClick={() => complete(false)} disabled={saving}>
                  <Check className="h-3.5 w-3.5" /> {t("complete")}
                </Button>
                <Button variant="outline" size="sm" className="gap-1.5" onClick={() => complete(true)} disabled={saving}>
                  {t("noShow")}
                </Button>
                <Button variant="outline" size="sm" className="gap-1.5 text-destructive" onClick={cancel} disabled={saving}>
                  <X className="h-3.5 w-3.5" /> {t("cancelAction")}
                </Button>
              </>
            )}
            <Button size="sm" onClick={save} disabled={saving}>
              {saving && <Loader2 className="h-3.5 w-3.5 animate-spin mr-1" />}
              {editing ? t("save") : t("create")}
            </Button>
          </DialogFooter>
          {editing && (
            <p className="flex items-center gap-2 text-xs text-muted-foreground">
              <Clock className="h-3 w-3" />
              <Badge className={STATUS_STYLES[editing.status]}>{t(`status.${editing.status}`)}</Badge>
              {editing.leadId && (
                <span className="flex items-center gap-1">
                  <Video className="h-3 w-3" /> lead {editing.leadId}
                </span>
              )}
            </p>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
