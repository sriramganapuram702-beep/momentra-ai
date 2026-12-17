import { Footer } from "@/components/layout/footer";
import { Navbar } from "@/components/layout/navbar";
import { PublicPageHeader } from "@/components/layout/public-page-header";
import { Card } from "@/components/ui/card";

export default function PrivacyPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="flex-1">
        <PublicPageHeader
          badge="Biometric & Data Privacy"
          title="Privacy Policy"
          subtitle="Clear disclosures on collection, purpose limitation, retention, minor protection, and deletion rights."
        />
        <section className="mx-auto max-w-4xl space-y-6 px-4 py-16 sm:px-6 lg:px-8">
          {[
            {
              heading: "1. What Data We Collect",
              text: "We collect your email address for OTP authentication, event confirmation records, explicit consent timestamps, and—only if you are an adult (18+) who opts in—a temporary selfie image solely to locate your photographs within that single event.",
            },
            {
              heading: "2. Protection of Minors (Under 18)",
              text: "MOMENTRA AI does not collect or process biometric facial representations for individuals under 18. Younger attendees are provided non-biometric album browsing.",
            },
            {
              heading: "3. Retention & Automatic Selfie Cleanup",
              text: "Temporary search selfies and query embeddings are deleted automatically upon search completion or within the configured retention window. Event embeddings are deleted when an event expires or is deleted.",
            },
            {
              heading: "4. Withdrawal & Account Deletion",
              text: "You may withdraw biometric consent, request deletion of event search records, or delete your entire account at any time from your Attendee Privacy Dashboard. Notice: Legal counsel should review jurisdiction-specific BIPA/GDPR/DPDP notices prior to commercial launch.",
            },
          ].map((item) => (
            <Card key={item.heading} className="p-6">
              <h2 className="font-display text-lg font-bold">{item.heading}</h2>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{item.text}</p>
            </Card>
          ))}
        </section>
      </main>
      <Footer />
    </div>
  );
}
