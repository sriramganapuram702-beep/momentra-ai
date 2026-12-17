"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Camera,
  CheckCircle2,
  LogOut,
  MessageSquare,
  Shield,
  Users,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { useAuth } from "@/hooks/use-auth";
import { api } from "@/lib/api";
import { formatBytes } from "@/lib/utils";

export default function SuperAdminPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user, isLoading: authLoading, logout } = useAuth();
  const [tab, setTab] = useState<"overview" | "photographers" | "audit" | "support">("overview");

  const overviewQuery = useQuery({
    queryKey: ["admin-overview"],
    queryFn: () =>
      api.get<{
        users: { total: number; photographers: number; attendees: number };
        events: { total: number; active: number };
        media: {
          total_photos: number;
          processed_photos: number;
          failed_photos: number;
          total_faces: number;
          total_storage_bytes: number;
        };
        ai_searches: { total_sessions: number; reported_false_matches: number };
        support_open: number;
      }>("/api/v1/admin/overview"),
    enabled: !!user && user.role === "super_admin",
  });

  const photographersQuery = useQuery({
    queryKey: ["admin-photographers"],
    queryFn: () =>
      api.get<{
        photographers: Array<{
          id: string;
          email: string;
          full_name: string | null;
          status: string;
          studio_name: string | null;
          storage_used_bytes: number;
        }>;
      }>("/api/v1/admin/photographers"),
    enabled: !!user && user.role === "super_admin" && tab === "photographers",
  });

  const auditQuery = useQuery({
    queryKey: ["admin-audit"],
    queryFn: () =>
      api.get<{
        logs: Array<{
          id: string;
          actor_user_id: string | null;
          action: string;
          resource_type: string;
          created_at: string;
        }>;
      }>("/api/v1/admin/audit-logs"),
    enabled: !!user && user.role === "super_admin" && tab === "audit",
  });

  const supportQuery = useQuery({
    queryKey: ["admin-support"],
    queryFn: () =>
      api.get<{
        requests: Array<{
          id: string;
          email: string;
          subject: string;
          category: string;
          message: string;
          status: string;
        }>;
      }>("/api/v1/admin/support"),
    enabled: !!user && user.role === "super_admin" && tab === "support",
  });

  const suspendMutation = useMutation({
    mutationFn: ({ id, suspend }: { id: string; suspend: boolean }) =>
      api.post(`/api/v1/admin/users/${id}/${suspend ? "suspend" : "restore"}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-photographers"] });
    },
  });

  const resolveSupportMutation = useMutation({
    mutationFn: (id: string) =>
      api.patch(`/api/v1/admin/support/${id}`, { status: "resolved" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-support"] });
      queryClient.invalidateQueries({ queryKey: ["admin-overview"] });
    },
  });

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="h-10 w-10 animate-spin rounded-full border-2 border-primary border-t-transparent" />
      </div>
    );
  }

  if (!user || user.role !== "super_admin") {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center px-4 text-center">
        <Card className="max-w-md p-8">
          <Shield className="mx-auto h-10 w-10 text-primary" />
          <h1 className="mt-4 font-display text-2xl font-bold">Super Admin Access Only</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Sign in with an authorized platform administrator email to access global telemetry and moderation.
          </p>
          <Link href="/auth/admin" className="mt-6 block">
            <Button variant="accent" className="w-full">
              Admin Sign In
            </Button>
          </Link>
        </Card>
      </div>
    );
  }

  const ov = overviewQuery.data;

  return (
    <div className="min-h-screen bg-background">
      <header className="sticky top-0 z-30 border-b border-border/60 bg-background/85 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <Shield className="h-5 w-5 text-primary" />
            <span className="font-display text-base font-bold">MOMENTRA AI — Super Admin</span>
          </div>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <Button
              variant="ghost"
              size="sm"
              onClick={async () => {
                await logout();
                router.push("/");
              }}
            >
              <LogOut className="h-4 w-4" />
              Sign Out
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
        <div className="flex flex-wrap gap-2">
          {[
            { id: "overview", label: "Platform Overview", icon: Activity },
            { id: "photographers", label: "Photographers", icon: Users },
            { id: "audit", label: "Audit Logs", icon: Camera },
            { id: "support", label: "Support Queue", icon: MessageSquare },
          ].map((item) => {
            const Icon = item.icon;
            return (
              <Button
                key={item.id}
                size="sm"
                variant={tab === item.id ? "accent" : "secondary"}
                onClick={() => setTab(item.id as typeof tab)}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </Button>
            );
          })}
        </div>

        {tab === "overview" && ov && (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="p-5">
              <div className="text-xs text-muted-foreground">Total Users</div>
              <div className="mt-1 font-display text-3xl font-bold">{ov.users.total}</div>
              <div className="mt-1 text-xs text-muted-foreground">
                {ov.users.photographers} studios &bull; {ov.users.attendees} attendees
              </div>
            </Card>
            <Card className="p-5">
              <div className="text-xs text-muted-foreground">Events &amp; Photos</div>
              <div className="mt-1 font-display text-3xl font-bold">{ov.events.total}</div>
              <div className="mt-1 text-xs text-muted-foreground">
                {ov.media.processed_photos}/{ov.media.total_photos} photos indexed
              </div>
            </Card>
            <Card className="p-5">
              <div className="text-xs text-muted-foreground">Storage &amp; Faces</div>
              <div className="mt-1 font-display text-2xl font-bold">
                {formatBytes(ov.media.total_storage_bytes)}
              </div>
              <div className="mt-1 text-xs text-muted-foreground">
                {ov.media.total_faces} faces &bull; {ov.media.failed_photos} failed jobs
              </div>
            </Card>
            <Card className="p-5">
              <div className="text-xs text-muted-foreground">AI Searches &amp; Support</div>
              <div className="mt-1 font-display text-3xl font-bold">
                {ov.ai_searches.total_sessions}
              </div>
              <div className="mt-1 text-xs text-muted-foreground">
                {ov.ai_searches.reported_false_matches} false-match reports &bull; {ov.support_open} open tickets
              </div>
            </Card>
          </div>
        )}

        {tab === "photographers" && (
          <Card className="p-6">
            <h2 className="font-display text-lg font-bold">Photographer Accounts</h2>
            <div className="mt-4 space-y-2">
              {(photographersQuery.data?.photographers ?? []).map((p) => (
                <div
                  key={p.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border/60 p-4 text-sm"
                >
                  <div>
                    <div className="font-semibold">{p.studio_name || p.email}</div>
                    <div className="text-xs text-muted-foreground">
                      {p.email} &bull; {formatBytes(p.storage_used_bytes)}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={p.status === "active" ? "success" : "warning"}>
                      {p.status}
                    </Badge>
                    <Button
                      size="sm"
                      variant={p.status === "active" ? "destructive" : "outline"}
                      onClick={() =>
                        suspendMutation.mutate({ id: p.id, suspend: p.status === "active" })
                      }
                    >
                      {p.status === "active" ? "Suspend" : "Restore"}
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          </Card>
        )}

        {tab === "audit" && (
          <Card className="p-6">
            <h2 className="font-display text-lg font-bold">Platform Audit Logs</h2>
            <div className="mt-4 space-y-2 text-xs">
              {(auditQuery.data?.logs ?? []).map((l) => (
                <div
                  key={l.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border/50 px-3 py-2"
                >
                  <span className="font-mono font-semibold text-primary">{l.action}</span>
                  <span className="text-muted-foreground">{l.resource_type}</span>
                  <span className="text-muted-foreground">
                    {new Date(l.created_at).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          </Card>
        )}

        {tab === "support" && (
          <Card className="p-6">
            <h2 className="font-display text-lg font-bold">Support &amp; Complaint Tickets</h2>
            <div className="mt-4 space-y-3">
              {(supportQuery.data?.requests ?? []).map((r) => (
                <div
                  key={r.id}
                  className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-border/60 p-4 text-sm"
                >
                  <div className="space-y-1">
                    <div className="font-semibold">{r.subject}</div>
                    <div className="text-xs text-muted-foreground">
                      {r.email} &bull; {r.category}
                    </div>
                    <p className="text-xs text-muted-foreground">{r.message}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={r.status === "resolved" ? "success" : "warning"}>
                      {r.status}
                    </Badge>
                    {r.status !== "resolved" && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => resolveSupportMutation.mutate(r.id)}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Mark Resolved
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        )}
      </main>
    </div>
  );
}
