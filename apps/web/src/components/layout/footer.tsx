import Link from "next/link";
import { Aperture, ShieldCheck } from "lucide-react";

const FOOTER_COLUMNS = [
  {
    title: "Platform",
    links: [
      { href: "/features", label: "Features" },
      { href: "/pricing", label: "Pricing" },
      { href: "/auth/photographer", label: "Photographer Studio" },
      { href: "/auth/attendee", label: "Attendee Photo Finder" },
    ],
  },
  {
    title: "Trust & Compliance",
    links: [
      { href: "/security", label: "Security Architecture" },
      { href: "/privacy", label: "Biometric Privacy Policy" },
      { href: "/terms", label: "Terms & Conditions" },
    ],
  },
  {
    title: "Company & Support",
    links: [
      { href: "/about", label: "About MOMENTRA AI" },
      { href: "/help", label: "Help Center" },
      { href: "/contact", label: "Contact Sales & Support" },
    ],
  },
];

export function Footer() {
  return (
    <footer className="border-t border-border/70 bg-card/40">
      <div className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="grid gap-10 md:grid-cols-4">
          <div className="space-y-4">
            <Link href="/" className="flex items-center gap-2.5">
              <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-sky-500 text-white">
                <Aperture className="h-5 w-5" />
              </span>
              <span className="font-display text-base font-bold tracking-tight">
                MOMENTRA <span className="text-primary">AI</span>
              </span>
            </Link>
            <p className="text-sm leading-relaxed text-muted-foreground">
              Every Moment. Every Memory. Found. Consent-first AI event photography
              discovery built for commercial studios, universities, weddings, and enterprise conferences.
            </p>
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald-500/25 bg-emerald-500/10 px-3 py-1 text-xs text-emerald-400">
              <ShieldCheck className="h-3.5 w-3.5" />
              Consent-governed &amp; event-isolated
            </div>
          </div>

          {FOOTER_COLUMNS.map((col) => (
            <div key={col.title} className="space-y-3">
              <h4 className="text-sm font-semibold tracking-wide">{col.title}</h4>
              <ul className="space-y-2.5">
                {col.links.map((link) => (
                  <li key={link.href}>
                    <Link
                      href={link.href}
                      className="text-sm text-muted-foreground transition-colors hover:text-foreground"
                    >
                      {link.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>

        <div className="mt-12 flex flex-col items-center justify-between gap-4 border-t border-border/60 pt-8 text-xs text-muted-foreground sm:flex-row">
          <p>&copy; {new Date().getFullYear()} MOMENTRA AI. All rights reserved.</p>
          <p>
            Biometric matching restricted to consenting adults (18+). No cross-event facial tracking.
          </p>
        </div>
      </div>
    </footer>
  );
}
