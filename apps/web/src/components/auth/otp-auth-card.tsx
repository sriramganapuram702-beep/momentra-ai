"use client";

import { useQueryClient } from "@tanstack/react-query";
import { ArrowRight, KeyRound, Mail, RefreshCw, ShieldCheck } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api, ApiClientError } from "@/lib/api";

interface OtpAuthCardProps {
  purpose: "attendee_auth" | "photographer_auth" | "admin_auth";
  title: string;
  subtitle: string;
  redirectTo: string;
  badgeText: string;
}

export function OtpAuthCard({
  purpose,
  title,
  subtitle,
  redirectTo,
  badgeText,
}: OtpAuthCardProps) {
  const router = useRouter();
  const queryClient = useQueryClient();

  const [step, setStep] = useState<"email" | "verify">("email");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [studioName, setStudioName] = useState("");
  const [otp, setOtp] = useState("");
  const [cooldown, setCooldown] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [resolvedRedirect, setResolvedRedirect] = useState(redirectTo);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const rawNext = new URLSearchParams(window.location.search).get("next");
    if (rawNext && rawNext.startsWith("/") && !rawNext.startsWith("//") && !rawNext.includes("\\")) {
      setResolvedRedirect(rawNext);
    }
  }, [redirectTo]);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setInterval(() => setCooldown((c) => Math.max(0, c - 1)), 1000);
    return () => clearInterval(timer);
  }, [cooldown]);

  const handleRequestOtp = async (e?: React.FormEvent) => {
    e?.preventDefault();
    setError(null);
    setNotice(null);
    setLoading(true);
    try {
      const res = await api.post<{
        message: string;
        expires_in_seconds: number;
        resend_cooldown_seconds: number;
        delivery_channel: string;
      }>("/api/v1/auth/request-otp", { email: email.trim(), purpose });

      setCooldown(res.resend_cooldown_seconds || 60);
      setStep("verify");
      setNotice(
        res.delivery_channel === "dev_console"
          ? "Code issued in development outbox (check backend terminal). Configure RESEND_API_KEY or SMTP for live email."
          : `A 6-digit verification code has been sent to ${email.trim()}.`
      );
    } catch (err) {
      if (err instanceof ApiClientError) {
        const details = err.details as { retry_after_seconds?: number } | undefined;
        if (err.code === "otp_cooldown_active" && details?.retry_after_seconds) {
          setCooldown(details.retry_after_seconds);
          setStep("verify");
        }
        setError(err.message);
      } else {
        setError("Unable to send verification code.");
      }
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await api.post("/api/v1/auth/verify-otp", {
        email: email.trim(),
        purpose,
        otp: otp.trim(),
        full_name: fullName.trim() || undefined,
        studio_name: purpose === "photographer_auth" && studioName.trim() ? studioName.trim() : undefined,
      });
      await queryClient.invalidateQueries({ queryKey: ["auth-me"] });
      router.push(resolvedRedirect);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Verification failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <Card className="w-full max-w-md border-border/80 bg-card/90 p-6 shadow-2xl sm:p-8">
      <Badge className="mb-3">{badgeText}</Badge>
      <h1 className="font-display text-2xl font-bold">{title}</h1>
      <p className="mt-1.5 text-sm text-muted-foreground">{subtitle}</p>

      {error && (
        <div className="mt-4 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {notice && (
        <div className="mt-4 rounded-xl border border-sky-500/30 bg-sky-500/10 px-4 py-3 text-xs leading-relaxed text-sky-300">
          {notice}
        </div>
      )}

      {step === "email" ? (
        <form onSubmit={handleRequestOtp} className="mt-6 space-y-4">
          <div>
            <label className="mb-1.5 block text-sm font-medium">Email Address</label>
            <div className="relative">
              <Mail className="pointer-events-none absolute left-3.5 top-3.5 h-4 w-4 text-muted-foreground" />
              <Input
                type="email"
                required
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="pl-10"
              />
            </div>
          </div>

          {purpose !== "admin_auth" && (
            <div>
              <label className="mb-1.5 block text-sm font-medium">
                Full Name <span className="text-xs text-muted-foreground">(for new accounts)</span>
              </label>
              <Input
                placeholder="Your full name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
            </div>
          )}

          {purpose === "photographer_auth" && (
            <div>
              <label className="mb-1.5 block text-sm font-medium">
                Studio / Organization Name{" "}
                <span className="text-xs text-muted-foreground">(for new studios)</span>
              </label>
              <Input
                placeholder="e.g. Lumina Weddings Studio"
                value={studioName}
                onChange={(e) => setStudioName(e.target.value)}
              />
            </div>
          )}

          <Button type="submit" variant="accent" className="w-full" disabled={loading}>
            {loading ? "Sending 6-Digit Code..." : "Send Verification Code"}
            <ArrowRight className="h-4 w-4" />
          </Button>
        </form>
      ) : (
        <form onSubmit={handleVerifyOtp} className="mt-6 space-y-4">
          <div className="rounded-xl border border-border bg-secondary/40 px-4 py-2.5 text-xs text-muted-foreground">
            Verifying <span className="font-medium text-foreground">{email}</span>{" "}
            <button
              type="button"
              onClick={() => setStep("email")}
              className="ml-2 text-primary underline-offset-2 hover:underline"
            >
              Change
            </button>
          </div>

          <div>
            <label className="mb-1.5 block text-sm font-medium">6-Digit OTP Code</label>
            <div className="relative">
              <KeyRound className="pointer-events-none absolute left-3.5 top-3.5 h-4 w-4 text-muted-foreground" />
              <Input
                inputMode="numeric"
                maxLength={6}
                pattern="\d{6}"
                required
                placeholder="123456"
                value={otp}
                onChange={(e) => setOtp(e.target.value.replace(/\D/g, "").slice(0, 6))}
                className="pl-10 text-center font-mono text-lg tracking-[0.4em]"
              />
            </div>
          </div>

          <Button type="submit" variant="accent" className="w-full" disabled={loading || otp.length !== 6}>
            {loading ? "Verifying..." : "Verify & Sign In"}
            <ShieldCheck className="h-4 w-4" />
          </Button>

          <div className="flex items-center justify-between pt-1 text-xs text-muted-foreground">
            <span>Expires in 5 minutes</span>
            <button
              type="button"
              disabled={cooldown > 0 || loading}
              onClick={() => handleRequestOtp()}
              className="inline-flex items-center gap-1 font-medium text-primary disabled:opacity-50"
            >
              <RefreshCw className="h-3 w-3" />
              {cooldown > 0 ? `Resend in ${cooldown}s` : "Resend Code"}
            </button>
          </div>
        </form>
      )}
    </Card>
  );
}
