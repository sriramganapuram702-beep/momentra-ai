import Link from "next/link";
import { OtpAuthCard } from "@/components/auth/otp-auth-card";
import { Footer } from "@/components/layout/footer";
import { Navbar } from "@/components/layout/navbar";

export default function AttendeeAuthPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="hero-grid-bg flex flex-1 flex-col items-center justify-center px-4 py-16">
        <OtpAuthCard
          purpose="attendee_auth"
          badgeText="Attendee Access"
          title="Find Your Event Photos"
          subtitle="Verify your email with a one-time code to join your event, confirm consent, and discover your photographs."
          redirectTo="/attendee"
        />
        <p className="mt-6 text-xs text-muted-foreground">
          Are you an event photographer?{" "}
          <Link href="/auth/photographer" className="text-primary hover:underline">
            Sign in to Photographer Studio
          </Link>
        </p>
      </main>
      <Footer />
    </div>
  );
}
