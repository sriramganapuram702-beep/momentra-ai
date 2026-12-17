import { PricingSection } from "@/components/landing/pricing-section";
import { Footer } from "@/components/layout/footer";
import { Navbar } from "@/components/layout/navbar";
import { PublicPageHeader } from "@/components/layout/public-page-header";

export default function PricingPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="flex-1">
        <PublicPageHeader
          badge="Plans & Billing"
          title="Transparent SaaS Tiers"
          subtitle="Live plan limits backed by verified payment workflows via Stripe or Razorpay."
        />
        <PricingSection />
      </main>
      <Footer />
    </div>
  );
}
