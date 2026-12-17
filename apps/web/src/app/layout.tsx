import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "@/components/providers";

export const metadata: Metadata = {
  title: {
    default: "MOMENTRA AI — Every Moment. Every Memory. Found.",
    template: "%s | MOMENTRA AI",
  },
  description:
    "Your Moments Are Waiting. Find Them Instantly. Intelligent AI-powered event photography discovery and management SaaS for photographers and attendees.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="min-h-screen font-sans">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
