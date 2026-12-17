import { Footer } from "@/components/layout/footer";
import { Navbar } from "@/components/layout/navbar";
import { PublicPageHeader } from "@/components/layout/public-page-header";
import { Card } from "@/components/ui/card";

export default function TermsPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="flex-1">
        <PublicPageHeader
          badge="Legal"
          title="Terms and Conditions"
          subtitle="Platform usage terms for photographers, event organizers, and attendees."
        />
        <section className="mx-auto max-w-4xl space-y-6 px-4 py-16 sm:px-6 lg:px-8">
          <Card className="p-6">
            <h2 className="font-display text-lg font-bold">Authorized Event Photography</h2>
            <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
              Photographers and event organizers represent that they hold lawful rights and event organizer authorization to upload event photographs and enable attendee discovery.
            </p>
          </Card>
          <Card className="p-6">
            <h2 className="font-display text-lg font-bold">Accuracy Disclaimer</h2>
            <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
              AI facial matching provides probabilistic similarity rankings rather than guaranteed perfection. Attendees can report false matches at any time for review and removal.
            </p>
          </Card>
          <Card className="p-6">
            <h2 className="font-display text-lg font-bold">Commercial Review Notice</h2>
            <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
              Prior to regional commercial deployment, organizations should have qualified legal counsel adapt these terms to local privacy and biometric statutes.
            </p>
          </Card>
        </section>
      </main>
      <Footer />
    </div>
  );
}
