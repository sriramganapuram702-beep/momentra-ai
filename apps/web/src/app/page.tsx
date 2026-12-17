import Link from "next/link";
import {
  ArrowRight,
  Camera,
  CheckCircle2,
  Cpu,
  Download,
  FolderKanban,
  Layers,
  Lock,
  QrCode,
  ScanFace,
  ShieldCheck,
  Sparkles,
  UploadCloud,
  Users,
} from "lucide-react";
import { Footer } from "@/components/layout/footer";
import { Navbar } from "@/components/layout/navbar";
import { FaqSection } from "@/components/landing/faq-section";
import { InteractiveDemo } from "@/components/landing/interactive-demo";
import { PricingSection } from "@/components/landing/pricing-section";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

const SHOWCASE_CARDS = [
  {
    title: "Luxury Weddings & Receptions",
    category: "Weddings",
    detail: "Instant guest discovery across 4,000+ candid & ceremony frames",
    gradient: "from-indigo-600/35 via-slate-900/70 to-slate-950",
  },
  {
    title: "University Convocations & Fests",
    category: "Campus Events",
    detail: "QR-driven student portals with minor-safe browsing options",
    gradient: "from-sky-500/30 via-slate-900/70 to-slate-950",
  },
  {
    title: "Enterprise Summits & Galas",
    category: "Corporate",
    detail: "Branded studio delivery with expiring links & audit trails",
    gradient: "from-amber-500/25 via-slate-900/70 to-slate-950",
  },
  {
    title: "Marathons & Sports Tournaments",
    category: "Sports",
    detail: "High-throughput batch uploads & pgvector cosine indexing",
    gradient: "from-emerald-500/25 via-slate-900/70 to-slate-950",
  },
];

const PHOTOGRAPHER_FEATURES = [
  {
    icon: UploadCloud,
    title: "Resilient Bulk Uploads",
    desc: "Drag-and-drop hundreds or thousands of photos with SHA-256 duplicate prevention, live progress, and automatic retries.",
  },
  {
    icon: QrCode,
    title: "Instant Event QR & Codes",
    desc: "Every event automatically receives a unique public code, branded URL, scannable QR, and optional passcode protection.",
  },
  {
    icon: FolderKanban,
    title: "Studio Branding & Watermarks",
    desc: "Apply studio logos, custom color accents, dynamic watermarks, and per-event single or ZIP download permissions.",
  },
  {
    icon: Users,
    title: "Multi-Shooter Collaboration",
    desc: "Invite second shooters and editors with explicit role-based permissions scoped strictly to authorized events.",
  },
];

const ATTENDEE_FEATURES = [
  {
    icon: QrCode,
    title: "Zero-Friction Event Entry",
    desc: "Authenticate once via 6-digit email OTP, scan the venue QR code or enter the Event ID, and confirm your event.",
  },
  {
    icon: ShieldCheck,
    title: "Consent-First Discovery",
    desc: "Clear biometric disclosure for adults (18+) with automatic non-biometric album browsing for younger attendees.",
  },
  {
    icon: ScanFace,
    title: "Selfie-to-Gallery Precision",
    desc: "Guided camera capture or selfie upload searches only your selected event and purges temporary selfies right after.",
  },
  {
    icon: Download,
    title: "Favorites & Batch ZIP",
    desc: "Preview full-resolution matches, star your favorites, report inaccurate matches, and export selected photos as a ZIP.",
  },
];

