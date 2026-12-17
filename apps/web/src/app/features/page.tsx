import { Camera, Cpu, Lock, QrCode, ScanFace, UploadCloud } from "lucide-react";
import { Footer } from "@/components/layout/footer";
import { Navbar } from "@/components/layout/navbar";
import { PublicPageHeader } from "@/components/layout/public-page-header";
import { Card } from "@/components/ui/card";

const CAPABILITIES = [
  {
    icon: UploadCloud,
    title: "Bulk S3-Ready Upload Pipeline",
    body: "Presigned direct uploads, SHA-256 hash deduplication, thumbnail generation, EXIF extraction, and retryable per-file tracking.",
  },
  {
    icon: Cpu,
    title: "Asynchronous CV & pgvector Indexing",
    body: "Redis + Celery background workers detect multiple faces per frame, assess quality, and index 512-D embeddings per event.",
  },
  {
    icon: QrCode,
    title: "Automated Event QR & Access Modes",
    body: "Generate unique event codes, scannable QR cards, optional passcodes, expiration timestamps, and granular team permissions.",
  },
  {
    icon: ScanFace,
    title: "Selfie Discovery & Confidence Tiers",
    body: "Guided front-camera capture or file upload searches only the confirmed event with calibrated similarity scores and false-match reporting.",
  },
  {
    icon: Lock,
    title: "18+ Biometric Gate & Minor Protection",
    body: "Attendees under 18 never undergo facial processing and automatically receive a curated non-biometric album browser.",
  },
  {
    icon: Camera,
    title: "Studio Branding & Client Delivery",
    body: "Configure studio logos, watermarks, single-photo and batch ZIP downloads, favorites, and expiring client links.",
  },
];

export default function FeaturesPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="flex-1">
        <PublicPageHeader
          badge="Platform Capabilities"
          title="End-to-End Event Photography Infrastructure"
          subtitle="Designed for studios shooting 500 to 50,000+ frames per event."
        />
        <section className="mx-auto grid max-w-6xl gap-6 px-4 py-16 sm:grid-cols-2 lg:grid-cols-3 sm:px-6 lg:px-8">
          {CAPABILITIES.map((c) => {
            const Icon = c.icon;
            return (
              <Card key={c.title} className="p-6">
                <Icon className="h-6 w-6 text-primary" />
                <h2 className="mt-4 font-display text-lg font-bold">{c.title}</h2>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{c.body}</p>
              </Card>
            );
          })}
        </section>
      </main>
      <Footer />
    </div>
  );
}
