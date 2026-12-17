import Link from "next/link";
import { OtpAuthCard } from "@/components/auth/otp-auth-card";
import { Footer } from "@/components/layout/footer";
import { Navbar } from "@/components/layout/navbar";

export default function PhotographerAuthPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="hero-grid-bg flex flex-1 flex-col items-center justify-center px-4 py-16">
        <OtpAuthCard
          purpose="photographer_auth"
          badgeText="Photographer Studio"
          title="Access Your Studio Workspace"
          subtitle="Manage events, generate QR codes, upload thousands of photos, and monitor AI indexing."
          redirectTo="/photographer"
        />
        <p className="mt-6 text-xs text-muted-foreground">
          Looking for your photos as an attendee?{" "}
          <Link href="/auth/attendee" className="text-primary hover:underline">
            Switch to Attendee Finder
          </Link>
        </p>
      </main>
      <Footer />
    </div>
  );
}
