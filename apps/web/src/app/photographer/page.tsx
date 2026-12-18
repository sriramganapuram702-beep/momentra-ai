"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  Bell,
  Camera,
  CheckCircle2,
  CreditCard,
  FolderPlus,
  HardDrive,
  LayoutDashboard,
  LogOut,
  Menu,
  Palette,
  Plus,
  QrCode,
  ScanFace,
  Search,
  Sparkles,
  Trash2,
  UserCircle2,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AccountMenu } from "@/components/layout/account-menu";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { useAuth } from "@/hooks/use-auth";
import { api, ApiClientError, type PublicPlan } from "@/lib/api";
import { formatBytes, formatCurrency } from "@/lib/utils";

interface EventItem {
  id: string;
  public_code: string;
  title: string;
  category: string;
  location: string | null;
  status: string;
  event_url: string;
  qr_url: string;
  stats: {
    total_photos: number;
    processed_photos: number;
    total_faces: number;
    total_searches: number;
    total_downloads: number;
  };
  created_at: string;
}

interface DashboardData {
  metrics: {
    total_events: number;
    active_events: number;
    total_photos: number;
    processed_photos: number;
    total_faces: number;
    total_searches: number;
    total_downloads: number;
    storage_used_bytes: number;
    storage_limit_bytes: number;
    max_events_limit: number;
    unread_notifications: number;
  };
  recent_activity: Array<{
    id: string;
    action: string;
    resource_type: string;
    created_at: string;
  }>;
}

const CATEGORIES = [
  { value: "weddings", label: "Weddings" },
  { value: "engagements", label: "Engagements" },
  { value: "birthdays", label: "Birthdays" },
  { value: "college_festivals", label: "College Festivals" },
  { value: "college_graduations", label: "College Graduations" },
  { value: "corporate_events", label: "Corporate Events" },
  { value: "conferences", label: "Conferences" },
  { value: "sports_events", label: "Sports Events" },
  { value: "family_celebrations", label: "Family Celebrations" },
  { value: "other", label: "Other Events" },
];

