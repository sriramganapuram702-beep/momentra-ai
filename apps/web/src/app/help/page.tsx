import Link from "next/link";
import { Footer } from "@/components/layout/footer";
import { Navbar } from "@/components/layout/navbar";
import { PublicPageHeader } from "@/components/layout/public-page-header";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

const GUIDES = [
  {
    title: "Photographers: Creating & Sharing an Event",
    body: "Sign in to the Photographer Studio via email OTP, create an event with your preferred access mode and download rules, download your printable QR card, and bulk-upload JPG/PNG/WebP images.",
  },
  {
    title: "Attendees: Finding Your Photos",
    body: "Open Find My Photos, verify your email OTP, scan the venue QR or enter the Event ID, review and confirm consent (or use minor-safe browsing if under 18), and capture a well-lit front-facing selfie.",
  },
  {
    title: "Privacy: Removing Your Data",
    body: "Inside your Attendee account settings, you can withdraw biometric consent for an event or submit an immediate account and data deletion request.",
  },
];

export default function HelpPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="flex-1">
        <PublicPageHeader
          badge="Help Center"
          title="Guides & Troubleshooting"
          subtitle="Quick answers for photographers, organizers, and attendees."
        />
        <section className="mx-auto max-w-4xl space-y-6 px-4 py-16 sm:px-6 lg:px-8">
          {GUIDES.map((g) => (
            <Card key={g.title} className="p-6">
              <h2 className="font-display text-lg font-bold">{g.title}</h2>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{g.body}</p>
            </Card>
          ))}
          <div className="pt-4 text-center">
            <Link href="/contact">
              <Button variant="accent">Still need help? Contact Support</Button>
            </Link>
          </div>
        </section>
      </main>
      <Footer />
    </div>
  );
}
