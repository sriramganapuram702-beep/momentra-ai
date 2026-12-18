"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Calendar,
  Camera,
  CheckSquare,
  Download,
  Flag,
  Heart,
  History,
  Image as ImageIcon,
  LogOut,
  QrCode,
  ScanFace,
  ShieldAlert,
  Sparkles,
  Trash2,
  UserCircle2,
  X,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { AccountMenu } from "@/components/layout/account-menu";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { useAuth } from "@/hooks/use-auth";
import { api, ApiClientError, getApiBaseUrl } from "@/lib/api";

interface JoinedEvent {
  id: string;
  public_code: string;
  title: string;
  category: string;
  location: string | null;
  total_photos: number;
  processed_photos: number;
  consent_type: string | null;
}

interface GalleryPhoto {
  search_result_id: string;
  photo_id: string;
  event_id: string;
  event_title: string;
  original_filename: string;
  similarity_score: number;
  confidence_label: string;
  is_favorite: boolean;
  allow_downloads: boolean;
  allow_zip_downloads: boolean;
  thumbnail_url: string;
  download_url: string;
}

export default function AttendeePortalPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user, isLoading: authLoading, logout } = useAuth();

  const [tab, setTab] = useState<"discover" | "events" | "gallery" | "history" | "privacy" | "profile">("discover");
  const [profileFullName, setProfileFullName] = useState("");
  const [profileSaved, setProfileSaved] = useState(false);
  const [eventCode, setEventCode] = useState("");
  const [passcode, setPasscode] = useState("");
  const [needsPasscode, setNeedsPasscode] = useState(false);
  const [joinError, setJoinError] = useState<string | null>(null);
  const [favoritesOnly, setFavoritesOnly] = useState(false);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [lightboxPhoto, setLightboxPhoto] = useState<GalleryPhoto | null>(null);
  const [galleryError, setGalleryError] = useState<string | null>(null);
  const [privacyNotice, setPrivacyNotice] = useState<string | null>(null);

  useEffect(() => {
    if (user?.full_name) {
      setProfileFullName(user.full_name);
    }
  }, [user?.full_name]);

  // Camera QR Scanner state
  const [scanningQr, setScanningQr] = useState(false);
  const [qrScanNotice, setQrScanNotice] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    if (!scanningQr) return;
    let active = true;
    let stream: MediaStream | null = null;

    async function startScanner() {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "environment" },
        });
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }
        const BarcodeDetectorCtor = (
          window as unknown as { BarcodeDetector?: new (opts: { formats: string[] }) => { detect: (v: HTMLVideoElement) => Promise<Array<{ rawValue: string }>> } }
        ).BarcodeDetector;

        if (!BarcodeDetectorCtor) {
          setQrScanNotice(
            "Live QR decoding is not supported by this browser; please enter the Event ID below."
          );
          return;
        }
        const detector = new BarcodeDetectorCtor({ formats: ["qr_code"] });
        const tick = async () => {
          if (!active || !videoRef.current) return;
          try {
            const codes = await detector.detect(videoRef.current);
            if (codes.length > 0) {
              const raw = codes[0].rawValue;
              const match = raw.match(/MOM-[A-Z0-9]{4}-[A-Z0-9]{4}/i);
              const extracted = match ? match[0].toUpperCase() : raw.split("/").pop() || raw;
              setEventCode(extracted);
              setScanningQr(false);
              return;
            }
          } catch {
            // ignore transient frame error
          }
          if (active) requestAnimationFrame(tick);
        };
        requestAnimationFrame(tick);
      } catch {
        setQrScanNotice("Camera access denied or unavailable. Enter your Event ID manually.");
        setScanningQr(false);
      }
    }

    startScanner();
    return () => {
      active = false;
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [scanningQr]);

  const joinedEventsQuery = useQuery({
    queryKey: ["attendee-events"],
    queryFn: () => api.get<{ events: JoinedEvent[] }>("/api/v1/attendees/events"),
    enabled: !!user && (user.role === "attendee" || user.role === "super_admin"),
  });

  const galleryQuery = useQuery({
    queryKey: ["attendee-gallery", favoritesOnly],
    queryFn: () =>
      api.get<{ total: number; photos: GalleryPhoto[] }>(
        `/api/v1/attendees/gallery${favoritesOnly ? "?favorites_only=true" : ""}`
      ),
    enabled: !!user && tab === "gallery",
  });

  const historyQuery = useQuery({
    queryKey: ["attendee-searches"],
    queryFn: () =>
      api.get<{
        searches: Array<{
          id: string;
          event_title: string;
          event_code: string;
          status: string;
          matches_found: number;
          temp_selfie_purged_at: string | null;
          created_at: string;
        }>;
      }>("/api/v1/attendees/searches"),
    enabled: !!user && tab === "history",
  });

  const handleJoinEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    setJoinError(null);
    const matchedCode = eventCode.trim().match(/MOM-[A-Z0-9]{4}-[A-Z0-9]{4}/i);
    const normalizedCode = matchedCode ? matchedCode[0].toUpperCase() : eventCode.trim();
    try {
      const val = await api.post<{
        valid: boolean;
        requires_passcode: boolean;
        event: { public_code: string };
      }>("/api/v1/events/validate", {
        event_code: normalizedCode,
        passcode: passcode || undefined,
      });
      if (val.requires_passcode && !passcode) {
        setNeedsPasscode(true);
        return;
      }
      await api.post("/api/v1/attendees/events/join", {
        event_code: val.event.public_code,
        passcode: passcode || undefined,
        joined_via: "event_code",
      });
      queryClient.invalidateQueries({ queryKey: ["attendee-events"] });
      router.push(`/attendee/events/${val.event.public_code}`);
    } catch (err) {
      setJoinError(err instanceof ApiClientError ? err.message : "Could not join event.");
    }
  };

  const toggleFavoriteMutation = useMutation({
    mutationFn: ({ photoId, isFav }: { photoId: string; isFav: boolean }) =>
      isFav
        ? api.delete(`/api/v1/attendees/favorites/${photoId}`)
        : api.post(`/api/v1/attendees/favorites/${photoId}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendee-gallery"] });
    },
  });

  const reportFalseMatchMutation = useMutation({
    mutationFn: (searchResultId: string) =>
      api.post(`/api/v1/attendees/results/${searchResultId}/report-false-match`, {
        reason: "Reported by attendee as not matching",
      }),
    onSuccess: () => {
      setLightboxPhoto(null);
      queryClient.invalidateQueries({ queryKey: ["attendee-gallery"] });
    },
  });

  const handleBatchZipDownload = async () => {
    if (selectedIds.length === 0 || !galleryQuery.data) return;
    setGalleryError(null);
    const selectedPhotos = galleryQuery.data.photos.filter((p) =>
      selectedIds.includes(p.photo_id)
    );
    const first = selectedPhotos[0];
    if (!first) return;
    const distinctEvents = new Set(selectedPhotos.map((p) => p.event_id));
    if (distinctEvents.size > 1) {
      setGalleryError("Please select photos from one event at a time when downloading a ZIP archive.");
      return;
    }

    const resp = await fetch(
      `${getApiBaseUrl()}/api/v1/attendees/events/${first.event_id}/download-zip`,
      {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ photo_ids: selectedPhotos.map((p) => p.photo_id) }),
      }
    );
    if (!resp.ok) {
      setGalleryError("Unable to download ZIP archive. Check event permissions or try fewer photos.");
      return;
    }
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `momentra-photos.zip`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="h-10 w-10 animate-spin rounded-full border-2 border-primary border-t-transparent" />
      </div>
    );
  }

  if (!user || (user.role !== "attendee" && user.role !== "super_admin")) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center px-4 text-center">
        <Card className="max-w-md p-8">
          <ScanFace className="mx-auto h-10 w-10 text-sky-400" />
          <h1 className="mt-4 font-display text-2xl font-bold">Attendee Sign-In Required</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Verify your email via one-time passcode to discover and save your event photographs.
          </p>
          <Link href="/auth/attendee" className="mt-6 block">
            <Button variant="accent" className="w-full">
              Sign In to Find My Photos
            </Button>
          </Link>
        </Card>
      </div>
    );
  }

  const joinedEvents = joinedEventsQuery.data?.events ?? [];
  const galleryPhotos = galleryQuery.data?.photos ?? [];

  return (
    <div className="flex min-h-screen flex-col bg-background pb-20 sm:pb-8">
      <header className="sticky top-0 z-30 border-b border-border/60 bg-background/85 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between px-4">
          <Link href="/" className="font-display text-base font-bold tracking-tight">
            MOMENTRA <span className="text-primary">AI</span>
          </Link>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <AccountMenu onProfileClick={() => setTab("profile")} />
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-5xl flex-1 space-y-6 px-4 py-6">
        {/* Navigation Pills */}
        <div className="flex gap-2 overflow-x-auto pb-1">
          {[
            { id: "discover", label: "Find Event", icon: QrCode },
            { id: "events", label: "My Events", icon: Calendar },
            { id: "gallery", label: "My Photos", icon: ImageIcon },
            { id: "history", label: "Search History", icon: History },
            { id: "privacy", label: "Privacy & Data", icon: ShieldAlert },
            { id: "profile", label: "User Profile", icon: UserCircle2 },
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

        {tab === "discover" && (
          <div className="space-y-6">
            <Card className="p-6">
              <Badge className="mb-2">Step 1: Event Confirmation</Badge>
              <h1 className="font-display text-2xl font-bold">Enter Event ID or Scan QR</h1>
              <p className="mt-1 text-sm text-muted-foreground">
                Your searches stay strictly isolated to the confirmed event.
              </p>

              {joinError && (
                <div className="mt-4 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
                  {joinError}
                </div>
              )}

              <form onSubmit={handleJoinEvent} className="mt-5 space-y-3">
                <div className="flex flex-col gap-2 sm:flex-row">
                  <Input
                    placeholder="e.g. MOM-ABCD-1234"
                    value={eventCode}
                    onChange={(e) => setEventCode(e.target.value)}
                    required
                    className="font-mono uppercase"
                  />
                  <Button type="button" variant="outline" onClick={() => setScanningQr((s) => !s)}>
                    <Camera className="h-4 w-4" />
                    {scanningQr ? "Close Scanner" : "Scan QR"}
                  </Button>
                  <Button type="submit" variant="accent">
                    Open Event
                  </Button>
                </div>

                {needsPasscode && (
                  <Input
                    type="password"
                    placeholder="Enter event passcode"
                    value={passcode}
                    onChange={(e) => setPasscode(e.target.value)}
                    required
                  />
                )}
              </form>

              {qrScanNotice && (
                <p className="mt-3 text-xs text-amber-400">{qrScanNotice}</p>
              )}

              {scanningQr && (
                <div className="mt-4 overflow-hidden rounded-2xl border border-border bg-black">
                  <video ref={videoRef} className="h-64 w-full object-cover" muted playsInline />
                </div>
              )}
            </Card>

            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-display text-lg font-bold">
                  My Events ({joinedEvents.length} Joined)
                </h2>
              </div>
              {joinedEvents.length === 0 ? (
                <Card className="p-8 text-center text-sm text-muted-foreground">
                  No events joined yet. Enter an Event ID or scan a venue QR code above.
                </Card>
              ) : (
                <div className="grid gap-4 sm:grid-cols-2">
                  {joinedEvents.map((ev) => (
                    <Card key={ev.id} className="flex flex-col justify-between p-5">
                      <div>
                        <div className="flex items-center justify-between">
                          <Badge variant="outline">{ev.category.replace("_", " ")}</Badge>
                          <span className="font-mono text-xs text-sky-400">{ev.public_code}</span>
                        </div>
                        <h3 className="mt-3 font-display text-lg font-bold">{ev.title}</h3>
                        <p className="mt-1 flex items-center gap-1.5 text-xs text-muted-foreground">
                          <Calendar className="h-3.5 w-3.5" />
                          {ev.location || "Event Venue"} &bull; {ev.total_photos} photos ({ev.processed_photos} indexed)
                        </p>
                      </div>
                      <Link href={`/attendee/events/${ev.public_code}`} className="mt-4 block">
                        <Button variant="accent" size="sm" className="w-full">
                          <Sparkles className="h-4 w-4" />
                          Find / View My Photos
                        </Button>
                      </Link>
                    </Card>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {tab === "events" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="font-display text-xl font-bold">
                  My Events ({joinedEvents.length} Attended)
                </h2>
                <p className="text-xs text-muted-foreground">
                  Every event you joined and the number of photos in each event.
                </p>
              </div>
              <Button variant="outline" size="sm" onClick={() => setTab("discover")}>
                Join Another Event
              </Button>
            </div>
            {joinedEvents.length === 0 ? (
              <Card className="p-8 text-center text-sm text-muted-foreground">
                You haven&apos;t joined any events yet.
              </Card>
            ) : (
              <div className="grid gap-4 sm:grid-cols-2">
                {joinedEvents.map((ev) => (
                  <Card key={ev.id} className="flex flex-col justify-between p-5">
                    <div>
                      <div className="flex items-center justify-between">
                        <Badge variant="outline">{ev.category.replace("_", " ")}</Badge>
                        <span className="font-mono text-xs text-sky-400">{ev.public_code}</span>
                      </div>
                      <h3 className="mt-3 font-display text-lg font-bold">{ev.title}</h3>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {ev.total_photos} images in event ({ev.processed_photos} AI-indexed)
                      </p>
                    </div>
                    <Link href={`/attendee/events/${ev.public_code}`} className="mt-4 block">
                      <Button variant="accent" size="sm" className="w-full">
                        Open Event
                      </Button>
                    </Link>
                  </Card>
                ))}
              </div>
            )}
          </div>
        )}

        {tab === "gallery" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-display text-xl font-bold">
                  Your Discovered Moments ({galleryPhotos.length})
                </h2>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  variant={favoritesOnly ? "accent" : "outline"}
                  size="sm"
                  onClick={() => setFavoritesOnly((f) => !f)}
                >
                  <Heart className="h-4 w-4" />
                  Favorites
                </Button>
                {selectedIds.length > 0 && (
                  <Button variant="accent" size="sm" onClick={handleBatchZipDownload}>
                    <Download className="h-4 w-4" />
                    Download ZIP ({selectedIds.length})
                  </Button>
                )}
              </div>
            </div>

            {galleryError && (
              <div className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-2.5 text-xs text-destructive">
                {galleryError}
              </div>
            )}

            {galleryPhotos.length === 0 ? (
              <Card className="p-10 text-center text-sm text-muted-foreground">
                No matched photos found yet. Join an event and run a consented search!
              </Card>
            ) : (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
                {galleryPhotos.map((p) => {
                  const checked = selectedIds.includes(p.photo_id);
                  return (
                    <div
                      key={p.photo_id}
                      className={`group relative overflow-hidden rounded-xl border bg-card ${
                        checked ? "border-primary ring-2 ring-primary" : "border-border/70"
                      }`}
                    >
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={p.thumbnail_url}
                        alt={p.original_filename}
                        onClick={() => setLightboxPhoto(p)}
                        className="aspect-square w-full cursor-pointer object-cover"
                      />
                      <button
                        type="button"
                        onClick={() =>
                          setSelectedIds((prev) =>
                            checked ? prev.filter((id) => id !== p.photo_id) : [...prev, p.photo_id]
                          )
                        }
                        className="absolute left-2 top-2 rounded-lg bg-black/60 p-1 text-white"
                        aria-label="Select photo"
                      >
                        <CheckSquare className={`h-4 w-4 ${checked ? "text-sky-400" : "opacity-60"}`} />
                      </button>
                      <div className="flex items-center justify-between px-2.5 py-2 text-[11px]">
                        <Badge variant={p.confidence_label === "high" ? "success" : "secondary"}>
                          {Math.round(p.similarity_score * 100)}%
                        </Badge>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() =>
                              toggleFavoriteMutation.mutate({
                                photoId: p.photo_id,
                                isFav: p.is_favorite,
                              })
                            }
                            aria-label="Toggle favorite"
                          >
                            <Heart
                              className={`h-4 w-4 ${
                                p.is_favorite ? "fill-rose-500 text-rose-500" : "text-muted-foreground"
                              }`}
                            />
                          </button>
                          {p.allow_downloads && (
                            <a href={p.download_url} download={p.original_filename} target="_blank" rel="noreferrer">
                              <Download className="h-4 w-4 text-muted-foreground hover:text-foreground" />
                            </a>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {tab === "history" && (
          <Card className="p-6">
            <h2 className="font-display text-lg font-bold">Search History</h2>
            <div className="mt-4 space-y-2">
              {(historyQuery.data?.searches ?? []).map((s) => (
                <div
                  key={s.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border/60 px-4 py-3 text-xs"
                >
                  <div>
                    <span className="font-semibold">{s.event_title}</span>{" "}
                    <span className="font-mono text-muted-foreground">({s.event_code})</span>
                    <div className="mt-0.5 text-muted-foreground">
                      Selfie purged: {s.temp_selfie_purged_at ? "Yes (immediately)" : "Pending"}
                    </div>
                  </div>
                  <Badge variant="default">{s.matches_found} matches</Badge>
                </div>
              ))}
            </div>
          </Card>
        )}

        {tab === "privacy" && (
          <Card className="max-w-xl space-y-4 p-6">
            <h2 className="font-display text-xl font-bold">Biometric Privacy &amp; Data Controls</h2>
            <p className="text-sm text-muted-foreground">
              You remain in full control of your data. Temporary search selfies are deleted right
              after search execution, and you can purge all search sessions or delete your entire account below.
            </p>
            {privacyNotice && (
              <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-400">
                {privacyNotice}
              </div>
            )}
            <div className="flex flex-col gap-3 sm:flex-row">
              <Button
                variant="outline"
                onClick={async () => {
                  setPrivacyNotice(null);
                  await api.post("/api/v1/attendees/data-deletion", {
                    scope: "all_biometrics",
                    reason: "User-initiated privacy purge",
                  });
                  queryClient.invalidateQueries({ queryKey: ["attendee-gallery"] });
                  queryClient.invalidateQueries({ queryKey: ["attendee-searches"] });
                  setPrivacyNotice("All search sessions, temporary references, and consents have been purged.");
                }}
              >
                <Trash2 className="h-4 w-4" />
                Purge Search History &amp; Consents
              </Button>
              <Button
                variant="destructive"
                onClick={async () => {
                  if (!window.confirm("Permanently delete your account, joined events, favorites, and search history? This cannot be undone.")) {
                    return;
                  }
                  await api.delete("/api/v1/auth/account");
                  await queryClient.invalidateQueries({ queryKey: ["auth-me"] });
                  router.push("/");
                }}
              >
                Delete My Account Permanently
              </Button>
            </div>
          </Card>
        )}

        {tab === "profile" && (
          <div className="grid gap-6 md:grid-cols-2">
            <Card className="space-y-4 p-6">
              <div>
                <Badge className="mb-2">User Profile</Badge>
                <h2 className="font-display text-xl font-bold">Your Attendee Account</h2>
                <p className="text-xs text-muted-foreground">
                  Your joined events, searches, and favorites persist across logouts.
                </p>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Email (Verified)</label>
                <Input value={user.email} disabled />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Full Name</label>
                <Input
                  value={profileFullName}
                  placeholder="Enter your name"
                  onChange={(e) => setProfileFullName(e.target.value)}
                />
              </div>
              <div className="flex items-center gap-3">
                <Button
                  variant="accent"
                  onClick={async () => {
                    await api.patch("/api/v1/auth/profile", {
                      full_name: profileFullName || user.full_name || undefined,
                    });
                    setProfileSaved(true);
                    queryClient.invalidateQueries({ queryKey: ["auth-me"] });
                    setTimeout(() => setProfileSaved(false), 3000);
                  }}
                >
                  Save Profile
                </Button>
                {profileSaved && (
                  <span className="text-xs text-emerald-400">Saved to Database</span>
                )}
              </div>
            </Card>

            <Card className="flex flex-col justify-between space-y-4 p-6">
              <div className="space-y-3">
                <h3 className="font-display text-lg font-bold">Activity &amp; Session</h3>
                <div className="space-y-2 rounded-xl border border-border/60 bg-secondary/30 p-4 text-xs">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Events Joined</span>
                    <span className="font-semibold">{joinedEvents.length}</span>
                  </div>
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
                </div>
                {joinedEvents.length > 0 && (
                  <div className="space-y-1.5 text-xs">
                    <div className="font-medium text-muted-foreground">Images in Each Joined Event</div>
                    {joinedEvents.map((ev) => (
                      <div
                        key={ev.id}
                        className="flex items-center justify-between rounded-lg border border-border/50 px-3 py-2"
                      >
                        <span className="truncate pr-2 font-medium">{ev.title}</span>
                        <span className="shrink-0 text-muted-foreground">
                          {ev.total_photos} photos
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <Button
                variant="outline"
                className="w-full gap-2"
                onClick={async () => {
                  await logout();
                  router.push("/");
                }}
              >
                <LogOut className="h-4 w-4" />
                Logout From This Session
              </Button>
            </Card>
          </div>
        )}
      </main>

      {/* Lightbox Modal */}
      {lightboxPhoto && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/90 p-4">
          <div className="relative w-full max-w-3xl space-y-3">
            <div className="flex items-center justify-between text-white">
              <span className="text-sm font-medium">{lightboxPhoto.original_filename}</span>
              <Button
                variant="ghost"
                size="icon"
                className="text-white"
                onClick={() => setLightboxPhoto(null)}
              >
                <X className="h-5 w-5" />
              </Button>
            </div>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={lightboxPhoto.thumbnail_url}
              alt={lightboxPhoto.original_filename}
              className="max-h-[72vh] w-full rounded-2xl object-contain"
            />
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Button
                variant="outline"
                size="sm"
                className="border-white/20 text-white hover:bg-white/10"
                onClick={() => reportFalseMatchMutation.mutate(lightboxPhoto.search_result_id)}
              >
                <Flag className="h-3.5 w-3.5" />
                Report Incorrect Match
              </Button>
              {lightboxPhoto.allow_downloads && (
                <a href={lightboxPhoto.download_url} download={lightboxPhoto.original_filename} target="_blank" rel="noreferrer">
                  <Button variant="accent" size="sm">
                    <Download className="h-4 w-4" />
                    Download Original
                  </Button>
                </a>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
