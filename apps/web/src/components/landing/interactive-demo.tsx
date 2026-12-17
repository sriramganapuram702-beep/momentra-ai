"use client";

import { useState } from "react";
import {
  Camera,
  CheckCircle2,
  Cpu,
  QrCode,
  ScanFace,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

const DEMO_STEPS = [
  {
    id: "qr",
    label: "1. Event Verification",
    icon: QrCode,
    title: "Scan Event QR or Enter Event ID",
    description:
      "Attendees authenticate via passwordless 6-digit email OTP and confirm the exact event before any gallery access.",
    metricLabel: "Isolation Scope",
    metricValue: "Single-Event Partition",
    details: [
      "Unique cryptographic Event ID & scannable QR",
      "Optional event passcode or invite-only gate",
      "Role-isolated session cookie",
    ],
  },
  {
    id: "consent",
    label: "2. Informed Consent",
    icon: ShieldCheck,
    title: "Explicit Adult Biometric Consent",
    description:
      "Attendees under 18 are routed to non-biometric album browsing. Eligible adults review retention terms and grant explicit consent.",
    metricLabel: "Minor Protection",
    metricValue: "18+ Gate Enforced",
    details: [
      "Clear data purpose & retention disclosure",
      "One-click consent withdrawal & deletion",
      "Zero cross-event biometric tracking",
    ],
  },
  {
    id: "selfie",
    label: "3. Selfie & Vector Search",
    icon: ScanFace,
    title: "pgvector Cosine Similarity Search",
    description:
      "Our CV engine assesses face quality, computes a temporary 512-D representation, queries only that event's vector index, and purges the selfie.",
    metricLabel: "Vector Engine",
    metricValue: "512-D pgvector Index",
    details: [
      "Multi-face detection per event photograph",
      "Calibrated similarity confidence tiers",
      "False-match reporting & human review",
    ],
  },
  {
    id: "gallery",
    label: "4. Private Delivery",
    icon: Camera,
    title: "Private Gallery & ZIP Downloads",
    description:
      "Attendees preview high-resolution matches, star favorites, and download originals or batch ZIP archives according to photographer permissions.",
    metricLabel: "Delivery Modes",
    metricValue: "Single + Batch ZIP",
    details: [
      "Signed download URLs with expiry",
      "Optional studio watermark overlay",
      "Full search & download audit history",
    ],
  },
];

export function InteractiveDemo() {
  const [activeIndex, setActiveIndex] = useState(0);
  const current = DEMO_STEPS[activeIndex];
  const Icon = current.icon;

  return (
    <Card className="overflow-hidden border-border/80 bg-gradient-to-br from-card via-card to-indigo-950/20 p-6 sm:p-8">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <Badge variant="default" className="mb-2">
            <Sparkles className="h-3 w-3" />
            Interactive Workflow Preview
          </Badge>
          <h3 className="font-display text-xl font-bold sm:text-2xl">
            How MOMENTRA AI Finds Your Moments in Seconds
          </h3>
        </div>
        <div className="flex flex-wrap gap-2">
          {DEMO_STEPS.map((step, idx) => (
            <Button
              key={step.id}
              variant={idx === activeIndex ? "accent" : "secondary"}
              size="sm"
              onClick={() => setActiveIndex(idx)}
            >
              {step.label}
            </Button>
          ))}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-7">
          <div className="flex items-start gap-4 rounded-2xl border border-border/70 bg-background/60 p-5">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-primary/15 text-primary">
              <Icon className="h-6 w-6" />
            </div>
            <div className="space-y-2">
              <h4 className="font-display text-lg font-semibold">{current.title}</h4>
              <p className="text-sm leading-relaxed text-muted-foreground">
                {current.description}
              </p>
            </div>
          </div>

          <ul className="grid gap-2.5 sm:grid-cols-1">
            {current.details.map((detail) => (
              <li
                key={detail}
                className="flex items-center gap-3 rounded-xl border border-border/50 bg-background/40 px-4 py-3 text-sm"
              >
                <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                <span>{detail}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="flex flex-col justify-between rounded-2xl border border-indigo-500/20 bg-slate-950/80 p-6 text-slate-100 lg:col-span-5">
          <div className="flex items-center justify-between border-b border-slate-800 pb-4">
            <div className="flex items-center gap-2 text-xs font-medium text-sky-400">
              <Cpu className="h-4 w-4" />
              PIPELINE STAGE {activeIndex + 1} OF {DEMO_STEPS.length}
            </div>
            <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-medium text-emerald-400">
              Architecture Spec
            </span>
          </div>

          <div className="my-6 space-y-4">
            <div className="text-xs uppercase tracking-wider text-slate-400">
              {current.metricLabel}
            </div>
            <div className="font-display text-2xl font-bold text-white">
              {current.metricValue}
            </div>
            <div className="grid grid-cols-4 gap-2 pt-2">
              {DEMO_STEPS.map((s, idx) => (
                <div
                  key={s.id}
                  className={`h-1.5 rounded-full transition-all ${
                    idx <= activeIndex ? "bg-indigo-500" : "bg-slate-800"
                  }`}
                />
              ))}
            </div>
          </div>

          <div className="flex items-center justify-between pt-2">
            <Button
              variant="outline"
              size="sm"
              className="border-slate-700 text-slate-200 hover:bg-slate-800"
              disabled={activeIndex === 0}
              onClick={() => setActiveIndex((i) => Math.max(0, i - 1))}
            >
              Previous
            </Button>
            <Button
              variant="accent"
              size="sm"
              onClick={() =>
                setActiveIndex((i) => (i + 1) % DEMO_STEPS.length)
              }
            >
              {activeIndex === DEMO_STEPS.length - 1 ? "Restart Walkthrough" : "Next Stage"}
            </Button>
          </div>
        </div>
      </div>
    </Card>
  );
}
