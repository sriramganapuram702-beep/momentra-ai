import { Footer } from "@/components/layout/footer";
import { Navbar } from "@/components/layout/navbar";
import { PublicPageHeader } from "@/components/layout/public-page-header";
import { Card } from "@/components/ui/card";

const CONTROLS = [
  {
    title: "Passwordless Cryptographic OTP & Sessions",
    body: "Six-digit CSPRNG OTPs are hashed before storage, expire in 5 minutes, enforce 60-second resend cooldowns and attempt caps, and issue HttpOnly secure session cookies.",
  },
  {
    title: "Strict Role & Event-Level Authorization",
    body: "Every endpoint validates authenticated sessions, role boundaries (super_admin, photographer, attendee), and explicit event ownership or collaborator permissions.",
  },
  {
    title: "Event-Scoped Vector Isolation",
    body: "Face embeddings are partitioned by event_id. Attendee searches only inspect embeddings belonging to the single confirmed event—never across unrelated events.",
  },
  {
    title: "Audit Logging & Signed Media Access",
    body: "Downloads, consent grants, withdrawals, deletions, and collaborator changes are recorded in immutable activity logs, with expiring signed download URLs.",
  },
];

export default function SecurityPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="flex-1">
        <PublicPageHeader
          badge="Security Architecture"
          title="Defense-in-Depth for Event Media & Biometrics"
          subtitle="Built with strict backend authorization, event isolation, and transparent data governance."
        />
        <section className="mx-auto grid max-w-5xl gap-6 px-4 py-16 sm:grid-cols-2 sm:px-6 lg:px-8">
          {CONTROLS.map((c) => (
            <Card key={c.title} className="p-6">
              <h2 className="font-display text-lg font-bold">{c.title}</h2>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{c.body}</p>
            </Card>
          ))}
        </section>
      </main>
      <Footer />
    </div>
  );
}
