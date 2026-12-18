"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Camera,
  CheckCircle2,
  Download,
  Flag,
  Heart,
  Loader2,
  RefreshCw,
  ScanFace,
  ShieldCheck,
  Upload,
  UserCheck,
  X,
} from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { AccountMenu } from "@/components/layout/account-menu";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { useAuth } from "@/hooks/use-auth";
import { api, ApiClientError, getApiBaseUrl } from "@/lib/api";

interface JoinedEventSummary {
  id: string;
  public_code: string;
  title: string;
  description: string | null;
  category: string;
  location: string | null;
  allow_downloads: boolean;
  allow_zip_downloads: boolean;
  watermark_enabled: boolean;
  total_photos: number;
  processed_photos: number;
}

interface SearchMatch {
  search_result_id: string;
  photo_id: string;
  original_filename: string;
  similarity_score: number;
  confidence_label: string;
  is_favorite: boolean;
  thumbnail_url: string;
  download_url: string;
}

export default function AttendeeEventDiscoveryPage() {
  const params = useParams<{ code: string }>();
  const eventCode = params.code;
  const queryClient = useQueryClient();
  const { user, isLoading: authLoading } = useAuth();

  const [passcode, setPasscode] = useState("");
  const [needsPasscode, setNeedsPasscode] = useState(false);
  const [eventData, setEventData] = useState<JoinedEventSummary | null>(null);
  const [consentMode, setConsentMode] = useState<"pending" | "adult_biometric" | "minor_browse">("pending");
  const [isAdultChecked, setIsAdultChecked] = useState(false);
  const [consentGrantedChecked, setConsentGrantedChecked] = useState(false);
  const [joinError, setJoinError] = useState<string | null>(null);

  // Camera selfie capture
  const [cameraActive, setCameraActive] = useState(false);
  const [capturedFile, setCapturedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [matches, setMatches] = useState<SearchMatch[] | null>(null);
  const [purgedAt, setPurgedAt] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [browsePage, setBrowsePage] = useState(1);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [lightboxItem, setLightboxItem] = useState<{
    photo_id: string;
    search_result_id?: string;
    original_filename: string;
    preview_url: string;
    download_url: string;
    is_favorite: boolean;
  } | null>(null);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const attemptJoin = async (codeOverride?: string) => {
    setJoinError(null);
    try {
      const res = await api.post<{
        event: JoinedEventSummary;
        consent: {
          has_record: boolean;
          consent_type: string | null;
          is_adult_confirmed: boolean | null;
          consent_granted: boolean;
        };
      }>("/api/v1/attendees/events/join", {
        event_code: codeOverride || eventCode,
        passcode: passcode || undefined,
        joined_via: "link",
      });
      setEventData(res.event);
      setNeedsPasscode(false);
      if (res.consent.has_record) {
        if (res.consent.consent_type === "biometric_event_matching" && res.consent.is_adult_confirmed && res.consent.consent_granted) {
          setConsentMode("adult_biometric");
        } else {
          setConsentMode("minor_browse");
        }
      }
    } catch (err) {
      if (err instanceof ApiClientError && err.code === "invalid_passcode") {
        setNeedsPasscode(true);
      }
      setJoinError(err instanceof ApiClientError ? err.message : "Unable to load event.");
    }
  };

  useEffect(() => {
    if (user && (user.role === "attendee" || user.role === "super_admin")) {
      attemptJoin(eventCode);
    }
    return () => {
      streamRef.current?.getTracks().forEach((t) => t.stop());
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user, eventCode]);

  const startCamera = async () => {
    setSearchError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user", width: { ideal: 720 }, height: { ideal: 720 } },
      });
      streamRef.current = stream;
      setCameraActive(true);
      setTimeout(async () => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }
      }, 50);
    } catch {
      setSearchError("Camera permission denied or unavailable. You can upload a clear selfie below.");
    }
  };

  const captureSelfie = () => {
    if (!videoRef.current) return;
    const canvas = document.createElement("canvas");
    canvas.width = videoRef.current.videoWidth || 640;
    canvas.height = videoRef.current.videoHeight || 640;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(videoRef.current, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        const file = new File([blob], "selfie.jpg", { type: "image/jpeg" });
        setCapturedFile(file);
        setPreviewUrl(URL.createObjectURL(blob));
        streamRef.current?.getTracks().forEach((t) => t.stop());
        setCameraActive(false);
      },
      "image/jpeg",
      0.92
    );
  };

  const handleSubmitConsent = async (isAdult: boolean, granted: boolean) => {
    if (!eventData) return;
    const res = await api.post<{ biometric_eligible: boolean }>(
      `/api/v1/attendees/events/${eventData.id}/consent`,
      { is_adult_confirmed: isAdult, consent_granted: granted }
    );
    setConsentMode(res.biometric_eligible ? "adult_biometric" : "minor_browse");
  };

  const handleRunSearch = async () => {
    if (!eventData || !capturedFile) return;
    setSearching(true);
    setSearchError(null);
    try {
      const form = new FormData();
      form.append("selfie", capturedFile);
      const res = await api.post<{
        search_session: { temp_selfie_purged_at: string | null };
        matches: SearchMatch[];
      }>(`/api/v1/attendees/events/${eventData.id}/search`, form);
      setMatches(res.matches);
      setPurgedAt(res.search_session.temp_selfie_purged_at);
      queryClient.invalidateQueries({ queryKey: ["attendee-gallery"] });
    } catch (err) {
      setSearchError(err instanceof ApiClientError ? err.message : "Search failed.");
    } finally {
      setSearching(false);
    }
  };

  const nonBiometricBrowseQuery = useQuery({
    queryKey: ["non-biometric-browse", eventData?.id, browsePage],
    queryFn: () =>
      api.get<{
        total: number;
        page: number;
        page_size: number;
        photos: Array<{
          photo_id: string;
          original_filename: string;
          is_favorite: boolean;
          thumbnail_url: string;
          download_url: string;
        }>;
      }>(`/api/v1/attendees/events/${eventData!.id}/browse?page=${browsePage}&page_size=60`),
    enabled: !!eventData && consentMode === "minor_browse",
  });

  const favMutation = useMutation({
    mutationFn: ({ photoId, isFav }: { photoId: string; isFav: boolean }) =>
      isFav
        ? api.delete(`/api/v1/attendees/favorites/${photoId}`)
        : api.post(`/api/v1/attendees/favorites/${photoId}`),
    onSuccess: (_data, vars) => {
      setMatches((prev) =>
        prev
          ? prev.map((m) =>
              m.photo_id === vars.photoId ? { ...m, is_favorite: !vars.isFav } : m
            )
          : prev
      );
      queryClient.invalidateQueries({ queryKey: ["non-biometric-browse", eventData?.id] });
    },
  });

  const handleDownloadZip = async () => {
    if (!eventData || selectedIds.length === 0) return;
    setDownloadError(null);
    const resp = await fetch(
      `${getApiBaseUrl()}/api/v1/attendees/events/${eventData.id}/download-zip`,
      {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ photo_ids: selectedIds }),
      }
    );
    if (!resp.ok) {
      setDownloadError("Unable to create ZIP archive. Please try fewer photos or retry.");
      return;
    }
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${eventData.public_code}-photos.zip`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
      </div>
    );
  }

  if (!user) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center px-4 text-center">
        <Card className="max-w-md p-8">
          <Badge className="mb-3">{eventCode}</Badge>
          <h1 className="font-display text-2xl font-bold">Verify Email to Enter Event</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Authenticate with a 6-digit email OTP first to unlock event discovery.
          </p>
          <Link
            href={`/auth/attendee?next=${encodeURIComponent(`/attendee/events/${eventCode}`)}`}
            className="mt-6 block"
          >
            <Button variant="accent" className="w-full">
              Verify Email OTP
            </Button>
          </Link>
        </Card>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background pb-16">
      <header className="sticky top-0 z-30 border-b border-border/60 bg-background/85 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-4xl items-center justify-between px-4">
          <Link href="/attendee">
            <Button variant="ghost" size="sm">
              <ArrowLeft className="h-4 w-4" />
              All Events
            </Button>
          </Link>
          <span className="font-mono text-xs font-semibold text-sky-400">{eventCode}</span>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <AccountMenu profileHref="/attendee" />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-4xl space-y-6 px-4 py-6">
        {needsPasscode && !eventData && (
          <Card className="mx-auto max-w-md p-6">
            <h1 className="font-display text-xl font-bold">Passcode Required</h1>
            <p className="mt-1 text-xs text-muted-foreground">
              This event is passcode-protected by the organizer.
            </p>
            {joinError && <p className="mt-2 text-xs text-destructive">{joinError}</p>}
            <div className="mt-4 flex gap-2">
              <Input
                type="password"
                placeholder="Enter event passcode"
                value={passcode}
                onChange={(e) => setPasscode(e.target.value)}
              />
              <Button variant="accent" onClick={() => attemptJoin()}>
                Unlock
              </Button>
            </div>
          </Card>
        )}

        {eventData && (
          <>
            <Card className="p-6">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <Badge variant="default" className="mb-2">
                    {eventData.category.replace("_", " ")}
                  </Badge>
                  <h1 className="font-display text-2xl font-bold">{eventData.title}</h1>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {eventData.location || "Venue"} &bull; {eventData.processed_photos} indexed photos ready
                  </p>
                </div>
                {consentMode !== "pending" && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={async () => {
                      await api.post(`/api/v1/attendees/events/${eventData.id}/consent/withdraw`);
                      setConsentMode("pending");
                      setMatches(null);
                    }}
                  >
                    Withdraw Consent
                  </Button>
                )}
              </div>
            </Card>

            {/* Step 3: Consent & Age Gate */}
            {consentMode === "pending" && (
              <Card className="space-y-5 p-6">
                <div className="flex items-center gap-3 text-emerald-400">
                  <ShieldCheck className="h-6 w-6" />
                  <h2 className="font-display text-xl font-bold text-foreground">
                    Informed Privacy &amp; Biometric Consent
                  </h2>
                </div>

                <div className="grid gap-3 rounded-2xl border border-border/70 bg-secondary/30 p-4 text-xs leading-relaxed text-muted-foreground sm:grid-cols-2">
                  <div>
                    <strong className="text-foreground">What is collected:</strong> Your temporary selfie photo when searching.
                  </div>
                  <div>
                    <strong className="text-foreground">Why:</strong> Strictly to match your face against photographs in <em>{eventData.title}</em> only.
                  </div>
                  <div>
                    <strong className="text-foreground">Retention:</strong> Temporary selfies are purged immediately after search completion.
                  </div>
                  <div>
                    <strong className="text-foreground">Your Rights:</strong> Withdraw consent or delete biometric search history anytime.
                  </div>
                </div>

                <div className="space-y-3 rounded-2xl border border-border p-4 text-sm">
                  <label className="flex items-start gap-3 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={isAdultChecked}
                      onChange={(e) => setIsAdultChecked(e.target.checked)}
                      className="mt-1 h-4 w-4"
                    />
                    <span>I confirm that I am <strong>18 years of age or older</strong>.</span>
                  </label>
                  <label className="flex items-start gap-3 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={consentGrantedChecked}
                      onChange={(e) => setConsentGrantedChecked(e.target.checked)}
                      className="mt-1 h-4 w-4"
                    />
                    <span>
                      I provide explicit informed consent to match my selfie against this single event&apos;s photographs.
                    </span>
                  </label>
                </div>

                <div className="flex flex-col gap-3 sm:flex-row">
                  <Button
                    variant="accent"
                    disabled={!isAdultChecked || !consentGrantedChecked}
                    onClick={() => handleSubmitConsent(true, true)}
                    className="flex-1"
                  >
                    <UserCheck className="h-4 w-4" />
                    Continue with Selfie AI Match (18+)
                  </Button>
                  <Button
                    variant="outline"
                    onClick={() => handleSubmitConsent(false, false)}
                    className="flex-1"
                  >
                    Under 18 or Prefer Non-Biometric Browse
                  </Button>
                </div>
              </Card>
            )}

            {/* Step 4 & 5: Guided Selfie Capture + Real AI Match Results */}
            {consentMode === "adult_biometric" && (
              <div className="space-y-6">
                <Card className="p-6">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <Badge variant="success" className="mb-2">
                        18+ Consented Search
                      </Badge>
                      <h2 className="font-display text-xl font-bold">Submit a Clear Selfie</h2>
                      <p className="text-xs text-muted-foreground">
                        Face forward in even lighting with no sunglasses. AI matching is probabilistic; report any inaccurate matches.
                      </p>
                    </div>
                  </div>

                  {searchError && (
                    <div className="mt-4 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
                      {searchError}
                    </div>
                  )}

                  <div className="mt-5 grid gap-6 md:grid-cols-2">
                    <div className="relative flex min-h-64 flex-col items-center justify-center overflow-hidden rounded-2xl border border-border bg-slate-950 p-4">
                      {cameraActive ? (
                        <>
                          <video
                            ref={videoRef}
                            className="h-64 w-full rounded-xl object-cover"
                            muted
                            playsInline
                          />
                          <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
                            <div className="h-44 w-36 rounded-full border-2 border-dashed border-sky-400/80" />
                          </div>
                        </>
                      ) : previewUrl ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img
                          src={previewUrl}
                          alt="Selfie preview"
                          className="h-64 w-full rounded-xl object-contain"
                        />
                      ) : (
                        <div className="text-center text-slate-400">
                          <ScanFace className="mx-auto h-12 w-12 text-sky-400/70" />
                          <p className="mt-2 text-xs">Camera preview or uploaded selfie appears here</p>
                        </div>
                      )}
                    </div>

                    <div className="flex flex-col justify-center space-y-3">
                      {!cameraActive ? (
                        <Button variant="secondary" onClick={startCamera}>
                          <Camera className="h-4 w-4" />
                          Open Front Camera
                        </Button>
                      ) : (
                        <Button variant="accent" onClick={captureSelfie}>
                          <Camera className="h-4 w-4" />
                          Capture Selfie
                        </Button>
                      )}

                      <label className="flex cursor-pointer items-center justify-center gap-2 rounded-xl border border-border px-4 py-2.5 text-sm font-medium hover:bg-secondary/60">
                        <Upload className="h-4 w-4" />
                        Upload Selfie From Gallery
                        <input
                          type="file"
                          accept="image/jpeg,image/png,image/webp"
                          className="hidden"
                          onChange={(e) => {
                            const f = e.target.files?.[0];
                            if (!f) return;
                            setCapturedFile(f);
                            setPreviewUrl(URL.createObjectURL(f));
                          }}
                        />
                      </label>

                      <Button
                        variant="accent"
                        size="lg"
                        disabled={!capturedFile || searching}
                        onClick={handleRunSearch}
                      >
                        {searching ? (
                          <>
                            <Loader2 className="h-4 w-4 animate-spin" />
                            Searching Event Index...
                          </>
                        ) : (
                          <>
                            <ScanFace className="h-4 w-4" />
                            Find My Photos
                          </>
                        )}
                      </Button>

                      {capturedFile && (
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => {
                            setCapturedFile(null);
                            setPreviewUrl(null);
                          }}
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                          Retake Selfie
                        </Button>
                      )}
                    </div>
                  </div>
                </Card>

                {matches !== null && (
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h3 className="font-display text-xl font-bold">
                          Matched Photographs ({matches.length})
                        </h3>
                        {purgedAt && (
                          <p className="flex items-center gap-1 text-xs text-emerald-400">
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Temporary selfie purged at {new Date(purgedAt).toLocaleTimeString()}
                          </p>
                        )}
                      </div>
                      {eventData.allow_zip_downloads && selectedIds.length > 0 && (
                        <Button variant="accent" size="sm" onClick={handleDownloadZip}>
                          <Download className="h-4 w-4" />
                          Download ZIP ({selectedIds.length})
                        </Button>
                      )}
                    </div>

                    {downloadError && (
                      <div className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-2.5 text-xs text-destructive">
                        {downloadError}
                      </div>
                    )}

                    {matches.length === 0 ? (
                      <Card className="p-8 text-center text-sm text-muted-foreground">
                        No strong matches were found in this event yet. Try retaking your selfie in brighter frontal lighting or check back once all photos finish indexing.
                      </Card>
                    ) : (
                      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
                        {matches.map((m) => {
                          const checked = selectedIds.includes(m.photo_id);
                          return (
                            <Card key={m.photo_id} className="overflow-hidden">
                              <div className="relative">
                                {/* eslint-disable-next-line @next/next/no-img-element */}
                                <img
                                  src={m.thumbnail_url}
                                  alt={m.original_filename}
                                  onClick={() =>
                                    setLightboxItem({
                                      photo_id: m.photo_id,
                                      search_result_id: m.search_result_id,
                                      original_filename: m.original_filename,
                                      preview_url: m.thumbnail_url,
                                      download_url: m.download_url,
                                      is_favorite: m.is_favorite,
                                    })
                                  }
                                  className="aspect-square w-full cursor-pointer object-cover transition-transform hover:scale-[1.02]"
                                />
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  onChange={(e) =>
                                    setSelectedIds((prev) =>
                                      e.target.checked
                                        ? [...prev, m.photo_id]
                                        : prev.filter((id) => id !== m.photo_id)
                                    )
                                  }
                                  className="absolute left-2 top-2 h-4 w-4"
                                />
                              </div>
                              <div className="flex items-center justify-between p-2.5 text-xs">
                                <Badge variant={m.confidence_label === "high" ? "success" : "secondary"}>
                                  {Math.round(m.similarity_score * 100)}% {m.confidence_label}
                                </Badge>
                                <div className="flex items-center gap-2">
                                  <button
                                    type="button"
                                    onClick={() =>
                                      favMutation.mutate({ photoId: m.photo_id, isFav: m.is_favorite })
                                    }
                                    aria-label="Favorite"
                                  >
                                    <Heart
                                      className={`h-4 w-4 ${
                                        m.is_favorite ? "fill-rose-500 text-rose-500" : "text-muted-foreground"
                                      }`}
                                    />
                                  </button>
                                  <button
                                    type="button"
                                    title="Report incorrect match"
                                    onClick={async () => {
                                      await api.post(
                                        `/api/v1/attendees/results/${m.search_result_id}/report-false-match`,
                                        { reason: "False match reported from event results" }
                                      );
                                      setMatches((prev) =>
                                        prev ? prev.filter((x) => x.photo_id !== m.photo_id) : prev
                                      );
                                    }}
                                  >
                                    <Flag className="h-3.5 w-3.5 text-muted-foreground hover:text-amber-400" />
                                  </button>
                                  {eventData.allow_downloads && (
                                    <a href={m.download_url} download={m.original_filename} target="_blank" rel="noreferrer">
                                      <Download className="h-4 w-4 text-muted-foreground hover:text-foreground" />
                                    </a>
                                  )}
                                </div>
                              </div>
                            </Card>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}

            {/* Non-Biometric Minor-Safe Album Browser */}
            {consentMode === "minor_browse" && (
              <div className="space-y-4">
                <Card className="p-5">
                  <Badge variant="warning" className="mb-2">
                    Non-Biometric Album Mode
                  </Badge>
                  <h2 className="font-display text-lg font-bold">
                    Browsing Event Gallery Without Facial Processing
                  </h2>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Biometric matching is disabled. Explore authorized event photographs directly below.
                  </p>
                </Card>

                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
                  {(nonBiometricBrowseQuery.data?.photos ?? []).map((p) => (
                    <Card key={p.photo_id} className="overflow-hidden">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={p.thumbnail_url}
                        alt={p.original_filename}
                        onClick={() =>
                          setLightboxItem({
                            photo_id: p.photo_id,
                            original_filename: p.original_filename,
                            preview_url: p.thumbnail_url,
                            download_url: p.download_url,
                            is_favorite: p.is_favorite,
                          })
                        }
                        className="aspect-square w-full cursor-pointer object-cover"
                      />
                      <div className="flex items-center justify-between p-2.5 text-xs">
                        <span className="truncate text-muted-foreground">{p.original_filename}</span>
                        {eventData.allow_downloads && (
                          <a href={p.download_url} download={p.original_filename} target="_blank" rel="noreferrer">
                            <Download className="h-4 w-4" />
                          </a>
                        )}
                      </div>
                    </Card>
                  ))}
                </div>

                {(nonBiometricBrowseQuery.data?.total ?? 0) > 60 && (
                  <div className="flex items-center justify-between pt-2 text-xs text-muted-foreground">
                    <span>
                      Page {browsePage} of{" "}
                      {Math.max(1, Math.ceil((nonBiometricBrowseQuery.data?.total ?? 0) / 60))}
                    </span>
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={browsePage <= 1}
                        onClick={() => setBrowsePage((p) => Math.max(1, p - 1))}
                      >
                        Previous
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={browsePage * 60 >= (nonBiometricBrowseQuery.data?.total ?? 0)}
                        onClick={() => setBrowsePage((p) => p + 1)}
                      >
                        Next
                      </Button>
                    </div>
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </main>

      {/* Full-Screen Photo Preview Lightbox */}
      {lightboxItem && eventData && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/90 p-4">
          <div className="relative w-full max-w-3xl space-y-3">
            <div className="flex items-center justify-between text-white">
              <span className="truncate pr-4 text-sm font-medium">{lightboxItem.original_filename}</span>
              <Button
                variant="ghost"
                size="icon"
                className="text-white"
                onClick={() => setLightboxItem(null)}
              >
                <X className="h-5 w-5" />
              </Button>
            </div>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={lightboxItem.preview_url}
              alt={lightboxItem.original_filename}
              className="max-h-[72vh] w-full rounded-2xl object-contain"
            />
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  className="border-white/20 text-white hover:bg-white/10"
                  onClick={() => {
                    favMutation.mutate({
                      photoId: lightboxItem.photo_id,
                      isFav: lightboxItem.is_favorite,
                    });
                    setLightboxItem((prev) =>
                      prev ? { ...prev, is_favorite: !prev.is_favorite } : null
                    );
                  }}
                >
                  <Heart
                    className={`h-3.5 w-3.5 ${
                      lightboxItem.is_favorite ? "fill-rose-500 text-rose-500" : ""
                    }`}
                  />
                  {lightboxItem.is_favorite ? "Favorited" : "Favorite"}
                </Button>
                {lightboxItem.search_result_id && (
                  <Button
                    variant="outline"
                    size="sm"
                    className="border-white/20 text-white hover:bg-white/10"
                    onClick={async () => {
                      await api.post(
                        `/api/v1/attendees/results/${lightboxItem.search_result_id}/report-false-match`,
                        { reason: "False match reported from preview" }
                      );
                      setMatches((prev) =>
                        prev ? prev.filter((x) => x.photo_id !== lightboxItem.photo_id) : prev
                      );
                      setLightboxItem(null);
                    }}
                  >
                    <Flag className="h-3.5 w-3.5" />
                    Report Incorrect Match
                  </Button>
                )}
              </div>
              {eventData.allow_downloads && (
                <a
                  href={lightboxItem.download_url}
                  download={lightboxItem.original_filename}
                  target="_blank"
                  rel="noreferrer"
                >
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
