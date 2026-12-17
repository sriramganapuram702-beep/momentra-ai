import { OtpAuthCard } from "@/components/auth/otp-auth-card";
import { Footer } from "@/components/layout/footer";
import { Navbar } from "@/components/layout/navbar";

export default function AdminAuthPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="hero-grid-bg flex flex-1 flex-col items-center justify-center px-4 py-16">
        <OtpAuthCard
          purpose="admin_auth"
          badgeText="Super Admin"
          title="Platform Administration"
          subtitle="Restricted to authorized MOMENTRA AI platform administrators."
          redirectTo="/admin"
        />
      </main>
      <Footer />
    </div>
  );
}