export default function HomePage() {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />

      <main className="flex-1">
        {/* 1-2. Hero Section */}
        <section className="hero-grid-bg relative overflow-hidden border-b border-border/50">
          <div className="mx-auto max-w-7xl px-4 pb-20 pt-16 sm:px-6 sm:pt-24 lg:px-8">
            <div className="mx-auto max-w-4xl text-center">
              <Badge variant="default" className="mb-6">
                <Sparkles className="h-3.5 w-3.5" />
                Every Moment. Every Memory. Found.
              </Badge>

              <h1 className="font-display text-4xl font-extrabold tracking-tight sm:text-6xl lg:text-7xl">
                Your Moments Are Waiting.{" "}
                <span className="bg-gradient-to-r from-indigo-400 via-sky-400 to-amber-300 bg-clip-text text-transparent">
                  Find Them Instantly.
                </span>
              </h1>

              <p className="mx-auto mt-6 max-w-2xl text-base leading-relaxed text-muted-foreground sm:text-lg">
                Thousands of photographs. One simple search. Discover, explore and relive every
                moment with intelligent AI-powered event photography.
              </p>

              <div className="mt-10 flex flex-col items-center justify-center gap-4 sm:flex-row">
                <Link href="/auth/attendee">
                  <Button variant="accent" size="lg" className="w-full sm:w-auto">
                    Find My Photos
                    <ArrowRight className="h-4 w-4" />
                  </Button>
                </Link>
                <Link href="/auth/photographer">
                  <Button variant="outline" size="lg" className="w-full sm:w-auto">
                    <Camera className="h-4 w-4" />
                    I&apos;m a Photographer
                  </Button>
                </Link>
              </div>

              <div className="mt-10 flex flex-wrap items-center justify-center gap-x-8 gap-y-3 text-xs text-muted-foreground sm:text-sm">
                <span className="flex items-center gap-2">
                  <Lock className="h-4 w-4 text-emerald-400" />
                  Event-isolated pgvector index
                </span>
                <span className="flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-sky-400" />
                  Explicit 18+ consent &amp; auto selfie purge
                </span>
                <span className="flex items-center gap-2">
                  <Layers className="h-4 w-4 text-indigo-400" />
                  PostgreSQL + S3 + Async AI Workers
                </span>
              </div>
            </div>

            {/* 3. Large Photography Showcase */}
            <div className="mt-16 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {SHOWCASE_CARDS.map((card) => (
                <div
                  key={card.title}
                  className={`group relative flex h-64 flex-col justify-between overflow-hidden rounded-2xl border border-border/70 bg-gradient-to-br ${card.gradient} p-6 text-white transition-transform duration-300 hover:-translate-y-1`}
                >
                  <div className="flex items-center justify-between">
                    <span className="rounded-full border border-white/20 bg-white/10 px-3 py-1 text-xs font-medium backdrop-blur">
                      {card.category}
                    </span>
                    <Camera className="h-4 w-4 text-white/60 transition-transform group-hover:scale-110" />
                  </div>
                  <div>
                    <h3 className="font-display text-lg font-bold leading-snug">
                      {card.title}
                    </h3>
                    <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
                      {card.detail}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* 4. Interactive Product Demonstration */}
        <section className="mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8">
          <InteractiveDemo />
        </section>

        {/* 5. How It Works */}
        <section className="border-y border-border/60 bg-card/30 py-20">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="mx-auto max-w-2xl text-center">
              <Badge className="mb-3">Three-Step Architecture</Badge>
              <h2 className="font-display text-3xl font-bold tracking-tight sm:text-4xl">
                Built for Speed From Shutter to Delivery
              </h2>
            </div>

            <div className="mt-12 grid gap-6 md:grid-cols-3">
              {[
                {
                  step: "01",
                  title: "Photographers Upload & Index",
                  desc: "Create an event, share the auto-generated QR code, and bulk-upload thousands of photos. Background workers generate thumbnails and face embeddings.",
                },
                {
                  step: "02",
                  title: "Attendees Verify & Consent",
                  desc: "Guests sign in with a 6-digit email OTP, confirm the event, and choose adult consented selfie matching or minor-safe album browsing.",
                },
                {
                  step: "03",
                  title: "AI Matches & Delivers",
                  desc: "Our vector engine ranks high-confidence matches strictly inside that event, lets attendees curate favorites, and delivers originals or ZIPs.",
                },
              ].map((item) => (
                <Card key={item.step} className="p-6">
                  <div className="font-display text-3xl font-extrabold text-primary/80">
                    {item.step}
                  </div>
                  <h3 className="mt-4 font-display text-xl font-bold">{item.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                    {item.desc}
                  </p>
                </Card>
              ))}
            </div>
          </div>
        </section>

        {/* 6 & 7. Photographer & Attendee Features */}
        <section className="mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8">
          <div className="grid gap-12 lg:grid-cols-2">
            <div>
              <Badge className="mb-3">For Studios &amp; Organizers</Badge>
              <h2 className="font-display text-3xl font-bold tracking-tight">
                Photographer Command Center
              </h2>
              <p className="mt-3 text-muted-foreground">
                Everything needed to ingest massive shoots, monitor real-time AI indexing, and monetize commercial client delivery.
              </p>
              <div className="mt-8 grid gap-4 sm:grid-cols-2">
                {PHOTOGRAPHER_FEATURES.map((f) => {
                  const Icon = f.icon;
                  return (
                    <Card key={f.title} className="p-5">
                      <Icon className="h-6 w-6 text-primary" />
                      <h3 className="mt-3 font-semibold">{f.title}</h3>
                      <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
                        {f.desc}
                      </p>
                    </Card>
                  );
                })}
              </div>
            </div>

            <div>
              <Badge variant="success" className="mb-3">
                For Guests &amp; Attendees
              </Badge>
              <h2 className="font-display text-3xl font-bold tracking-tight">
                Mobile-First Discovery
              </h2>
              <p className="mt-3 text-muted-foreground">
                No endless scrolling through 5,000 strangers&apos; photos. Find your candid moments in seconds with full privacy control.
              </p>
              <div className="mt-8 grid gap-4 sm:grid-cols-2">
                {ATTENDEE_FEATURES.map((f) => {
                  const Icon = f.icon;
                  return (
                    <Card key={f.title} className="p-5">
                      <Icon className="h-6 w-6 text-sky-400" />
                      <h3 className="mt-3 font-semibold">{f.title}</h3>
                      <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
                        {f.desc}
                      </p>
                    </Card>
                  );
                })}
              </div>
            </div>
          </div>
        </section>

        {/* 8 & 9. AI Technology & Privacy Architecture */}
        <section className="border-y border-border/60 bg-slate-950/60 py-20 text-slate-100">
          <div className="mx-auto grid max-w-7xl gap-10 px-4 sm:px-6 lg:grid-cols-2 lg:px-8">
            <Card className="border-slate-800 bg-slate-900/70 p-8 text-slate-100">
              <div className="flex items-center gap-3 text-sky-400">
                <Cpu className="h-6 w-6" />
                <span className="text-sm font-semibold uppercase tracking-wider">
                  AI &amp; Vector Engine
                </span>
              </div>
              <h3 className="mt-4 font-display text-2xl font-bold">
                Calibrated Multi-Face Indexing with pgvector
              </h3>
              <p className="mt-3 text-sm leading-relaxed text-slate-300">
                Every uploaded photograph is validated, deduplicated by SHA-256 hash, and processed asynchronously by Python CV workers. Face quality is scored before embeddings are indexed into PostgreSQL pgvector.
              </p>
              <ul className="mt-6 space-y-2.5 text-sm text-slate-300">
                <li className="flex items-center gap-2.5">
                  <CheckCircle2 className="h-4 w-4 text-sky-400" />
                  Event-scoped vector search prevents cross-event leakage
                </li>
                <li className="flex items-center gap-2.5">
                  <CheckCircle2 className="h-4 w-4 text-sky-400" />
                  Confidence tiers (High / Medium / Review) — never overclaiming 100% accuracy
                </li>
                <li className="flex items-center gap-2.5">
                  <CheckCircle2 className="h-4 w-4 text-sky-400" />
                  One-click false-match reporting for continuous human review
                </li>
              </ul>
            </Card>

            <Card className="border-slate-800 bg-slate-900/70 p-8 text-slate-100">
              <div className="flex items-center gap-3 text-emerald-400">
                <ShieldCheck className="h-6 w-6" />
                <span className="text-sm font-semibold uppercase tracking-wider">
                  Privacy &amp; Compliance
                </span>
              </div>
              <h3 className="mt-4 font-display text-2xl font-bold">
                Biometric Safeguards Engineered Into the Schema
              </h3>
              <p className="mt-3 text-sm leading-relaxed text-slate-300">
                Privacy isn&apos;t a footer link—it is enforced in database constraints and API guards before any biometric representation is computed.
              </p>
              <ul className="mt-6 space-y-2.5 text-sm text-slate-300">
                <li className="flex items-center gap-2.5">
                  <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  Strict 18+ age confirmation gate with non-biometric minor gallery fallback
                </li>
                <li className="flex items-center gap-2.5">
                  <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  Automatic temporary selfie deletion after search execution
                </li>
                <li className="flex items-center gap-2.5">
                  <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  Self-service consent withdrawal, biometric purge, and account deletion
                </li>
              </ul>
            </Card>
          </div>
        </section>

        {/* 10. Verified Pilot & Partner Policy (Honest—no fabricated testimonials) */}
        <section className="mx-auto max-w-7xl px-4 pt-20 sm:px-6 lg:px-8">
          <Card className="border-dashed border-primary/40 bg-primary/5 p-8 text-center">
            <Badge className="mb-3">Verified Studio Partners</Badge>
            <h2 className="font-display text-2xl font-bold sm:text-3xl">
              Real Customer Testimonials Only
            </h2>
            <p className="mx-auto mt-3 max-w-2xl text-sm leading-relaxed text-muted-foreground">
              MOMENTRA AI never displays fabricated reviews. Verified case studies from wedding studios,
              universities, and corporate event teams will appear here once published from live production events.
              Want to join our commercial launch cohort?
            </p>
            <div className="mt-6 flex justify-center gap-3">
              <Link href="/contact">
                <Button variant="default">Apply as Launch Partner</Button>
              </Link>
              <Link href="/security">
                <Button variant="outline">Review Security Specs</Button>
              </Link>
            </div>
          </Card>
        </section>

        {/* 11. Pricing */}
        <PricingSection />

        {/* 12. FAQ */}
        <FaqSection />
      </main>

      {/* 13. Footer */}
      <Footer />
    </div>
  );
}
