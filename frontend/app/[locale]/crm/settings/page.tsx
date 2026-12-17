"use client";

import { useState, useEffect, useRef } from "react";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { toast } from "sonner";
import { useCurrentUser, useUpdateUser } from "@/hooks/useUsers";
import { useAuth } from "@/hooks/useAuth";
import { User, Bell, Shield, Plug, Loader2 } from "lucide-react";
import { updateProfile } from "firebase/auth";
import { auth } from "@/lib/firebase";
import { getAuthToken } from "@/lib/auth";
import { LlmSettingsForm } from "@/components/crm/LlmSettingsForm";
import {
  EmailAuthProvider, reauthenticateWithCredential, updatePassword,
  sendPasswordResetEmail,
} from "firebase/auth";
import {
  useDeliverabilityStatus, useResumeMarketing, useSchedulerStatus,
} from "@/hooks/useSystemStatus";
import { AgentSettingsForm } from "@/components/crm/AgentSettingsForm";
import { AgentSkillsManager } from "@/components/crm/AgentSkillsManager";
import { AgentGoalsManager } from "@/components/crm/AgentGoalsManager";
import { McpSettingsCard } from "@/components/crm/McpSettingsCard";
import { Bot, Sparkles, Target, Server } from "lucide-react";

export default function SettingsPage() {
  const t = useTranslations("settings");
  const { data: currentUser } = useCurrentUser();
  const { user: firebaseUser } = useAuth();
  const updateUser = useUpdateUser();
  const [activeTab, setActiveTab] = useState("profile");
  const [avatarUploading, setAvatarUploading] = useState(false);
  const [avatarURL, setAvatarURL] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Sicurezza: cambio password
  const [currentPw, setCurrentPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [confirmPw, setConfirmPw] = useState("");
  const [pwSaving, setPwSaving] = useState(false);

  // Integrazioni: stato invii email e scheduler
  const { data: deliverability } = useDeliverabilityStatus();
  const resumeMarketing = useResumeMarketing();
  const { data: scheduler } = useSchedulerStatus();

  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");

  const NAV_ITEMS = [
    { label: t("profile"), icon: User, id: "profile" },
    { label: t("agentConfig"), icon: Bot, id: "agent" },
    { label: t("agentSkillsNav"), icon: Sparkles, id: "skills" },
    { label: t("agentGoalsNav"), icon: Target, id: "goals" },
    { label: t("notifications"), icon: Bell, id: "notifications" },
    { label: t("security"), icon: Shield, id: "security" },
    { label: t("integrations"), icon: Plug, id: "integrations" },
    { label: "MCP", icon: Server, id: "mcp" },
  ];

  useEffect(() => {
    if (currentUser?.displayName) {
      const parts = currentUser.displayName.split(" ");
      setFirstName(parts[0] ?? "");
      setLastName(parts.slice(1).join(" "));
    }
  }, [currentUser]);

  useEffect(() => {
    const url = firebaseUser?.photoURL ?? null;
    const isBackendUrl = url && (url.includes("localhost:8088") || url.includes("/api/v1/"));
    setAvatarURL(isBackendUrl ? null : url);
  }, [firebaseUser]);

  async function handleAvatarUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !auth.currentUser) return;
    if (file.size > 1 * 1024 * 1024) {
      toast.error(t("avatarTooLarge"));
      return;
    }
    setAvatarUploading(true);
    try {
      const token = await getAuthToken();
      const formData = new FormData();
      formData.append("file", file);
      const res = await fetch(
        "/api/v1/users/me/avatar",
        { method: "POST", headers: { Authorization: `Bearer ${token}` }, body: formData }
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail ?? t("avatarError"));
      }
      const { photoURL } = await res.json();
      await updateProfile(auth.currentUser, { photoURL });
      setAvatarURL(photoURL);
      toast.success(t("avatarUpdated"));
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : t("avatarError"));
    } finally {
      setAvatarUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function handleAvatarRemove() {
    if (!auth.currentUser) return;
    setAvatarUploading(true);
    try {
      await updateProfile(auth.currentUser, { photoURL: null });
      setAvatarURL(null);
      toast.success(t("avatarRemoved"));
    } catch {
      toast.error(t("avatarRemoveError"));
    } finally {
      setAvatarUploading(false);
    }
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!currentUser?.uid) return;
    const displayName = [firstName, lastName].filter(Boolean).join(" ");
    try {
      await updateUser.mutateAsync({ uid: currentUser.uid, data: { displayName } });
      toast.success(t("profileSaved"));
    } catch (error) {
      toast.error(t("profileSaveError"), { description: error instanceof Error ? error.message : String(error) });
    }
  }

  function handleDiscard() {
    if (currentUser?.displayName) {
      const parts = currentUser.displayName.split(" ");
      setFirstName(parts[0] ?? "");
      setLastName(parts.slice(1).join(" "));
    } else {
      setFirstName("");
      setLastName("");
    }
  }

  const initials = [firstName[0], lastName[0]].filter(Boolean).join("").toUpperCase() || "??";

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    if (!auth.currentUser?.email) return;
    if (newPw.length < 6) {
      toast.error(t("securityForm.newPwTooShort"));
      return;
    }
    if (newPw !== confirmPw) {
      toast.error(t("securityForm.pwMismatch"));
      return;
    }
    setPwSaving(true);
    try {
      const cred = EmailAuthProvider.credential(auth.currentUser.email, currentPw);
      await reauthenticateWithCredential(auth.currentUser, cred);
      await updatePassword(auth.currentUser, newPw);
      toast.success(t("securityForm.pwChanged"));
      setCurrentPw("");
      setNewPw("");
      setConfirmPw("");
    } catch (err) {
      const code = (err as { code?: string }).code || "";
      toast.error(t("securityForm.pwError"), {
        description: code === "auth/wrong-password" || code === "auth/invalid-credential"
          ? t("securityForm.wrongCurrent")
          : String(err),
      });
    } finally {
      setPwSaving(false);
    }
  }

  async function handleSendReset() {
    if (!auth.currentUser?.email) return;
    try {
      await sendPasswordResetEmail(auth, auth.currentUser.email);
      toast.success(t("securityForm.resetSent"));
    } catch (err) {
      toast.error(t("securityForm.pwError"), { description: String(err) });
    }
  }

  return (
    <div className="flex flex-col gap-6 p-6 max-w-[1400px] mx-auto w-full">
      <div>
        <h1 className="page-title">{t("title")}</h1>
        <p className="text-sm text-muted-foreground">{t("subtitle")}</p>
      </div>

      <Tabs value={activeTab} onValueChange={(v) => v && setActiveTab(v)} orientation="vertical" className="flex flex-col md:flex-row gap-6 items-start">
        {/* Sidebar nav */}
        <TabsList variant="line" className="w-full md:w-52 shrink-0 flex-col h-auto gap-0.5 bg-transparent p-0">
          {NAV_ITEMS.map((item) => (
            <TabsTrigger
              key={item.id}
              value={item.id}
              className="w-full justify-start gap-3 px-3 py-2 text-sm rounded-md data-active:bg-primary/10 data-active:text-primary"
            >
              <item.icon className="h-4 w-4 shrink-0" />
              {item.label}
            </TabsTrigger>
          ))}
        </TabsList>

        {/* Content */}
        <div className="flex-1 min-w-0">
          <TabsContent value="profile">
            <Card>
              <CardHeader>
                <CardTitle>{t("profile")}</CardTitle>
                <CardDescription>
                  {t("profileDesc")}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                {/* Avatar */}
                <div className="flex items-center gap-4">
                  <Avatar className="h-16 w-16">
                    <AvatarImage src={avatarURL ?? ""} />
                    <AvatarFallback className="text-lg">{initials}</AvatarFallback>
                  </Avatar>
                  <div className="space-y-1">
                    <div className="flex gap-2">
                      <input
                        ref={fileInputRef}
                        type="file"
                        accept="image/jpeg,image/png,image/gif"
                        className="hidden"
                        onChange={handleAvatarUpload}
                      />
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={avatarUploading}
                        onClick={() => fileInputRef.current?.click()}
                      >
                        {avatarUploading ? <Loader2 className="h-3 w-3 animate-spin mr-1" /> : null}
                        {t("uploadAvatar")}
                      </Button>
                      {avatarURL && (
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          className="text-muted-foreground"
                          disabled={avatarUploading}
                          onClick={handleAvatarRemove}
                        >
                          {t("remove")}
                        </Button>
                      )}
                    </div>
                    <p className="text-xs text-muted-foreground">{t("avatarHint")}</p>
                  </div>
                </div>

                <Separator />

                <form onSubmit={handleSave} className="space-y-4">
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div className="space-y-2">
                      <Label htmlFor="firstName">{t("firstName")}</Label>
                      <Input
                        id="firstName"
                        value={firstName}
                        onChange={(e) => setFirstName(e.target.value)}
                        placeholder="Mario"
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="lastName">{t("lastName")}</Label>
                      <Input
                        id="lastName"
                        value={lastName}
                        onChange={(e) => setLastName(e.target.value)}
                        placeholder="Rossi"
                      />
                    </div>
                  </div>

                  <div className="space-y-2">
                    <Label htmlFor="email">{t("emailLabel")}</Label>
                    <Input
                      id="email"
                      type="email"
                      disabled
                      value={currentUser?.email ?? ""}
                    />
                    <p className="text-xs text-muted-foreground">
                      {t("emailHint")}
                    </p>
                  </div>

                  <div className="space-y-2">
                    <Label htmlFor="timezone">{t("timezone")}</Label>
                    <Select defaultValue="gmt+1">
                      <SelectTrigger id="timezone">
                        <SelectValue placeholder={t("selectTimezone")} />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="gmt-8">(GMT-08:00) Pacific Time</SelectItem>
                        <SelectItem value="gmt-5">(GMT-05:00) Eastern Time</SelectItem>
                        <SelectItem value="gmt+0">(GMT+00:00) Greenwich Mean Time</SelectItem>
                        <SelectItem value="gmt+1">(GMT+01:00) Central European Time</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>

                  <Separator />

                  <div className="flex justify-end gap-2">
                    <Button type="button" variant="outline" onClick={handleDiscard}>
                      {t("discard")}
                    </Button>
                    <Button type="submit" disabled={updateUser.isPending}>
                      {updateUser.isPending ? t("saving") : t("saveChanges")}
                    </Button>
                  </div>
                </form>
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="security">
            <Card>
              <CardHeader>
                <CardTitle>{t("security")}</CardTitle>
                <CardDescription>{t("securityDesc")}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                <form onSubmit={handleChangePassword} className="space-y-3 max-w-sm">
                  <div className="space-y-1">
                    <Label htmlFor="cur-pw">{t("securityForm.current")}</Label>
                    <Input id="cur-pw" type="password" value={currentPw}
                      onChange={(e) => setCurrentPw(e.target.value)} autoComplete="current-password" />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="new-pw">{t("securityForm.new")}</Label>
                    <Input id="new-pw" type="password" value={newPw}
                      onChange={(e) => setNewPw(e.target.value)} autoComplete="new-password" />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="conf-pw">{t("securityForm.confirm")}</Label>
                    <Input id="conf-pw" type="password" value={confirmPw}
                      onChange={(e) => setConfirmPw(e.target.value)} autoComplete="new-password" />
                  </div>
                  <Button type="submit" size="sm" disabled={pwSaving || !currentPw || !newPw || !confirmPw}>
                    {pwSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin mr-1" /> : null}
                    {t("securityForm.change")}
                  </Button>
                </form>
                <div className="rounded-lg border p-3 flex items-center justify-between gap-3 max-w-sm">
                  <p className="text-xs text-muted-foreground">{t("securityForm.resetHint")}</p>
                  <Button variant="outline" size="sm" onClick={handleSendReset}>{t("securityForm.sendReset")}</Button>
                </div>
              </CardContent>
            </Card>
          </TabsContent>

          {NAV_ITEMS.filter((n) => !["profile", "integrations", "agent", "skills", "goals", "security", "mcp"].includes(n.id)).map((item) => (
            <TabsContent key={item.id} value={item.id}>
              <Card>
                <CardHeader>
                  <CardTitle>{item.label}</CardTitle>
                  <CardDescription>{t("comingSoon")}</CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="flex flex-col items-center justify-center py-16 text-center gap-3 text-muted-foreground">
                    <item.icon className="h-10 w-10 opacity-30" />
                    <p className="text-sm">{t("comingSoonDetail")}</p>
                  </div>
                </CardContent>
              </Card>
            </TabsContent>
          ))}

          <TabsContent value="agent">
            <AgentSettingsForm />
          </TabsContent>

          <TabsContent value="skills">
            <AgentSkillsManager />
          </TabsContent>

          <TabsContent value="goals">
            <AgentGoalsManager />
          </TabsContent>

          <TabsContent value="integrations">
            <div className="space-y-6">
              <Card>
                <CardHeader>
                  <CardTitle>{t("llm.title")}</CardTitle>
                  <CardDescription>{t("llm.subtitle")}</CardDescription>
                </CardHeader>
                <CardContent>
                  <LlmSettingsForm />
                </CardContent>
              </Card>

              {/* Stato invii email (F2) */}
              <Card>
                <CardHeader>
                  <CardTitle>{t("deliverability.title")}</CardTitle>
                  <CardDescription>{t("deliverability.subtitle")}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="flex flex-wrap items-center gap-3">
                    <Badge variant={deliverability?.suspended ? "destructive" : "secondary"}>
                      {deliverability?.suspended ? t("deliverability.suspended") : t("deliverability.active")}
                    </Badge>
                    <span className="text-sm text-muted-foreground">
                      {t("deliverability.rate", { rate: deliverability?.rate ?? 0 })}
                    </span>
                    <span className="text-sm text-muted-foreground">
                      {t("deliverability.sample", { total: deliverability?.total ?? 0, bounced: deliverability?.bounced ?? 0 })}
                    </span>
                  </div>
                  {deliverability?.suspended && (
                    <Button size="sm" variant="outline" disabled={resumeMarketing.isPending}
                      onClick={async () => {
                        try {
                          await resumeMarketing.mutateAsync();
                          toast.success(t("deliverability.resumed"));
                        } catch (e) {
                          toast.error(t("deliverability.resumeError"), { description: String(e) });
                        }
                      }}>
                      {t("deliverability.resume")}
                    </Button>
                  )}
                </CardContent>
              </Card>

              {/* Scheduler (P13) */}
              {scheduler?.jobs?.length ? (
                <Card>
                  <CardHeader>
                    <CardTitle>{t("scheduler.title")}</CardTitle>
                    <CardDescription>{t("scheduler.subtitle")}</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-2">
                    {scheduler.jobs.map((j) => (
                      <div key={j.job} className="flex items-center justify-between rounded-md border px-3 py-2 text-xs">
                        <div>
                          <p className="font-medium">{j.job}</p>
                          <p className="text-muted-foreground">
                            {t("scheduler.next")}: {j.nextRunAt ? new Date(j.nextRunAt).toLocaleString() : "—"}
                            {" · "}
                            {t("scheduler.last")}: {j.lastRunAt ? new Date(j.lastRunAt).toLocaleString() : "—"}
                          </p>
                        </div>
                        <Badge variant={j.lastStatus === "error" ? "destructive" : "secondary"} className="text-xs">
                          {j.lastStatus === "error" ? t("scheduler.error") : (j.lastStatus || t("scheduler.idle"))}
                        </Badge>
                      </div>
                    ))}
                  </CardContent>
                </Card>
              ) : null}
            </div>
          </TabsContent>

          <TabsContent value="mcp">
            <McpSettingsCard />
          </TabsContent>
        </div>
      </Tabs>
    </div>
  );
}