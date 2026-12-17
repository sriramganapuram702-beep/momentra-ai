"use client";

import Link from "next/link";
import { useState } from "react";
import { Aperture, Menu, X } from "lucide-react";
import { AccountMenu } from "@/components/layout/account-menu";
import { Button } from "@/components/ui/button";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { useAuth } from "@/hooks/use-auth";

const NAV_LINKS = [
  { href: "/features", label: "Features" },
  { href: "/pricing", label: "Pricing" },
  { href: "/security", label: "Security" },
  { href: "/about", label: "About" },
  { href: "/help", label: "Help" },
];

export function Navbar() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { user, logout } = useAuth();

  const portalHref =
    user?.role === "super_admin"
      ? "/admin"
      : user?.role === "photographer"
      ? "/photographer"
      : "/attendee";

  return (
    <header className="sticky top-0 z-50 w-full border-b border-border/60 bg-background/80 backdrop-blur-xl">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        <Link href="/" className="flex items-center gap-2.5 group">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-sky-500 text-white shadow-md shadow-indigo-500/25 transition-transform group-hover:scale-105">
            <Aperture className="h-5 w-5" />
          </span>
          <div className="flex flex-col">
            <span className="font-display text-base font-bold tracking-tight">
              MOMENTRA <span className="text-primary">AI</span>
            </span>
            <span className="hidden text-[10px] tracking-widest text-muted-foreground sm:block">
              EVERY MOMENT. FOUND.
            </span>
          </div>
        </Link>

        <nav className="hidden items-center gap-7 md:flex" aria-label="Primary navigation">
          {NAV_LINKS.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="text-sm font-medium text-muted-foreground transition-colors hover:text-foreground"
            >
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="hidden items-center gap-2.5 md:flex">
          <ThemeToggle />
          {user ? (
            <>
              <Link href={portalHref}>
                <Button variant="secondary" size="sm">
                  Dashboard
                </Button>
              </Link>
              <AccountMenu />
            </>
          ) : (
            <>
              <Link href="/auth/photographer">
                <Button variant="ghost" size="sm">
                  Photographer Portal
                </Button>
              </Link>
              <Link href="/auth/attendee">
                <Button variant="accent" size="sm">
                  Find My Photos
                </Button>
              </Link>
            </>
          )}
        </div>

        <div className="flex items-center gap-2 md:hidden">
          <ThemeToggle />
          <Button
            variant="ghost"
            size="icon"
            aria-label="Toggle menu"
            onClick={() => setMobileOpen((prev) => !prev)}
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </Button>
        </div>
      </div>

      {mobileOpen && (
        <div className="border-t border-border/60 bg-background px-4 py-4 md:hidden">
          <nav className="flex flex-col gap-3">
            {NAV_LINKS.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className="rounded-lg px-2 py-1.5 text-sm font-medium text-muted-foreground hover:bg-secondary hover:text-foreground"
              >
                {item.label}
              </Link>
            ))}
            <div className="mt-2 flex flex-col gap-2 border-t border-border/60 pt-3">
              {user ? (
                <>
                  <Link href={portalHref} onClick={() => setMobileOpen(false)}>
                    <Button variant="accent" className="w-full">
                      Open Profile &amp; Dashboard ({user.full_name || user.email})
                    </Button>
                  </Link>
                  <Button
                    variant="outline"
                    className="w-full"
                    onClick={async () => {
                      await logout();
                      setMobileOpen(false);
                    }}
                  >
                    Logout
                  </Button>
                </>
              ) : (
                <>
                  <Link href="/auth/photographer" onClick={() => setMobileOpen(false)}>
                    <Button variant="outline" className="w-full">
                      I&apos;m a Photographer
                    </Button>
                  </Link>
                  <Link href="/auth/attendee" onClick={() => setMobileOpen(false)}>
                    <Button variant="accent" className="w-full">
                      Find My Photos
                    </Button>
                  </Link>
                </>
              )}
            </div>
          </nav>
        </div>
      )}
    </header>
  );
}
