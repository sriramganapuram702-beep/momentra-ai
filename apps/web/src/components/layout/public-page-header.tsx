import { Badge } from "@/components/ui/badge";

interface PublicPageHeaderProps {
  badge: string;
  title: string;
  subtitle: string;
}

export function PublicPageHeader({ badge, title, subtitle }: PublicPageHeaderProps) {
  return (
    <section className="hero-grid-bg border-b border-border/60 py-16">
      <div className="mx-auto max-w-4xl px-4 text-center sm:px-6 lg:px-8">
        <Badge className="mb-4">{badge}</Badge>
        <h1 className="font-display text-3xl font-extrabold tracking-tight sm:text-5xl">
          {title}
        </h1>
        <p className="mx-auto mt-4 max-w-2xl text-base text-muted-foreground sm:text-lg">
          {subtitle}
        </p>
      </div>
    </section>
  );
}
