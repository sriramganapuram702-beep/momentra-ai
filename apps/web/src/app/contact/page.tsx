"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { CheckCircle2, Send } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Footer } from "@/components/layout/footer";
import { Navbar } from "@/components/layout/navbar";
import { PublicPageHeader } from "@/components/layout/public-page-header";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api, ApiClientError } from "@/lib/api";

const contactSchema = z.object({
  email: z.string().email("Please enter a valid email address"),
  subject: z.string().min(3, "Subject must be at least 3 characters").max(220),
  category: z.enum(["general", "sales", "support", "privacy"]),
  message: z.string().min(10, "Message must be at least 10 characters").max(4000),
});

type ContactFormValues = z.infer<typeof contactSchema>;

export default function ContactPage() {
  const [submittedId, setSubmittedId] = useState<string | null>(null);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ContactFormValues>({
    resolver: zodResolver(contactSchema),
    defaultValues: { category: "general" },
  });

  const onSubmit = async (values: ContactFormValues) => {
    setServerError(null);
    try {
      const res = await api.post<{ id: string; status: string }>(
        "/api/v1/public/contact",
        values
      );
      setSubmittedId(res.id);
      reset();
    } catch (err) {
      setServerError(
        err instanceof ApiClientError ? err.message : "Failed to submit request."
      );
    }
  };

  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="flex-1">
        <PublicPageHeader
          badge="Contact"
          title="Talk to the MOMENTRA AI Team"
          subtitle="Commercial onboarding, enterprise plans, privacy inquiries, or technical support."
        />

        <section className="mx-auto max-w-2xl px-4 py-16 sm:px-6 lg:px-8">
          <Card className="p-6 sm:p-8">
            {submittedId ? (
              <div className="space-y-4 py-6 text-center">
                <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-400" />
                <h2 className="font-display text-2xl font-bold">Inquiry Received</h2>
                <p className="text-sm text-muted-foreground">
                  Your support ticket has been persisted in our database. Reference ID:{" "}
                  <code className="rounded bg-secondary px-2 py-0.5 text-foreground">
                    {submittedId}
                  </code>
                </p>
                <Button variant="outline" onClick={() => setSubmittedId(null)}>
                  Send Another Message
                </Button>
              </div>
            ) : (
              <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
                {serverError && (
                  <div className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
                    {serverError}
                  </div>
                )}

                <div>
                  <label className="mb-1.5 block text-sm font-medium">Work Email</label>
                  <Input placeholder="studio@example.com" {...register("email")} />
                  {errors.email && (
                    <p className="mt-1 text-xs text-destructive">{errors.email.message}</p>
                  )}
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="mb-1.5 block text-sm font-medium">Category</label>
                    <select
                      {...register("category")}
                      className="flex h-11 w-full rounded-xl border border-input bg-background/80 px-3.5 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    >
                      <option value="general">General Inquiry</option>
                      <option value="sales">Commercial / Enterprise</option>
                      <option value="support">Technical Support</option>
                      <option value="privacy">Privacy &amp; Data Request</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1.5 block text-sm font-medium">Subject</label>
                    <Input placeholder="How can we help?" {...register("subject")} />
                    {errors.subject && (
                      <p className="mt-1 text-xs text-destructive">{errors.subject.message}</p>
                    )}
                  </div>
                </div>

                <div>
                  <label className="mb-1.5 block text-sm font-medium">Message</label>
                  <textarea
                    rows={5}
                    placeholder="Share your event scale, studio requirements, or question..."
                    {...register("message")}
                    className="w-full rounded-xl border border-input bg-background/80 px-3.5 py-2.5 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  />
                  {errors.message && (
                    <p className="mt-1 text-xs text-destructive">{errors.message.message}</p>
                  )}
                </div>

                <Button type="submit" variant="accent" className="w-full" disabled={isSubmitting}>
                  <Send className="h-4 w-4" />
                  {isSubmitting ? "Submitting..." : "Submit Inquiry"}
                </Button>
              </form>
            )}
          </Card>
        </section>
      </main>
      <Footer />
    </div>
  );
}
