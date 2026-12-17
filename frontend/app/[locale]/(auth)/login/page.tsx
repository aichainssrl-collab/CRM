"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { login, sendPasswordReset } from "@/lib/auth";
import { useRouter } from "@/i18n/navigation";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "@/components/ui/dialog";
import { Zap, AlertCircle, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

export default function LoginPage() {
  const t = useTranslations("auth");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [forgotOpen, setForgotOpen] = useState(false);
  const [forgotEmail, setForgotEmail] = useState("");
  const [forgotLoading, setForgotLoading] = useState(false);
  const [forgotDone, setForgotDone] = useState(false);
  const router = useRouter();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    setError("");
    try {
      await login(email, password);
      router.push("/crm");
    } catch {
      setError(t("invalidCredentials"));
    } finally {
      setIsLoading(false);
    }
  };

  const openForgot = () => {
    setForgotEmail(email);
    setForgotDone(false);
    setForgotOpen(true);
  };

  const handleForgot = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!forgotEmail.trim()) return;
    setForgotLoading(true);
    try {
      await sendPasswordReset(forgotEmail.trim());
      setForgotDone(true);
    } catch (err: unknown) {
      const code = (err as { code?: string }).code ?? "";
      // Mostra sempre il messaggio di successo anche se l'email non esiste,
      // per impedire l'enumerazione degli account (pratica standard).
      if (code === "auth/user-not-found" || code === "auth/invalid-uid") {
        setForgotDone(true);
      } else {
        setForgotDone(false);
        setError(t("forgotError"));
        setForgotOpen(false);
      }
    } finally {
      setForgotLoading(false);
    }
  };

  return (
    <div className="grid min-h-svh lg:grid-cols-[1.1fr_1fr]">
      {/* Left panel — brand */}
      <div className="relative hidden lg:flex flex-col bg-primary text-primary-foreground p-10 overflow-hidden">
        {/* Subtle grid pattern */}
        <div className="absolute inset-0 opacity-[0.04]" style={{
          backgroundImage: "linear-gradient(rgba(255,255,255,.4) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.4) 1px, transparent 1px)",
          backgroundSize: "48px 48px",
        }} />
        {/* Gradient orb */}
        <div className="absolute -bottom-32 -left-32 h-96 w-96 rounded-full bg-white/10 blur-3xl" />
        <div className="absolute top-20 -right-20 h-64 w-64 rounded-full bg-white/5 blur-2xl" />

        <div className="relative flex items-center gap-2.5 font-semibold text-lg">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-white/15 backdrop-blur-sm">
            <Zap className="size-5" />
          </div>
          AiChain CRM
        </div>

        <div className="relative mt-auto space-y-8">
          <div className="space-y-3">
            <h2 className="text-3xl font-bold tracking-tight leading-tight">
              {t("heroTitle")}
            </h2>
            <p className="text-base text-primary-foreground/70 leading-relaxed max-w-sm">
              {t("heroSubtitle")}
            </p>
          </div>

          <div className="flex items-center gap-4">
            {[
              { value: "3x", label: t("statConversion") },
              { value: "40%", label: t("statFaster") },
              { value: "100%", label: t("statGdpr") },
            ].map((stat) => (
              <div key={stat.label} className="flex-1 rounded-lg bg-white/8 backdrop-blur-sm px-3 py-2.5">
                <div className="text-lg font-bold">{stat.value}</div>
                <div className="text-xs text-primary-foreground/50">{stat.label}</div>
              </div>
            ))}
          </div>

          <footer className="text-xs text-primary-foreground/40">
            {t("brandLocation")}
          </footer>
        </div>
      </div>

      {/* Right panel — form — my-auto evita che il CTA finisca sotto al banner cookie */}
      <div className="flex min-h-svh flex-col items-center gap-6 px-6 py-10 pb-[calc(var(--cookie-banner-h,0px)+1.5rem)] md:px-10 bg-background">
        <div className="my-auto flex w-full max-w-sm flex-col gap-6 sm:gap-7">
          {/* Mobile logo */}
          <div className="flex items-center gap-2.5 self-center font-semibold lg:hidden">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <Zap className="size-5" />
            </div>
            <span className="text-lg">AiChain CRM</span>
          </div>

          <div className="flex flex-col gap-2 text-center lg:text-left">
            <h1 className="page-title">{t("welcomeBack")}</h1>
            <p className="text-sm text-muted-foreground">
              {t("loginSubtitle")}
            </p>
          </div>

          {error && (
            <Alert variant="destructive">
              <AlertCircle className="h-4 w-4" />
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}

          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <div className="grid gap-2">
              <Label htmlFor="email">{t("email")}</Label>
              <Input
                id="email"
                type="email"
                placeholder="nome@azienda.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete="email"
                disabled={isLoading}
              />
            </div>

            <div className="grid gap-2">
              <div className="flex items-center">
                <Label htmlFor="password">{t("password")}</Label>
                <button
                  type="button"
                  onClick={openForgot}
                  className="ml-auto text-xs text-muted-foreground underline-offset-4 hover:underline"
                >
                  {t("forgotPassword")}
                </button>
              </div>
              <Input
                id="password"
                type="password"
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="current-password"
                disabled={isLoading}
              />
            </div>

            <Button
              type="submit"
              className={cn("w-full mt-2", isLoading && "opacity-80")}
              disabled={isLoading}
            >
              {isLoading ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  {t("loggingIn")}
                </>
              ) : (
                t("login")
              )}
            </Button>
          </form>

          <Dialog open={forgotOpen} onOpenChange={setForgotOpen}>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>{t("forgotTitle")}</DialogTitle>
                <DialogDescription>{t("forgotDesc")}</DialogDescription>
              </DialogHeader>
              {forgotDone ? (
                <div className="space-y-3 py-2">
                  <Alert>
                    <AlertDescription>{t("forgotSent")}</AlertDescription>
                  </Alert>
                  <Button className="w-full" onClick={() => setForgotOpen(false)}>
                    {t("login")}
                  </Button>
                </div>
              ) : (
                <form onSubmit={handleForgot} className="space-y-4">
                  <div className="grid gap-2">
                    <Label htmlFor="forgot-email">{t("email")}</Label>
                    <Input
                      id="forgot-email"
                      type="email"
                      value={forgotEmail}
                      onChange={(e) => setForgotEmail(e.target.value)}
                      required
                      autoComplete="email"
                      autoFocus
                    />
                  </div>
                  <DialogFooter>
                    <Button type="button" variant="outline" onClick={() => setForgotOpen(false)}>
                      {t("cancel")}
                    </Button>
                    <Button type="submit" disabled={forgotLoading || !forgotEmail.trim()}>
                      {forgotLoading && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                      {t("forgotSubmit")}
                    </Button>
                  </DialogFooter>
                </form>
              )}
            </DialogContent>
          </Dialog>

          <p className="text-center text-xs text-muted-foreground">
            {t("termsAccept")}{" "}
            <a href="#" className="underline underline-offset-4 hover:text-foreground">
              {t("termsOfService")}
            </a>{" "}
            {t("and")}{" "}
            <a href="#" className="underline underline-offset-4 hover:text-foreground">
              {t("privacyPolicy")}
            </a>
            .
          </p>
        </div>
      </div>
    </div>
  );
}