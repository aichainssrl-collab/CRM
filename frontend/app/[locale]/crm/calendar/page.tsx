"use client";

import { useState, useMemo } from "react";
import { useTranslations, useLocale } from "next-intl";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useCalendarEvents, type CalendarEvent } from "@/hooks/useCalendar";
import { Link } from "@/i18n/navigation";
import {
  ChevronLeft, ChevronRight, Calendar as CalendarIcon,
  CheckSquare, Briefcase, Video, CalendarClock, Clock,
} from "lucide-react";

const TYPE_COLORS: Record<string, { dot: string; bg: string; border: string; text: string; icon: React.ElementType }> = {
  task: {
    dot: "bg-info",
    bg: "bg-info/10",
    border: "border-info/20",
    text: "text-info",
    icon: CheckSquare,
  },
  booking: {
    dot: "bg-success",
    bg: "bg-success/10",
    border: "border-success/20",
    text: "text-success",
    icon: Video,
  },
  deal: {
    dot: "bg-warning",
    bg: "bg-warning/10",
    border: "border-warning/20",
    text: "text-warning",
    icon: Briefcase,
  },
  appointment: {
    dot: "bg-primary",
    bg: "bg-primary/10",
    border: "border-primary/20",
    text: "text-primary",
    icon: CalendarIcon,
  },
};

const LEGEND: Record<string, { icon: React.ElementType; labelKey: string; dot: string }> = {
  task: { icon: CheckSquare, labelKey: "legendTask", dot: "bg-info" },
  booking: { icon: Video, labelKey: "legendDemo", dot: "bg-success" },
  deal: { icon: Briefcase, labelKey: "legendDeal", dot: "bg-warning" },
  appointment: { icon: CalendarIcon, labelKey: "legendAppointment", dot: "bg-primary" },
};

function getDaysInMonth(year: number, month: number) {
  return new Date(year, month, 0).getDate();
}

function getFirstDayOfWeek(year: number, month: number) {
  return (new Date(year, month - 1, 1).getDay() + 6) % 7;
}

function fmtTime(iso: string | null, locale: string) {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" });
  } catch {
    return "";
  }
}

