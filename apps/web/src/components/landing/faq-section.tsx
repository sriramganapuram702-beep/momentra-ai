"use client";

import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";

const FAQS = [
  {
    q: "How does MOMENTRA AI protect attendee biometric privacy?",
    a: "Biometric matching is strictly opt-in for adults (18+), isolated to the single confirmed event, and never shared across events or sold. Temporary selfies used for matching are automatically purged after search completion according to the retention policy, and users can withdraw consent or trigger full data deletion at any time.",
  },
  {
    q: "What happens for attendees under 18 years old?",
    a: "MOMENTRA AI never performs biometric face processing for users under 18. Younger attendees are automatically guided to a non-biometric event album browser where authorized photographs can be explored without facial matching.",
  },
  {
    q: "How many photographs can a photographer upload per event?",
    a: "Upload capacity scales with your subscription tier—from 3,500 photos per event (up to 100 MB each) on Free up to 100,000+ on Business—with SHA-256 duplicate detection, parallel multi-batch uploads, automatic thumbnail generation, and asynchronous AI indexing.",
  },
  {
    q: "Can multiple photographers collaborate on a single wedding or festival?",
    a: "Yes. Event owners can invite co-owners, editors, uploaders, or viewers with granular event-level permissions so second shooters and studio assistants only access authorized events.",
  },
  {
    q: "Do photographers control watermarks and download permissions?",
    a: "Yes. Every event supports toggling single-photo downloads, batch ZIP downloads, expiring event links, and custom studio watermark text/opacity overrides.",
  },
];

export function FaqSection() {
  const [openIdx, setOpenIdx] = useState<number | null>(0);

  return (
    <section id="faq" className="mx-auto max-w-4xl px-4 py-20 sm:px-6 lg:px-8">
      <div className="text-center">
        <Badge className="mb-3">Frequently Asked Questions</Badge>
        <h2 className="font-display text-3xl font-bold tracking-tight sm:text-4xl">
          Everything You Need to Know
        </h2>
      </div>

      <div className="mt-10 space-y-3">
        {FAQS.map((item, idx) => {
          const isOpen = openIdx === idx;
          return (
            <div
              key={item.q}
              className="rounded-2xl border border-border/80 bg-card transition-colors"
            >
              <button
                type="button"
                aria-expanded={isOpen}
                onClick={() => setOpenIdx(isOpen ? null : idx)}
                className="flex w-full items-center justify-between gap-4 px-6 py-5 text-left font-medium"
              >
                <span>{item.q}</span>
                <ChevronDown
                  className={`h-5 w-5 shrink-0 text-muted-foreground transition-transform ${
                    isOpen ? "rotate-180" : ""
                  }`}
                />
              </button>
              {isOpen && (
                <div className="border-t border-border/50 px-6 py-4 text-sm leading-relaxed text-muted-foreground">
                  {item.a}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}
