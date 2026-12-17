import { Footer } from "@/components/layout/footer";
import { Navbar } from "@/components/layout/navbar";
import { PublicPageHeader } from "@/components/layout/public-page-header";
import { Card } from "@/components/ui/card";

export default function AboutPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="flex-1">
        <PublicPageHeader
          badge="About MOMENTRA AI"
          title="Built for Commercial Photographers & Event Organizers"
          subtitle="Every Moment. Every Memory. Found. We combine high-throughput cloud photography infrastructure with privacy-first AI."
        />
        <section className="mx-auto grid max-w-5xl gap-6 px-4 py-16 sm:grid-cols-2 sm:px-6 lg:px-8">
          <Card className="p-6">
            <h2 className="font-display text-xl font-bold">Our Mission</h2>
            <p className="mt-3 text-sm leading-relaxed text-muted-foreground">
              Events generate thousands of priceless memories that often stay buried in giant unindexed galleries.
              MOMENTRA AI empowers studios, campuses, and corporate event teams to deliver personalized galleries
              to each attendee in seconds—without sacrificing biometric privacy.
            </p>
          </Card>
          <Card className="p-6">
            <h2 className="font-display text-xl font-bold">Engineering Principles</h2>
            <p className="mt-3 text-sm leading-relaxed text-muted-foreground">
              Every subsystem—from passwordless OTP authentication and SHA-256 duplicate detection to PostgreSQL
              pgvector isolation and explicit 18+ biometric consent—is built to commercial SaaS reliability standards.
            </p>
          </Card>
        </section>
      </main>
      <Footer />
    </div>
  );
}
