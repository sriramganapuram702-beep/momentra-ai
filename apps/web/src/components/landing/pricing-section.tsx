"use client";

import { useQuery } from "@tanstack/react-query";
import { Check, Sparkles } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, type PublicPlan } from "@/lib/api";
import { formatBytes, formatCurrency } from "@/lib/utils";

export function PricingSection() {
  const [annual, setAnnual] = useState(false);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["public-plans"],
    queryFn: () => api.get<{ plans: PublicPlan[] }>("/api/v1/public/plans"),
  });

  const plans = data?.plans ?? [];

  return (
    <section id="pricing" className="mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-2xl text-center">
        <Badge className="mb-3">Commercial SaaS Plans</Badge>
        <h2 className="font-display text-3xl font-bold tracking-tight sm:text-4xl">
          Predictable Pricing Built for Every Studio Scale
        </h2>
        <p className="mt-3 text-muted-foreground">
          Start free and scale effortlessly from boutique weddings to multi-photographer enterprise festivals.
        </p>

        <div className="mt-6 inline-flex items-center gap-2 rounded-full border border-border bg-card p-1">
          <button
            type="button"
            onClick={() => setAnnual(false)}
            className={`rounded-full px-4 py-1.5 text-sm font-medium transition-colors ${
              !annual ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"
            }`}
          >
            Monthly
          </button>
          <button
            type="button"
            onClick={() => setAnnual(true)}
            className={`rounded-full px-4 py-1.5 text-sm font-medium transition-colors ${
              annual ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"
            }`}
          >
            Annual (2 months free)
          </button>
        </div>
      </div>

      {isLoading && (
        <div className="mt-12 grid gap-6 md:grid-cols-2 lg:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-96 animate-pulse rounded-2xl border border-border bg-card/60" />
          ))}
        </div>
      )}

      {isError && (
        <Card className="mt-12 p-8 text-center">
          <p className="text-sm text-muted-foreground">
            Unable to load live subscription tiers from the backend API right now. Ensure the FastAPI service is running on port 8000.
          </p>
        </Card>
      )}

      {!isLoading && !isError && plans.length > 0 && (
        <div className="mt-12 grid gap-6 md:grid-cols-2 lg:grid-cols-4">
          {plans.map((plan) => {
            const isPopular = plan.code === "professional";
            const priceCents = annual ? Math.round(plan.annual_price_cents / 12) : plan.monthly_price_cents;
            return (
              <Card
                key={plan.id}
                className={`relative flex flex-col justify-between transition-transform duration-200 hover:-translate-y-1 ${
                  isPopular ? "border-primary/70 shadow-xl shadow-primary/10" : ""
                }`}
              >
                {isPopular && (
                  <div className="absolute -top-3 left-1/2 -translate-x-1/2">
                    <Badge variant="default" className="bg-primary text-primary-foreground shadow">
                      <Sparkles className="h-3 w-3" />
                      Most Popular
                    </Badge>
                  </div>
                )}
                <div>
                  <CardHeader>
                    <CardTitle className="flex items-center justify-between">
                      <span>{plan.name}</span>
                    </CardTitle>
                    <CardDescription>
                      Up to {plan.max_events} active events &bull; {formatBytes(plan.max_storage_bytes)}
                    </CardDescription>
                    <div className="pt-4">
                      <span className="font-display text-4xl font-bold">
                        {formatCurrency(priceCents, plan.currency)}
                      </span>
                      <span className="text-sm text-muted-foreground">/month</span>
                    </div>
                  </CardHeader>
                  <CardContent>
                    <ul className="space-y-2.5 text-sm">
                      {plan.features.map((feat) => (
                        <li key={feat} className="flex items-start gap-2.5">
                          <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                          <span className="text-muted-foreground">{feat}</span>
                        </li>
                      ))}
                    </ul>
                  </CardContent>
                </div>
                <div className="p-6 pt-0">
                  <Link href="/auth/photographer">
                    <Button
                      variant={isPopular ? "accent" : "secondary"}
                      className="w-full"
                    >
                      {plan.monthly_price_cents === 0 ? "Start Free" : `Choose ${plan.name}`}
                    </Button>
                  </Link>
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </section>
  );
}