export default function CalendarPage() {
  const t = useTranslations("calendar");
  const locale = useLocale();
  const today = new Date();
  const [year, setYear] = useState(today.getFullYear());
  const [month, setMonth] = useState(today.getMonth() + 1);
  const [selectedDay, setSelectedDay] = useState<number | null>(today.getDate());

  const { data: events = [], isLoading } = useCalendarEvents(year, month);

  const eventsByDay = useMemo(() => {
    const map: Record<number, CalendarEvent[]> = {};
    for (const event of events) {
      if (!event.date) continue;
      const d = new Date(event.date);
      const day = d.getDate();
      if (!map[day]) map[day] = [];
      map[day].push(event);
    }
    return map;
  }, [events]);

  const daysInMonth = getDaysInMonth(year, month);
  const firstDay = getFirstDayOfWeek(year, month);

  const monthLabel = new Date(year, month - 1, 1).toLocaleDateString(locale, { month: "long" });
  const weekdayLabels = useMemo(() => {
    return Array.from({ length: 7 }, (_, i) =>
      new Date(2026, 2, 1 + i).toLocaleDateString(locale, { weekday: "short" }),
    );
  }, [locale]);

  const prevMonth = () => {
    if (month === 1) { setMonth(12); setYear(year - 1); }
    else setMonth(month - 1);
    setSelectedDay(null);
  };

  const nextMonth = () => {
    if (month === 12) { setMonth(1); setYear(year + 1); }
    else setMonth(month + 1);
    setSelectedDay(null);
  };

  const selectedEvents = selectedDay ? (eventsByDay[selectedDay] || []) : [];
  const totalEvents = events.length;

  const badgeFor = (type: string) =>
    t(type === "task" ? "legendTask" : type === "booking" ? "legendDemo" : type === "deal" ? "legendDeal" : "legendAppointment");

  return (
    <div className="flex flex-col gap-6 p-6 max-w-[1400px] mx-auto w-full">
      {/* Header */}
      <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="page-title">{t("title")}</h1>
          <p className="text-sm text-muted-foreground">{t("subtitle")}</p>
        </div>
        <div className="flex items-center gap-2">
          {totalEvents > 0 && (
            <Badge variant="secondary" className="gap-1">
              <Clock className="h-3 w-3" />
              {totalEvents} {t("eventsCount", { count: totalEvents }).replace(/^\d+\s*/, "")}
            </Badge>
          )}
          <Link href="/crm/agenda">
            <Button variant="outline" size="sm" className="gap-1.5">
              <CalendarClock className="h-3.5 w-3.5" /> {t("goToAgenda")}
            </Button>
          </Link>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Griglia mese */}
        <div className="lg:col-span-2">
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <CalendarIcon className="h-5 w-5 text-primary" />
                  <CardTitle className="capitalize">{monthLabel} {year}</CardTitle>
                </div>
                <div className="flex gap-1">
                  <Button variant="outline" size="icon" className="h-8 w-8" onClick={prevMonth}>
                    <ChevronLeft className="h-4 w-4" />
                  </Button>
                  <Button variant="outline" size="icon" className="h-8 w-8" onClick={nextMonth}>
                    <ChevronRight className="h-4 w-4" />
                  </Button>
                </div>
              </div>
            </CardHeader>
            <CardContent>
              {isLoading ? (
                <Skeleton className="h-[400px] w-full rounded-lg" />
              ) : (
                <>
                  {/* Intestazioni giorni */}
                  <div className="grid grid-cols-7 gap-1.5 mb-2">
                    {weekdayLabels.map(d => (
                      <div key={d} className="text-center text-xs font-semibold text-muted-foreground uppercase tracking-wide py-2">
                        {d}
                      </div>
                    ))}
                  </div>

                  {/* Celle del calendario */}
                  <div className="grid grid-cols-7 gap-1.5">
                    {Array.from({ length: firstDay }).map((_, i) => (
                      <div key={`empty-${i}`} className="aspect-square rounded-lg bg-muted/10" />
                    ))}

                    {Array.from({ length: daysInMonth }).map((_, i) => {
                      const day = i + 1;
                      const isToday = day === today.getDate() && month === today.getMonth() + 1 && year === today.getFullYear();
                      const isSelected = day === selectedDay;
                      const dayEvents = eventsByDay[day] || [];
                      const hasEvents = dayEvents.length > 0;

                      return (
                        <button
                          key={day}
                          onClick={() => setSelectedDay(day)}
                          className={`aspect-square rounded-lg border p-1.5 text-left transition-all hover:border-primary/50 hover:shadow-sm ${
                            isSelected
                              ? "border-primary bg-primary/10 shadow-sm"
                              : isToday
                                ? "border-primary/50 bg-primary/5"
                                : hasEvents
                                  ? "border-border bg-card"
                                  : "border-border/40"
                          }`}
                        >
                          <div className="flex items-center justify-between">
                            <p className={`text-xs font-semibold ${
                              isToday ? "text-primary" : hasEvents ? "text-foreground" : "text-muted-foreground"
                            }`}>
                              {day}
                            </p>
                            {isToday && (
                              <div className="h-1.5 w-1.5 rounded-full bg-primary" />
                            )}
                          </div>
                          {hasEvents && (
                            <div className="mt-1 space-y-1">
                              {dayEvents.slice(0, 3).map((e, j) => {
                                const colors = TYPE_COLORS[e.type] || TYPE_COLORS.task;
                                return (
                                  <div key={j} className="flex items-center gap-1">
                                    <div className={`h-2 w-2 rounded-full shrink-0 ${colors.dot}`} />
                                    <div className={`h-1.5 rounded-full flex-1 ${colors.dot} opacity-40`} />
                                  </div>
                                );
                              })}
                              {dayEvents.length > 3 && (
                                <p className="text-xs font-medium text-muted-foreground pl-3">
                                  +{dayEvents.length - 3}
                                </p>
                              )}
                            </div>
                          )}
                        </button>
                      );
                    })}
                  </div>

                  {/* Legenda */}
                  <div className="flex flex-wrap items-center gap-4 mt-5 text-xs text-muted-foreground">
                    {Object.values(LEGEND).map((l) => (
                      <span key={l.labelKey} className="flex items-center gap-1.5">
                        <div className={`h-2.5 w-2.5 rounded-full ${l.dot}`} /> {t(l.labelKey)}
                      </span>
                    ))}
                  </div>
                </>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Dettaglio giorno selezionato */}
        <div>
          <Card>
            <CardHeader>
              <CardTitle className="text-base">
                {selectedDay ? t("selectedDay", { day: selectedDay, month: monthLabel }) : t("selectDay")}
              </CardTitle>
              <CardDescription>
                {selectedDay
                  ? t("eventsCount", { count: selectedEvents.length })
                  : t("clickDay")}
              </CardDescription>
            </CardHeader>
            <CardContent>
              {selectedDay && selectedEvents.length === 0 ? (
                <div className="flex flex-col items-center justify-center py-10 gap-3 text-muted-foreground">
                  <div className="h-16 w-16 rounded-full bg-muted/30 flex items-center justify-center">
                    <CalendarIcon className="h-8 w-8 text-muted-foreground/40" />
                  </div>
                  <p className="text-sm font-medium">{t("noEvents")}</p>
                  <p className="text-xs text-muted-foreground/60">{t("clickDay")}</p>
                </div>
              ) : selectedEvents.length > 0 ? (
                <div className="space-y-2.5">
                  {selectedEvents.map((event) => {
                    const colors = TYPE_COLORS[event.type] || TYPE_COLORS.task;
                    const Icon = colors.icon;
                    const time = fmtTime(event.date, locale);
                    const row = (
                      <div
                        className={`flex items-start gap-3 rounded-xl border p-3.5 transition-all hover:shadow-sm ${colors.bg} ${colors.border}`}
                      >
                        <div className={`h-8 w-8 rounded-lg flex items-center justify-center shrink-0 ${colors.dot}`}>
                          <Icon className="h-4 w-4 text-white" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className={`text-sm font-semibold leading-tight ${colors.text}`}>{event.title}</p>
                          <div className="flex flex-wrap items-center gap-2 mt-1.5">
                            <Badge variant="secondary" className={`text-xs font-medium ${colors.text} ${colors.bg} ${colors.border}`}>
                              {badgeFor(event.type)}
                            </Badge>
                            {time && (
                              <span className="text-xs text-muted-foreground flex items-center gap-0.5">
                                <Clock className="h-2.5 w-2.5" /> {time}
                              </span>
                            )}
                            {event.timeSlot && (
                              <span className="text-xs text-muted-foreground">{event.timeSlot}</span>
                            )}
                            {event.value != null && (
                              <span className="text-xs font-bold text-foreground">€{event.value.toLocaleString()}</span>
                            )}
                          </div>
                        </div>
                      </div>
                    );
                    if (event.type === "appointment") {
                      return <Link key={event.id} href="/crm/agenda">{row}</Link>;
                    }
                    if (event.type === "task") {
                      return <Link key={event.id} href="/crm/tasks">{row}</Link>;
                    }
                    return <div key={event.id}>{row}</div>;
                  })}
                </div>
              ) : (
                <div className="flex flex-col items-center justify-center py-10 gap-3 text-muted-foreground">
                  <div className="h-16 w-16 rounded-full bg-muted/30 flex items-center justify-center">
                    <CalendarIcon className="h-8 w-8 text-muted-foreground/40" />
                  </div>
                  <p className="text-sm font-medium">{t("noDay")}</p>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