export default function PhotographerDashboardPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { auth, user, isLoading: authLoading, logout } = useAuth();

  const [tab, setTab] = useState<"overview" | "events" | "analytics" | "branding" | "billing" | "profile">("overview");
  const [profileFullName, setProfileFullName] = useState("");
  const [profileBio, setProfileBio] = useState("");
  const [profileWebsite, setProfileWebsite] = useState("");
  const [profileSaved, setProfileSaved] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  // Event creation state
  const [newTitle, setNewTitle] = useState("");
  const [newCategory, setNewCategory] = useState("weddings");
  const [newLocation, setNewLocation] = useState("");
  const [newDescription, setNewDescription] = useState("");
  const [newEventDate, setNewEventDate] = useState("");
  const [newExpiresAt, setNewExpiresAt] = useState("");
  const [newAccessMode, setNewAccessMode] = useState("public_code");
  const [newPasscode, setNewPasscode] = useState("");
  const [newWatermark, setNewWatermark] = useState(false);

  // Branding state
  const [studioName, setStudioName] = useState("");
  const [watermarkText, setWatermarkText] = useState("");
  const [brandColor, setBrandColor] = useState("#6366F1");
  const [brandingSaved, setBrandingSaved] = useState(false);
  const [billingMessage, setBillingMessage] = useState<string | null>(null);
  const [notificationsOpen, setNotificationsOpen] = useState(false);

  useEffect(() => {
    if (user?.full_name) setProfileFullName(user.full_name);
    if (auth?.photographer_profile) {
      if (auth.photographer_profile.studio_name) setStudioName(auth.photographer_profile.studio_name);
      if (auth.photographer_profile.watermark_text) setWatermarkText(auth.photographer_profile.watermark_text);
      if (auth.photographer_profile.brand_primary_color) setBrandColor(auth.photographer_profile.brand_primary_color);
      if (auth.photographer_profile.bio) setProfileBio(auth.photographer_profile.bio);
      if (auth.photographer_profile.website_url) setProfileWebsite(auth.photographer_profile.website_url);
    }
  }, [user?.full_name, auth?.photographer_profile]);

  const dashboardQuery = useQuery({
    queryKey: ["photographer-dashboard"],
    queryFn: () => api.get<DashboardData>("/api/v1/photographers/dashboard"),
    enabled: !!user && (user.role === "photographer" || user.role === "super_admin"),
  });

  const eventsQuery = useQuery({
    queryKey: ["photographer-events"],
    queryFn: () => api.get<{ events: EventItem[] }>("/api/v1/events"),
    enabled: !!user && (user.role === "photographer" || user.role === "super_admin"),
  });

  const analyticsQuery = useQuery({
    queryKey: ["photographer-analytics"],
    queryFn: () =>
      api.get<{
        events_analytics: Array<{
          event_id: string;
          title: string;
          public_code: string;
          photos: number;
          processed_photos: number;
          faces: number;
          attendees_joined: number;
          searches: number;
          downloads: number;
        }>;
      }>("/api/v1/photographers/analytics"),
    enabled: !!user && tab === "analytics",
  });

  const plansQuery = useQuery({
    queryKey: ["public-plans"],
    queryFn: () => api.get<{ plans: PublicPlan[] }>("/api/v1/public/plans"),
    enabled: tab === "billing",
  });

  const billingQuery = useQuery({
    queryKey: ["photographer-billing"],
    queryFn: () =>
      api.get<{
        payments: Array<{
          id: string;
          provider: string;
          provider_payment_id: string;
          amount_cents: number;
          currency: string;
          status: string;
          created_at: string;
        }>;
      }>("/api/v1/photographers/billing"),
    enabled: !!user && tab === "billing",
  });

  const notificationsQuery = useQuery({
    queryKey: ["photographer-notifications"],
    queryFn: () =>
      api.get<{
        notifications: Array<{
          id: string;
          title: string;
          message: string;
          is_read: boolean;
          created_at: string;
        }>;
      }>("/api/v1/photographers/notifications"),
    enabled: !!user && notificationsOpen,
  });

  const createEventMutation = useMutation({
    mutationFn: () =>
      api.post<EventItem>("/api/v1/events", {
        title: newTitle,
        category: newCategory,
        location: newLocation || undefined,
        description: newDescription || undefined,
        event_date: newEventDate ? new Date(newEventDate).toISOString() : undefined,
        expires_at: newExpiresAt ? new Date(newExpiresAt).toISOString() : undefined,
        access_mode: newAccessMode,
        access_passcode: newAccessMode === "passcode" ? newPasscode : undefined,
        watermark_enabled: newWatermark,
      }),
    onSuccess: (created) => {
      setShowCreateModal(false);
      setNewTitle("");
      setNewDescription("");
      setNewLocation("");
      setNewEventDate("");
      setNewExpiresAt("");
      setNewPasscode("");
      setCreateError(null);
      queryClient.invalidateQueries({ queryKey: ["photographer-events"] });
      queryClient.invalidateQueries({ queryKey: ["photographer-dashboard"] });
      router.push(`/photographer/events/${created.id}`);
    },
    onError: (err) => {
      setCreateError(err instanceof ApiClientError ? err.message : "Failed to create event");
    },
  });

  const deleteEventMutation = useMutation({
    mutationFn: (id: string) => api.delete(`/api/v1/events/${id}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["photographer-events"] });
      queryClient.invalidateQueries({ queryKey: ["photographer-dashboard"] });
    },
  });

  const saveBrandingMutation = useMutation({
    mutationFn: () =>
      api.patch("/api/v1/photographers/branding", {
        studio_name: studioName || auth?.photographer_profile?.studio_name,
        watermark_text: watermarkText || auth?.photographer_profile?.watermark_text,
        brand_primary_color: brandColor,
      }),
    onSuccess: () => {
      setBrandingSaved(true);
      queryClient.invalidateQueries({ queryKey: ["auth-me"] });
      setTimeout(() => setBrandingSaved(false), 3000);
    },
  });

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="h-10 w-10 animate-spin rounded-full border-2 border-primary border-t-transparent" />
      </div>
    );
  }

  if (!user || (user.role !== "photographer" && user.role !== "super_admin")) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center px-4 text-center">
        <Card className="max-w-md p-8">
          <Camera className="mx-auto h-10 w-10 text-primary" />
          <h1 className="mt-4 font-display text-2xl font-bold">Photographer Sign-In Required</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Sign in with your studio email OTP to access your events, bulk uploads, and analytics.
          </p>
          <Link href="/auth/photographer" className="mt-6 block">
            <Button variant="accent" className="w-full">
              Go to Photographer Sign In
            </Button>
          </Link>
        </Card>
      </div>
    );
  }

  const metrics = dashboardQuery.data?.metrics;
  const events = (eventsQuery.data?.events ?? []).filter(
    (e) =>
      !searchTerm ||
      e.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      e.public_code.toLowerCase().includes(searchTerm.toLowerCase())
  );
  const storagePct = metrics
    ? Math.min(100, Math.round((metrics.storage_used_bytes / Math.max(1, metrics.storage_limit_bytes)) * 100))
    : 0;

  return (
    <div className="flex min-h-screen bg-background">
      {/* Collapsible Sidebar */}
      <aside
        className={`hidden flex-col border-r border-border/70 bg-card/60 transition-all md:flex ${
          sidebarCollapsed ? "w-20" : "w-64"
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-border/60 px-4">
          {!sidebarCollapsed && (
            <Link href="/" className="font-display text-base font-bold tracking-tight">
              MOMENTRA <span className="text-primary">AI</span>
            </Link>
          )}
          <Button
            variant="ghost"
            size="icon"
            aria-label="Toggle sidebar"
            onClick={() => setSidebarCollapsed((c) => !c)}
          >
            <Menu className="h-4 w-4" />
          </Button>
        </div>

        <nav className="flex-1 space-y-1.5 p-3">
          {[
            { id: "overview", label: "Overview", icon: LayoutDashboard },
            { id: "events", label: "My Events", icon: FolderPlus },
            { id: "analytics", label: "Analytics", icon: BarChart3 },
            { id: "branding", label: "Studio Branding", icon: Palette },
            { id: "billing", label: "Subscription", icon: CreditCard },
            { id: "profile", label: "User Profile", icon: UserCircle2 },
          ].map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setTab(item.id as typeof tab)}
                className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors ${
                  active
                    ? "bg-primary/15 text-primary"
                    : "text-muted-foreground hover:bg-secondary hover:text-foreground"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!sidebarCollapsed && <span>{item.label}</span>}
              </button>
            );
          })}
        </nav>

        <div className="border-t border-border/60 p-3">
          <Button
            variant="ghost"
            className="w-full justify-start gap-3 text-muted-foreground"
            onClick={async () => {
              await logout();
              router.push("/");
            }}
          >
            <LogOut className="h-4 w-4 shrink-0" />
            {!sidebarCollapsed && <span>Sign Out</span>}
          </Button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-border/60 bg-background/85 px-4 backdrop-blur-xl sm:px-6">
          <div className="flex flex-1 items-center gap-3">
            <div className="relative w-full max-w-sm">
              <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
              <Input
                placeholder="Search events or Event IDs..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="h-10 pl-9"
              />
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <Badge variant="outline" className="hidden sm:inline-flex">
              {auth?.subscription?.plan.name ?? "Free"} Plan
            </Badge>
            <div className="relative">
              <Button
                variant="ghost"
                size="icon"
                aria-label="Notifications"
                onClick={() => setNotificationsOpen((prev) => !prev)}
              >
                <Bell className="h-4 w-4" />
                {(metrics?.unread_notifications ?? 0) > 0 && (
                  <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-primary" />
                )}
              </Button>
              {notificationsOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-2xl border border-border bg-card p-3 shadow-2xl">
                  <div className="mb-2 flex items-center justify-between text-xs font-semibold">
                    <span>Notifications</span>
                    <button
                      type="button"
                      onClick={() => setNotificationsOpen(false)}
                      className="text-muted-foreground hover:text-foreground"
                    >
                      Close
                    </button>
                  </div>
                  {(notificationsQuery.data?.notifications ?? []).length === 0 ? (
                    <p className="py-4 text-center text-xs text-muted-foreground">
                      No studio notifications yet.
                    </p>
                  ) : (
                    <div className="max-h-64 space-y-2 overflow-y-auto text-xs">
                      {(notificationsQuery.data?.notifications ?? []).map((n) => (
                        <button
                          key={n.id}
                          type="button"
                          onClick={async () => {
                            if (!n.is_read) {
                              await api.post(`/api/v1/photographers/notifications/${n.id}/read`);
                              queryClient.invalidateQueries({ queryKey: ["photographer-notifications"] });
                              queryClient.invalidateQueries({ queryKey: ["photographer-dashboard"] });
                            }
                          }}
                          className={`w-full rounded-xl border px-3 py-2 text-left transition-colors ${
                            n.is_read ? "border-border/50 opacity-75" : "border-primary/40 bg-primary/5"
                          }`}
                        >
                          <div className="font-semibold">{n.title}</div>
                          <div className="mt-0.5 text-muted-foreground">{n.message}</div>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
            <ThemeToggle />
            <AccountMenu onProfileClick={() => setTab("profile")} />
            <Button variant="accent" size="sm" onClick={() => setShowCreateModal(true)}>
              <Plus className="h-4 w-4" />
              <span className="hidden sm:inline">New Event</span>
            </Button>
          </div>
        </header>

        <main className="flex-1 space-y-8 p-4 sm:p-6 lg:p-8">
          {/* Mobile Tab Bar */}
          <div className="flex gap-2 overflow-x-auto pb-1 md:hidden">
            {(["overview", "events", "analytics", "branding", "billing", "profile"] as const).map((t) => (
              <Button
                key={t}
                size="sm"
                variant={tab === t ? "accent" : "secondary"}
                onClick={() => setTab(t)}
              >
                {t.charAt(0).toUpperCase() + t.slice(1)}
              </Button>
            ))}
          </div>

          {(tab === "overview" || tab === "events") && (
            <>
              <div className="flex flex-wrap items-end justify-between gap-4">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider text-primary">
                    {auth?.photographer_profile?.studio_name || "Photographer Workspace"}
                  </p>
                  <h1 className="font-display text-2xl font-bold sm:text-3xl">
                    Welcome back, {user.full_name || user.email}
                  </h1>
                </div>
                <p className="text-xs text-muted-foreground">
                  All events, photos, and analytics persist in your studio database across sessions.
                </p>
              </div>

              {/* KPI Cards */}
              {tab === "overview" && (
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <Card className="p-5">
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span>Active Events</span>
                      <FolderPlus className="h-4 w-4 text-primary" />
                    </div>
                    <div className="mt-2 font-display text-3xl font-bold">
                      {metrics?.active_events ?? 0}{" "}
                      <span className="text-sm font-normal text-muted-foreground">
                        / {metrics?.max_events_limit ?? 2}
                      </span>
                    </div>
                  </Card>
                  <Card className="p-5">
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span>Indexed Photographs</span>
                      <Camera className="h-4 w-4 text-sky-400" />
                    </div>
                    <div className="mt-2 font-display text-3xl font-bold">
                      {metrics?.processed_photos ?? 0}{" "}
                      <span className="text-sm font-normal text-muted-foreground">
                        / {metrics?.total_photos ?? 0}
                      </span>
                    </div>
                  </Card>
                  <Card className="p-5">
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span>Detected Faces &amp; Searches</span>
                      <ScanFace className="h-4 w-4 text-emerald-400" />
                    </div>
                    <div className="mt-2 font-display text-3xl font-bold">
                      {metrics?.total_faces ?? 0}{" "}
                      <span className="text-sm font-normal text-muted-foreground">
                        ({metrics?.total_searches ?? 0} searches)
                      </span>
                    </div>
                  </Card>
                  <Card className="p-5">
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span>Storage Utilization</span>
                      <HardDrive className="h-4 w-4 text-amber-400" />
                    </div>
                    <div className="mt-2 font-display text-xl font-bold">
                      {formatBytes(metrics?.storage_used_bytes ?? 0)}
                    </div>
                    <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-secondary">
                      <div
                        className="h-full bg-primary transition-all"
                        style={{ width: `${storagePct}%` }}
                      />
                    </div>
                  </Card>
                </div>
              )}

              {/* Events Grid */}
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="font-display text-xl font-bold">
                      My Events ({events.length} Conducted)
                    </h2>
                    <p className="text-xs text-muted-foreground">
                      Total images across your events: {events.reduce((acc, ev) => acc + ev.stats.total_photos, 0)}
                    </p>
                  </div>
                  <Button variant="outline" size="sm" onClick={() => setShowCreateModal(true)}>
                    <Plus className="h-4 w-4" /> Create Event
                  </Button>
                </div>

                {events.length === 0 ? (
                  <Card className="border-dashed p-12 text-center">
                    <Sparkles className="mx-auto h-10 w-10 text-primary/70" />
                    <h3 className="mt-3 font-display text-lg font-bold">No events yet</h3>
                    <p className="mt-1 text-sm text-muted-foreground">
                      Create your first event to generate a scannable QR code and start uploading photos.
                    </p>
                    <Button variant="accent" className="mt-5" onClick={() => setShowCreateModal(true)}>
                      Create First Event
                    </Button>
                  </Card>
                ) : (
                  <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                    {events.map((ev) => (
                      <Card key={ev.id} className="flex flex-col justify-between p-5">
                        <div>
                          <div className="flex items-center justify-between gap-2">
                            <Badge variant="default">{ev.category.replace("_", " ")}</Badge>
                            <span className="font-mono text-xs font-semibold text-sky-400">
                              {ev.public_code}
                            </span>
                          </div>
                          <h3 className="mt-3 font-display text-lg font-bold">{ev.title}</h3>
                          <p className="mt-1 text-xs text-muted-foreground">
                            {ev.location || "Location unspecified"} &bull; {ev.status}
                          </p>
                          <div className="mt-4 grid grid-cols-3 gap-2 rounded-xl bg-secondary/40 p-3 text-center text-xs">
                            <div>
                              <div className="font-bold">{ev.stats.total_photos}</div>
                              <div className="text-muted-foreground">Photos</div>
                            </div>
                            <div>
                              <div className="font-bold">{ev.stats.total_faces}</div>
                              <div className="text-muted-foreground">Faces</div>
                            </div>
                            <div>
                              <div className="font-bold">{ev.stats.total_downloads}</div>
                              <div className="text-muted-foreground">Downloads</div>
                            </div>
                          </div>
                        </div>

                        <div className="mt-4 flex items-center justify-between gap-2 pt-2">
                          <Link href={`/photographer/events/${ev.id}`} className="flex-1">
                            <Button variant="accent" size="sm" className="w-full">
                              Manage &amp; Upload
                            </Button>
                          </Link>
                          <a href={ev.qr_url} target="_blank" rel="noreferrer">
                            <Button variant="outline" size="icon" aria-label="View QR Code">
                              <QrCode className="h-4 w-4" />
                            </Button>
                          </a>
                          <Button
                            variant="ghost"
                            size="icon"
                            aria-label="Delete event"
                            onClick={() => {
                              if (
                                window.confirm(
                                  `Archive and remove "${ev.title}" (${ev.public_code}) from your active events?`
                                )
                              ) {
                                deleteEventMutation.mutate(ev.id);
                              }
                            }}
                          >
                            <Trash2 className="h-4 w-4 text-destructive" />
                          </Button>
                        </div>
                      </Card>
                    ))}
                  </div>
                )}
              </div>

              {/* Recent Activity */}
              {tab === "overview" && (dashboardQuery.data?.recent_activity?.length ?? 0) > 0 && (
                <Card className="p-6">
                  <div className="mb-4 flex items-center gap-2">
                    <Activity className="h-4 w-4 text-primary" />
                    <h3 className="font-display text-base font-bold">Recent Studio Activity</h3>
                  </div>
                  <div className="space-y-2 text-xs">
                    {dashboardQuery.data?.recent_activity.map((act) => (
                      <div
                        key={act.id}
                        className="flex items-center justify-between rounded-lg border border-border/50 px-3 py-2"
                      >
                        <span className="font-medium">{act.action}</span>
                        <span className="text-muted-foreground">
                          {new Date(act.created_at).toLocaleString()}
                        </span>
                      </div>
                    ))}
                  </div>
                </Card>
              )}
            </>
          )}

          {tab === "analytics" && (
            <Card className="p-6">
              <h2 className="font-display text-xl font-bold">Event Engagement Analytics</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Live database metrics across all your uploaded events.
              </p>
              <div className="mt-6 overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-border text-xs text-muted-foreground">
                    <tr>
                      <th className="py-3 pr-4">Event</th>
                      <th className="py-3 pr-4">Code</th>
                      <th className="py-3 pr-4">Photos</th>
                      <th className="py-3 pr-4">Processed</th>
                      <th className="py-3 pr-4">Faces</th>
                      <th className="py-3 pr-4">Guests</th>
                      <th className="py-3 pr-4">Searches</th>
                      <th className="py-3">Downloads</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/60">
                    {(analyticsQuery.data?.events_analytics ?? []).map((row) => {
                      const maxPhotos = Math.max(
                        1,
                        ...(analyticsQuery.data?.events_analytics ?? []).map((r) => r.photos)
                      );
                      const pct = Math.round((row.photos / maxPhotos) * 100);
                      return (
                        <tr key={row.event_id}>
                          <td className="py-3 pr-4 font-medium">
                            <div>{row.title}</div>
                            <div className="mt-1 h-1.5 w-28 overflow-hidden rounded-full bg-secondary">
                              <div className="h-full bg-primary" style={{ width: `${pct}%` }} />
                            </div>
                          </td>
                          <td className="py-3 pr-4 font-mono text-xs">{row.public_code}</td>
                          <td className="py-3 pr-4">{row.photos}</td>
                          <td className="py-3 pr-4">{row.processed_photos}</td>
                          <td className="py-3 pr-4">{row.faces}</td>
                          <td className="py-3 pr-4">{row.attendees_joined}</td>
                          <td className="py-3 pr-4">{row.searches}</td>
                          <td className="py-3">{row.downloads}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {tab === "branding" && (
            <Card className="max-w-xl p-6">
              <h2 className="font-display text-xl font-bold">Studio Branding &amp; Watermark</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Customize your default studio identity and watermark overlay.
              </p>
              <div className="mt-6 space-y-4">
                <div>
                  <label className="mb-1.5 block text-sm font-medium">Studio Name</label>
                  <Input
                    value={studioName}
                    onChange={(e) => setStudioName(e.target.value)}
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-sm font-medium">Default Watermark Text</label>
                  <Input
                    placeholder="e.g. LUMINA STUDIO"
                    value={watermarkText}
                    onChange={(e) => setWatermarkText(e.target.value)}
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-sm font-medium">Brand Accent Color</label>
                  <Input
                    type="color"
                    value={brandColor}
                    onChange={(e) => setBrandColor(e.target.value)}
                    className="h-11 w-24 p-1"
                  />
                </div>
                <div className="flex items-center gap-3">
                  <Button
                    variant="accent"
                    onClick={() => saveBrandingMutation.mutate()}
                    disabled={saveBrandingMutation.isPending}
                  >
                    Save Studio Settings
                  </Button>
                  {brandingSaved && (
                    <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
                      <CheckCircle2 className="h-4 w-4" /> Saved
                    </span>
                  )}
                </div>
              </div>
            </Card>
          )}

          {tab === "billing" && (
            <div className="space-y-6">
              {billingMessage && (
                <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm text-amber-300">
                  {billingMessage}
                </div>
              )}
              <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
                {(plansQuery.data?.plans ?? []).map((p) => {
                  const isCurrent = auth?.subscription?.plan.code === p.code;
                  return (
                    <Card key={p.id} className="flex flex-col justify-between p-5">
                      <div>
                        <div className="flex items-center justify-between">
                          <h3 className="font-display text-lg font-bold">{p.name}</h3>
                          {isCurrent && <Badge variant="success">Current</Badge>}
                        </div>
                        <div className="mt-2 font-display text-2xl font-bold">
                          {formatCurrency(p.monthly_price_cents, p.currency)}
                          <span className="text-xs font-normal text-muted-foreground">/mo</span>
                        </div>
                        <p className="mt-2 text-xs text-muted-foreground">
                          {p.max_events} events &bull; {formatBytes(p.max_storage_bytes)}
                        </p>
                      </div>
                      <Button
                        variant={isCurrent ? "outline" : "accent"}
                        size="sm"
                        className="mt-4 w-full"
                        disabled={isCurrent}
                        onClick={async () => {
                          setBillingMessage(null);
                          try {
                            const res = await api.post<{
                              activated?: boolean;
                              checkout_url?: string;
                            }>("/api/v1/photographers/subscriptions/checkout", {
                              plan_code: p.code,
                              billing_cycle: "monthly",
                            });
                            if (res.checkout_url) {
                              window.location.href = res.checkout_url;
                            } else if (res.activated) {
                              queryClient.invalidateQueries({ queryKey: ["auth-me"] });
                              queryClient.invalidateQueries({ queryKey: ["photographer-billing"] });
                              setBillingMessage(`Switched to ${p.name} plan.`);
                            }
                          } catch (err) {
                            setBillingMessage(
                              err instanceof ApiClientError
                                ? err.message
                                : "Unable to initiate checkout."
                            );
                          }
                        }}
                      >
                        {isCurrent ? "Active Plan" : `Switch to ${p.name}`}
                      </Button>
                    </Card>
                  );
                })}
              </div>

              <Card className="p-6">
                <h3 className="font-display text-base font-bold">Billing &amp; Payment History</h3>
                {(billingQuery.data?.payments ?? []).length === 0 ? (
                  <p className="mt-2 text-xs text-muted-foreground">
                    No paid billing transactions recorded yet.
                  </p>
                ) : (
                  <div className="mt-3 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-border text-muted-foreground">
                        <tr>
                          <th className="py-2 pr-4">Date</th>
                          <th className="py-2 pr-4">Provider</th>
                          <th className="py-2 pr-4">Amount</th>
                          <th className="py-2">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border/50">
                        {(billingQuery.data?.payments ?? []).map((pay) => (
                          <tr key={pay.id}>
                            <td className="py-2 pr-4">{new Date(pay.created_at).toLocaleDateString()}</td>
                            <td className="py-2 pr-4 capitalize">{pay.provider}</td>
                            <td className="py-2 pr-4">{formatCurrency(pay.amount_cents, pay.currency)}</td>
                            <td className="py-2 capitalize">{pay.status}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Card>
            </div>
          )}

          {tab === "profile" && (
            <div className="grid gap-6 lg:grid-cols-12">
              <Card className="space-y-4 p-6 lg:col-span-7">
                <div>
                  <Badge className="mb-2">User Profile</Badge>
                  <h2 className="font-display text-xl font-bold">Account &amp; Studio Profile</h2>
                  <p className="text-xs text-muted-foreground">
                    Changes save directly to your database record and persist across sessions.
                  </p>
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="mb-1.5 block text-xs font-medium">Email (Verified)</label>
                    <Input value={user.email} disabled />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-medium">Role</label>
                    <Input value={user.role} disabled className="capitalize" />
                  </div>
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="mb-1.5 block text-xs font-medium">Full Name</label>
                    <Input
                      value={profileFullName}
                      placeholder="Your name"
                      onChange={(e) => setProfileFullName(e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-medium">Studio Name</label>
                    <Input
                      value={studioName}
                      placeholder="Studio name"
                      onChange={(e) => setStudioName(e.target.value)}
                    />
                  </div>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium">Website URL</label>
                  <Input
                    value={profileWebsite}
                    placeholder="https://yourstudio.com"
                    onChange={(e) => setProfileWebsite(e.target.value)}
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium">Studio Bio</label>
                  <textarea
                    rows={3}
                    value={profileBio}
                    placeholder="Tell clients about your photography style..."
                    onChange={(e) => setProfileBio(e.target.value)}
                    className="w-full rounded-xl border border-input bg-background/80 px-3.5 py-2 text-sm"
                  />
                </div>

                <div className="flex flex-wrap items-center gap-3 pt-1">
                  <Button
                    variant="accent"
                    onClick={async () => {
                      await api.patch("/api/v1/auth/profile", {
                        full_name: profileFullName || user.full_name || undefined,
                        studio_name: studioName || auth?.photographer_profile?.studio_name || undefined,
                        bio: profileBio || auth?.photographer_profile?.bio || undefined,
                        website_url: profileWebsite || auth?.photographer_profile?.website_url || undefined,
                      });
                      setProfileSaved(true);
                      queryClient.invalidateQueries({ queryKey: ["auth-me"] });
                      setTimeout(() => setProfileSaved(false), 3000);
                    }}
                  >
                    Save Profile
                  </Button>
                  {profileSaved && (
                    <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
                      <CheckCircle2 className="h-4 w-4" /> Saved to Database
                    </span>
                  )}
                </div>
              </Card>

              <Card className="flex flex-col justify-between space-y-5 p-6 lg:col-span-5">
                <div className="space-y-3">
                  <h3 className="font-display text-lg font-bold">Session &amp; Security</h3>
                  <div className="space-y-2 rounded-xl border border-border/60 bg-secondary/30 p-4 text-xs">
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Account Created</span>
                      <span>{new Date(user.created_at).toLocaleDateString()}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Last Login</span>
                      <span>
                        {user.last_login_at ? new Date(user.last_login_at).toLocaleString() : "Active now"}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Plan</span>
                      <span className="font-medium">{auth?.subscription?.plan.name ?? "Free"}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Events Conducted</span>
                      <span className="font-semibold">{events.length}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Total Images Saved</span>
                      <span className="font-semibold">
                        {events.reduce((acc, ev) => acc + ev.stats.total_photos, 0)}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="space-y-2.5 border-t border-border/60 pt-4">
                  <Button
                    variant="outline"
                    className="w-full justify-center gap-2"
                    onClick={async () => {
                      await logout();
                      router.push("/");
                    }}
                  >
                    <LogOut className="h-4 w-4" />
                    Logout From This Session
                  </Button>
                  <Button
                    variant="destructive"
                    className="w-full"
                    onClick={async () => {
                      if (!window.confirm("Permanently delete your studio account and all events? This cannot be undone.")) {
                        return;
                      }
                      await api.delete("/api/v1/auth/account");
                      await queryClient.invalidateQueries({ queryKey: ["auth-me"] });
                      router.push("/");
                    }}
                  >
                    Delete Account Permanently
                  </Button>
                </div>
              </Card>

              <Card className="p-6 lg:col-span-12">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="font-display text-lg font-bold">
                      Events Conducted ({events.length}) &amp; Image Counts
                    </h3>
                    <p className="text-xs text-muted-foreground">
                      Complete record of every event you created and the number of saved images in each.
                    </p>
                  </div>
                </div>
                {events.length === 0 ? (
                  <p className="mt-4 text-xs text-muted-foreground">
                    No events conducted yet.
                  </p>
                ) : (
                  <div className="mt-4 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-border text-muted-foreground">
                        <tr>
                          <th className="py-2.5 pr-4">Event Name</th>
                          <th className="py-2.5 pr-4">Event Code</th>
                          <th className="py-2.5 pr-4">Status</th>
                          <th className="py-2.5 pr-4">No. of Images</th>
                          <th className="py-2.5 pr-4">Indexed</th>
                          <th className="py-2.5">Faces</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border/50">
                        {events.map((ev) => (
                          <tr key={ev.id}>
                            <td className="py-2.5 pr-4 font-medium">
                              <Link
                                href={`/photographer/events/${ev.id}`}
                                className="text-primary hover:underline"
                              >
                                {ev.title}
                              </Link>
                            </td>
                            <td className="py-2.5 pr-4 font-mono">{ev.public_code}</td>
                            <td className="py-2.5 pr-4 capitalize">{ev.status}</td>
                            <td className="py-2.5 pr-4 font-semibold">{ev.stats.total_photos}</td>
                            <td className="py-2.5 pr-4">{ev.stats.processed_photos}</td>
                            <td className="py-2.5">{ev.stats.total_faces}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Card>
            </div>
          )}
        </main>
      </div>

      {/* Create Event Modal */}
      {showCreateModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <Card className="w-full max-w-lg p-6">
            <h2 className="font-display text-xl font-bold">Create New Event</h2>
            <p className="mt-1 text-xs text-muted-foreground">
              Automatically generates a unique Event ID, URL, and printable QR code.
            </p>
            {createError && (
              <div className="mt-3 rounded-xl border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                {createError}
              </div>
            )}
            <div className="mt-4 space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium">Event Name</label>
                <Input
                  placeholder="e.g. Rohan & Ananya Wedding"
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                />
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium">Category</label>
                  <select
                    value={newCategory}
                    onChange={(e) => setNewCategory(e.target.value)}
                    className="flex h-11 w-full rounded-xl border border-input bg-background px-3 text-sm"
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c.value} value={c.value}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium">Location</label>
                  <Input
                    placeholder="City or Venue"
                    value={newLocation}
                    onChange={(e) => setNewLocation(e.target.value)}
                  />
                </div>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium">Access Mode</label>
                  <select
                    value={newAccessMode}
                    onChange={(e) => setNewAccessMode(e.target.value)}
                    className="flex h-11 w-full rounded-xl border border-input bg-background px-3 text-sm"
                  >
                    <option value="public_code">Event ID / QR Code</option>
                    <option value="passcode">Passcode Protected</option>
                  </select>
                </div>
                {newAccessMode === "passcode" && (
                  <div>
                    <label className="mb-1 block text-xs font-medium">Event Passcode</label>
                    <Input
                      placeholder="Min 4 chars"
                      value={newPasscode}
                      onChange={(e) => setNewPasscode(e.target.value)}
                    />
                  </div>
                )}
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium">Event Date (Optional)</label>
                  <Input
                    type="date"
                    value={newEventDate}
                    onChange={(e) => setNewEventDate(e.target.value)}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium">Gallery Expiry Date (Optional)</label>
                  <Input
                    type="date"
                    value={newExpiresAt}
                    onChange={(e) => setNewExpiresAt(e.target.value)}
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Description</label>
                <Input
                  placeholder="Optional event notes for attendees"
                  value={newDescription}
                  onChange={(e) => setNewDescription(e.target.value)}
                />
              </div>
              <label className="flex items-center gap-2 text-xs">
                <input
                  type="checkbox"
                  checked={newWatermark}
                  onChange={(e) => setNewWatermark(e.target.checked)}
                />
                Apply studio watermark on attendee downloads
              </label>
            </div>
            <div className="mt-6 flex justify-end gap-2">
              <Button variant="ghost" onClick={() => setShowCreateModal(false)}>
                Cancel
              </Button>
              <Button
                variant="accent"
                disabled={createEventMutation.isPending || newTitle.trim().length < 2}
                onClick={() => createEventMutation.mutate()}
              >
                {createEventMutation.isPending ? "Creating..." : "Create Event"}
              </Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
