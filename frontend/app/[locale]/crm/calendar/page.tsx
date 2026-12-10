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
  CheckSquare, Briefcase, Video, CalendarClock,
} from "lucide-react";

const TYPE_STYLES: Record<string, string> = {
  task: "bg-info/15 text-info border-info/20",
  booking: "bg-success/15 text-success border-success/20",
  deal: "bg-warning/15 text-warning border-warning/20",
  appointment: "bg-primary/15 text-primary border-primary/20",
};

const TYPE_ICONS: Record<string, React.ElementType> = {
  task: CheckSquare,
  booking: Video,
  deal: Briefcase,
  appointment: CalendarIcon,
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
  // 0 = Monday, 6 = Sunday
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

  // Raggruppa gli eventi per giorno del mese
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
    // Domenica 2026-03-01 come riferimento per i nomi dei giorni (Lun→Dom)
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
        <Link href="/crm/agenda">
          <Button variant="outline" size="sm" className="gap-1.5">
            <CalendarClock className="h-3.5 w-3.5" /> {t("goToAgenda")}
          </Button>
        </Link>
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
                  <div className="grid grid-cols-7 gap-1 mb-1">
                    {weekdayLabels.map(d => (
                      <div key={d} className="text-center text-xs font-medium text-muted-foreground py-2">
                        {d}
                      </div>
                    ))}
                  </div>

                  {/* Celle del calendario */}
                  <div className="grid grid-cols-7 gap-1">
                    {Array.from({ length: firstDay }).map((_, i) => (
                      <div key={`empty-${i}`} className="aspect-square rounded-md bg-muted/20" />
                    ))}

                    {Array.from({ length: daysInMonth }).map((_, i) => {
                      const day = i + 1;
                      const isToday = day === today.getDate() && month === today.getMonth() + 1 && year === today.getFullYear();
                      const isSelected = day === selectedDay;
                      const dayEvents = eventsByDay[day] || [];

                      return (
                        <button
                          key={day}
                          onClick={() => setSelectedDay(day)}
                          className={`aspect-square rounded-md border p-1 text-left transition-all hover:border-primary/50 ${
                            isSelected
                              ? "border-primary bg-primary/5"
                              : isToday
                                ? "border-primary/40 bg-primary/5"
                                : "border-border/50"
                          }`}
                        >
                          <p className={`text-xs font-medium ${isToday ? "text-primary" : ""}`}>
                            {day}
                          </p>
                          {dayEvents.length > 0 && (
                            <div className="mt-0.5 space-y-0.5">
                              {dayEvents.slice(0, 2).map((e, j) => (
                                <div
                                  key={j}
                                  className={`h-1 rounded-full ${TYPE_STYLES[e.type] || "bg-muted"}`}
                                  style={{ width: "80%" }}
                                />
                              ))}
                              {dayEvents.length > 2 && (
                                <p className="text-[8px] text-muted-foreground">+{dayEvents.length - 2}</p>
                              )}
                            </div>
                          )}
                        </button>
                      );
                    })}
                  </div>

                  {/* Legenda */}
                  <div className="flex flex-wrap items-center gap-4 mt-4 text-xs text-muted-foreground">
                    {Object.values(LEGEND).map((l) => (
                      <span key={l.labelKey} className="flex items-center gap-1.5">
                        <div className={`h-2 w-2 rounded-full ${l.dot}`} /> {t(l.labelKey)}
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
                <div className="flex flex-col items-center justify-center py-8 gap-2 text-muted-foreground">
                  <CalendarIcon className="h-8 w-8 text-muted-foreground/30" />
                  <p className="text-xs">{t("noEvents")}</p>
                </div>
              ) : selectedEvents.length > 0 ? (
                <div className="space-y-2">
                  {selectedEvents.map((event) => {
                    const Icon = TYPE_ICONS[event.type] || CalendarIcon;
                    const time = fmtTime(event.date, locale);
                    const row = (
                      <div
                        className={`flex items-start gap-2.5 rounded-lg border p-3 ${TYPE_STYLES[event.type] || ""}`}
                      >
                        <Icon className="h-4 w-4 mt-0.5 shrink-0" />
                        <div className="min-w-0">
                          <p className="text-sm font-medium">{event.title}</p>
                          <div className="flex items-center gap-2 mt-1">
                            <Badge variant="secondary" className="text-[9px]">
                              {badgeFor(event.type)}
                            </Badge>
                            {time && (
                              <span className="text-[10px] text-muted-foreground">{time}</span>
                            )}
                            {event.timeSlot && (
                              <span className="text-[10px] text-muted-foreground">{event.timeSlot}</span>
                            )}
                            {event.value != null && (
                              <span className="text-[10px] font-medium">€{event.value.toLocaleString()}</span>
                            )}
                          </div>
                        </div>
                      </div>
                    );
                    // Appuntamenti e task portano alle rispettive pagine di gestione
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
                <div className="flex flex-col items-center justify-center py-8 gap-2 text-muted-foreground">
                  <CalendarIcon className="h-8 w-8 text-muted-foreground/30" />
                  <p className="text-xs">{t("noDay")}</p>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
