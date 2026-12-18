"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  CheckCircle2,
  Copy,
  Download,
  Edit3,
  FolderPlus,
  Loader2,
  QrCode,
  RefreshCw,
  ScanFace,
  Trash2,
  UploadCloud,
  UserPlus,
  X,
  XCircle,
} from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useRef, useState } from "react";
import { AccountMenu } from "@/components/layout/account-menu";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { api, ApiClientError } from "@/lib/api";
import { formatBytes } from "@/lib/utils";

interface EventDetails {
  id: string;
  public_code: string;
  title: string;
  description: string | null;
  category: string;
  location: string | null;
  access_mode: string;
  allow_downloads: boolean;
  allow_zip_downloads: boolean;
  watermark_enabled: boolean;
  event_url: string;
  qr_url: string;
  status: string;
}

interface PhotoItem {
  id: string;
  original_filename: string;
  file_size_bytes: number;
  width: number | null;
  height: number | null;
  processing_status: string;
  processing_error: string | null;
  faces_detected_count: number;
  quality_score: number | null;
  ai_tags: string[];
  thumbnail_url: string;
  original_url: string;
}

interface UploadQueueRow {
  localId: string;
  filename: string;
  size: number;
  status: "hashing" | "uploading" | "queued_ai" | "duplicate" | "failed";
  progress: number;
  error?: string;
}

interface BatchUploadStats {
  total: number;
  hashed: number;
  uploaded: number;
  duplicates: number;
  failed: number;
  bytesTotal: number;
  bytesDone: number;
  active: boolean;
  cancelled: boolean;
}

const MAX_FILE_SIZE_BYTES = 100 * 1024 * 1024; // 100 MB per photo
const INITIATE_BATCH_SIZE = 100;
const HASH_CONCURRENCY = 4;
const UPLOAD_CONCURRENCY = 6;
const COMPLETE_FLUSH_SIZE = 10;
const MAX_VISIBLE_QUEUE_ROWS = 60;
const GALLERY_PAGE_SIZE = 60;

function resolveImageMimeType(file: File): string | null {
  const raw = (file.type || "").toLowerCase().trim();
  if (raw === "image/jpeg" || raw === "image/jpg" || raw === "image/pjpeg") return "image/jpeg";
  if (raw === "image/png" || raw === "image/x-png") return "image/png";
  if (raw === "image/webp") return "image/webp";

  const lower = file.name.toLowerCase();
  if (lower.endsWith(".jpg") || lower.endsWith(".jpeg")) return "image/jpeg";
  if (lower.endsWith(".png")) return "image/png";
  if (lower.endsWith(".webp")) return "image/webp";
  return null;
}

async function computeSha256Hex(file: File): Promise<string> {
  const buf = await file.arrayBuffer();
  const hashBuf = await crypto.subtle.digest("SHA-256", buf);
  return Array.from(new Uint8Array(hashBuf))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

async function mapWithConcurrency<T, R>(
  items: T[],
  limit: number,
  worker: (item: T, index: number) => Promise<R>
): Promise<R[]> {
  const results = new Array<R>(items.length);
  let cursor = 0;

  async function runWorker() {
    while (true) {
      const idx = cursor;
      cursor += 1;
      if (idx >= items.length) break;
      results[idx] = await worker(items[idx], idx);
    }
  }

  const workers = Array.from({ length: Math.min(limit, items.length) }, () => runWorker());
  await Promise.all(workers);
  return results;
}

export default function PhotographerEventWorkspacePage() {
  const params = useParams<{ eventId: string }>();
  const eventId = params.eventId;
  const queryClient = useQueryClient();

  const [uploadQueue, setUploadQueue] = useState<UploadQueueRow[]>([]);
  const [batchStats, setBatchStats] = useState<BatchUploadStats | null>(null);
  const [failedFiles, setFailedFiles] = useState<File[]>([]);
  const [galleryPage, setGalleryPage] = useState(1);
  const [selectedAlbumId, setSelectedAlbumId] = useState<string>("");
  const [newAlbumName, setNewAlbumName] = useState("");
  const [collabEmail, setCollabEmail] = useState("");
  const [collabRole, setCollabRole] = useState("editor");
  const [copiedCode, setCopiedCode] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [selectedPhotoIds, setSelectedPhotoIds] = useState<string[]>([]);
  const [lightboxPhoto, setLightboxPhoto] = useState<PhotoItem | null>(null);
  const [editOpen, setEditOpen] = useState(false);
  const [editTitle, setEditTitle] = useState("");
  const [editLocation, setEditLocation] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editWatermarkText, setEditWatermarkText] = useState("");

  const cancelRequestedRef = useRef(false);
  const abortControllerRef = useRef<AbortController | null>(null);

  const eventQuery = useQuery({
    queryKey: ["event-detail", eventId],
    queryFn: () => api.get<EventDetails>(`/api/v1/events/${eventId}`),
  });

  const statusQuery = useQuery({
    queryKey: ["event-proc-status", eventId],
    queryFn: () =>
      api.get<{
        total_uploaded: number;
        queued: number;
        processing: number;
        completed: number;
        failed: number;
        total_faces: number;
      }>(`/api/v1/photos/events/${eventId}/status`),
    refetchInterval: (q) => {
      const d = q.state.data;
      return d && (d.queued > 0 || d.processing > 0) ? 2000 : 10000;
    },
  });

  const photosQuery = useQuery({
    queryKey: ["event-photos", eventId, selectedAlbumId, galleryPage],
    queryFn: () =>
      api.get<{ total: number; page: number; page_size: number; photos: PhotoItem[] }>(
        `/api/v1/photos/events/${eventId}?page=${galleryPage}&page_size=${GALLERY_PAGE_SIZE}${
          selectedAlbumId ? `&album_id=${selectedAlbumId}` : ""
        }`
      ),
    refetchInterval: 5000,
  });

  const albumsQuery = useQuery({
    queryKey: ["event-albums", eventId],
    queryFn: () =>
      api.get<{ albums: Array<{ id: string; name: string }> }>(
        `/api/v1/events/${eventId}/albums`
      ),
  });

  const collabsQuery = useQuery({
    queryKey: ["event-collabs", eventId],
    queryFn: () =>
      api.get<{
        collaborators: Array<{
          id: string;
          email: string;
          role_label: string;
          permissions: string[];
        }>;
      }>(`/api/v1/events/${eventId}/collaborators`),
  });

  const pushQueueRow = useCallback((row: UploadQueueRow) => {
    setUploadQueue((prev) => {
      const idx = prev.findIndex((item) => item.localId === row.localId);
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = row;
        return next;
      }
      return [row, ...prev].slice(0, MAX_VISIBLE_QUEUE_ROWS);
    });
  }, []);

  const handleCancelUploads = useCallback(() => {
    cancelRequestedRef.current = true;
    abortControllerRef.current?.abort();
    setBatchStats((prev) => (prev ? { ...prev, active: false, cancelled: true } : prev));
  }, []);

  const processUploadFiles = useCallback(
    async (rawFiles: File[]) => {
      if (rawFiles.length === 0) return;
      setUploadError(null);
      setFailedFiles([]);
      cancelRequestedRef.current = false;
      abortControllerRef.current = new AbortController();

      const validEntries: Array<{ file: File; mime: string; localId: string }> = [];
      const rejectedNotes: string[] = [];

      rawFiles.forEach((file, idx) => {
        const mime = resolveImageMimeType(file);
        if (!mime) {
          rejectedNotes.push(`${file.name}: unsupported type`);
          return;
        }
        if (file.size <= 0 || file.size > MAX_FILE_SIZE_BYTES) {
          rejectedNotes.push(`${file.name}: exceeds 100 MB limit (${formatBytes(file.size)})`);
          return;
        }
        validEntries.push({
          file,
          mime,
          localId: `${Date.now()}-${idx}-${file.name}`,
        });
      });

      if (rejectedNotes.length > 0) {
        setUploadError(
          `Skipped ${rejectedNotes.length} file(s): ${rejectedNotes.slice(0, 3).join("; ")}${
            rejectedNotes.length > 3 ? "..." : ""
          }`
        );
      }
      if (validEntries.length === 0) return;

      const bytesTotal = validEntries.reduce((acc, entry) => acc + entry.file.size, 0);
      setBatchStats({
        total: validEntries.length,
        hashed: 0,
        uploaded: 0,
        duplicates: 0,
        failed: 0,
        bytesTotal,
        bytesDone: 0,
        active: true,
        cancelled: false,
      });

      const pendingCompleteBuffer: string[] = [];
      const flushCompleted = async (force: boolean) => {
        while (
          pendingCompleteBuffer.length >= COMPLETE_FLUSH_SIZE ||
          (force && pendingCompleteBuffer.length > 0)
        ) {
          const slice = pendingCompleteBuffer.splice(0, COMPLETE_FLUSH_SIZE);
          await api.post(`/api/v1/photos/events/${eventId}/uploads/complete`, {
            photo_ids: slice,
          });
        }
      };

      try {
        for (let start = 0; start < validEntries.length; start += INITIATE_BATCH_SIZE) {
          if (cancelRequestedRef.current) break;
          const chunk = validEntries.slice(start, start + INITIATE_BATCH_SIZE);

          chunk.slice(0, 12).forEach((entry) =>
            pushQueueRow({
              localId: entry.localId,
              filename: entry.file.name,
              size: entry.file.size,
              status: "hashing",
              progress: 10,
            })
          );

          const hashedChunk = await mapWithConcurrency(chunk, HASH_CONCURRENCY, async (entry) => {
            if (cancelRequestedRef.current) {
              return { ...entry, hash: "" };
            }
            const hash = await computeSha256Hex(entry.file);
            setBatchStats((prev) => (prev ? { ...prev, hashed: prev.hashed + 1 } : prev));
            return { ...entry, hash };
          });

          if (cancelRequestedRef.current) break;

          const initRes = await api.post<{
            items: Array<{
              filename: string;
              is_duplicate: boolean;
              photo_id?: string;
              upload?: { method: string; url: string; headers: Record<string, string> };
            }>;
          }>(`/api/v1/photos/events/${eventId}/uploads/initiate`, {
            files: hashedChunk.map((d) => ({
              filename: d.file.name,
              content_type: d.mime,
              file_size_bytes: d.file.size,
              file_hash_sha256: d.hash,
              album_id: selectedAlbumId || undefined,
            })),
          });

          await mapWithConcurrency(initRes.items, UPLOAD_CONCURRENCY, async (item, i) => {
            if (cancelRequestedRef.current) return;
            const entry = hashedChunk[i];
            if (!entry) return;

            if (item.is_duplicate || !item.upload || !item.photo_id) {
              pushQueueRow({
                localId: entry.localId,
                filename: entry.file.name,
                size: entry.file.size,
                status: "duplicate",
                progress: 100,
              });
              setBatchStats((prev) =>
                prev
                  ? {
                      ...prev,
                      duplicates: prev.duplicates + 1,
                      bytesDone: prev.bytesDone + entry.file.size,
                    }
                  : prev
              );
              return;
            }

            pushQueueRow({
              localId: entry.localId,
              filename: entry.file.name,
              size: entry.file.size,
              status: "uploading",
              progress: 40,
            });

            let lastErr: unknown = null;
            for (let attempt = 0; attempt < 2; attempt++) {
              if (cancelRequestedRef.current) return;
              try {
                const putResp = await fetch(item.upload.url, {
                  method: item.upload.method || "PUT",
                  headers: item.upload.headers,
                  body: entry.file,
                  signal: abortControllerRef.current?.signal,
                });
                if (!putResp.ok) {
                  throw new Error(`Upload failed (${putResp.status})`);
                }
                lastErr = null;
                break;
              } catch (err) {
                lastErr = err;
                if (cancelRequestedRef.current) return;
              }
            }

            if (lastErr === null) {
              pendingCompleteBuffer.push(item.photo_id);
              pushQueueRow({
                localId: entry.localId,
                filename: entry.file.name,
                size: entry.file.size,
                status: "queued_ai",
                progress: 100,
              });
              setBatchStats((prev) =>
                prev
                  ? {
                      ...prev,
                      uploaded: prev.uploaded + 1,
                      bytesDone: prev.bytesDone + entry.file.size,
                    }
                  : prev
              );
              if (pendingCompleteBuffer.length >= COMPLETE_FLUSH_SIZE) {
                await flushCompleted(false);
                queryClient.invalidateQueries({ queryKey: ["event-photos", eventId] });
                queryClient.invalidateQueries({ queryKey: ["event-proc-status", eventId] });
              }
            } else {
              const errMsg = lastErr instanceof Error ? lastErr.message : "Upload error";
              setFailedFiles((prev) => [...prev, entry.file]);
              pushQueueRow({
                localId: entry.localId,
                filename: entry.file.name,
                size: entry.file.size,
                status: "failed",
                progress: 0,
                error: errMsg,
              });
              setBatchStats((prev) => (prev ? { ...prev, failed: prev.failed + 1 } : prev));
            }
          });

          await flushCompleted(true);
          queryClient.invalidateQueries({ queryKey: ["event-photos", eventId] });
          queryClient.invalidateQueries({ queryKey: ["event-proc-status", eventId] });
        }
      } catch (err) {
        if (!cancelRequestedRef.current) {
          setUploadError(
            err instanceof ApiClientError ? err.message : "Bulk upload initiation failed."
          );
        }
      } finally {
        try {
          await flushCompleted(true);
          queryClient.invalidateQueries({ queryKey: ["event-photos", eventId] });
          queryClient.invalidateQueries({ queryKey: ["event-proc-status", eventId] });
        } catch {
          // ignore secondary flush error after main catch
        }
        setBatchStats((prev) =>
          prev ? { ...prev, active: false, cancelled: cancelRequestedRef.current } : prev
        );
      }
    },
    [eventId, pushQueueRow, queryClient, selectedAlbumId]
  );

  const handleFilesSelected = useCallback(
    async (fileList: FileList | null) => {
      if (!fileList || fileList.length === 0) return;
      await processUploadFiles(Array.from(fileList));
    },
    [processUploadFiles]
  );

  const retryMutation = useMutation({
    mutationFn: () => api.post(`/api/v1/photos/events/${eventId}/retry`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["event-proc-status", eventId] });
      queryClient.invalidateQueries({ queryKey: ["event-photos", eventId] });
    },
  });

  const reindexMutation = useMutation({
    mutationFn: async () => {
      let totalReindexed = 0;
      let loops = 0;
      while (loops < 100) {
        const res = await api.post<{
          reindexed_count: number;
          remaining_legacy_count: number;
        }>(`/api/v1/photos/events/${eventId}/reindex?limit=20`);
        totalReindexed += res.reindexed_count;
        loops += 1;
        if (res.remaining_legacy_count <= 0 || res.reindexed_count === 0) {
          break;
        }
      }
      if (totalReindexed === 0) {
        const res = await api.post<{ reindexed_count: number }>(
          `/api/v1/photos/events/${eventId}/reindex?force=true&limit=25`
        );
        totalReindexed += res.reindexed_count;
      }
      return totalReindexed;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["event-proc-status", eventId] });
      queryClient.invalidateQueries({ queryKey: ["event-photos", eventId] });
    },
  });

  const bulkDeleteMutation = useMutation({
    mutationFn: (photoIds: string[]) =>
      api.delete(`/api/v1/photos/events/${eventId}/bulk-delete`, {
        body: JSON.stringify({ photo_ids: photoIds }),
      }),
    onSuccess: () => {
      setSelectedPhotoIds([]);
      queryClient.invalidateQueries({ queryKey: ["event-photos", eventId] });
      queryClient.invalidateQueries({ queryKey: ["event-proc-status", eventId] });
    },
  });

  const createAlbumMutation = useMutation({
    mutationFn: () =>
      api.post(`/api/v1/events/${eventId}/albums`, { name: newAlbumName }),
    onSuccess: () => {
      setNewAlbumName("");
      queryClient.invalidateQueries({ queryKey: ["event-albums", eventId] });
    },
  });

  const addCollabMutation = useMutation({
    mutationFn: () =>
      api.post(`/api/v1/events/${eventId}/collaborators`, {
        email: collabEmail,
        role_label: collabRole,
      }),
    onSuccess: () => {
      setCollabEmail("");
      queryClient.invalidateQueries({ queryKey: ["event-collabs", eventId] });
    },
  });

  const updateEventMutation = useMutation({
    mutationFn: (patch: Record<string, unknown>) =>
      api.patch<EventDetails>(`/api/v1/events/${eventId}`, patch),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["event-detail", eventId] });
    },
  });

  const event = eventQuery.data;
  const proc = statusQuery.data;
  const photos = photosQuery.data?.photos ?? [];

  if (eventQuery.isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
      </div>
    );
  }

  if (!event) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center p-6 text-center">
        <h1 className="font-display text-2xl font-bold">Event not accessible</h1>
        <Link href="/photographer" className="mt-4">
          <Button variant="accent">Back to Studio Dashboard</Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background">
      <header className="sticky top-0 z-30 border-b border-border/60 bg-background/85 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <Link href="/photographer">
              <Button variant="ghost" size="sm">
                <ArrowLeft className="h-4 w-4" />
                Studio
              </Button>
            </Link>
            <div>
              <h1 className="font-display text-base font-bold sm:text-lg">{event.title}</h1>
              <div className="flex items-center gap-2 text-xs text-muted-foreground">
                <span className="font-mono text-sky-400">{event.public_code}</span>
                <span>&bull;</span>
                <span>{event.category.replace("_", " ")}</span>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <ThemeToggle />
            <AccountMenu profileHref="/photographer" />
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                navigator.clipboard.writeText(event.event_url);
                setCopiedCode(true);
                setTimeout(() => setCopiedCode(false), 2000);
              }}
            >
              <Copy className="h-3.5 w-3.5" />
              {copiedCode ? "Link Copied" : "Copy Guest Link"}
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-8 px-4 py-8 sm:px-6 lg:px-8">
        {/* Top Summary + QR + Processing Monitor */}
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="flex flex-col justify-between p-6 lg:col-span-4">
            <div className="flex items-start justify-between gap-4">
              <div>
                <Badge className="mb-2">Event Access</Badge>
                <h2 className="font-display text-lg font-bold">Venue QR &amp; Event ID</h2>
                <p className="mt-1 text-xs text-muted-foreground">
                  Share this code with attendees so they can open your event directly.
                </p>
                <div className="mt-3 rounded-xl bg-secondary/60 px-3 py-2 font-mono text-sm font-bold">
                  {event.public_code}
                </div>
              </div>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={event.qr_url}
                alt={`QR code for ${event.public_code}`}
                className="h-28 w-28 rounded-xl border border-border bg-white p-1"
              />
            </div>
            <div className="mt-4 flex gap-2">
              <a href={event.qr_url} download={`${event.public_code}-qr.png`} className="flex-1">
                <Button variant="secondary" size="sm" className="w-full">
                  <QrCode className="h-4 w-4" />
                  Download QR PNG
                </Button>
              </a>
            </div>
          </Card>

          <Card className="p-6 lg:col-span-8">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-display text-lg font-bold">Live AI Processing Pipeline</h2>
                <p className="text-xs text-muted-foreground">
                  Multi-scale YuNet + SFace deep neural face detection &amp; group-photo matching
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {(proc?.total_uploaded ?? 0) > 0 && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => reindexMutation.mutate()}
                    disabled={reindexMutation.isPending}
                  >
                    <ScanFace className="h-3.5 w-3.5" />
                    {reindexMutation.isPending ? "Re-Indexing Faces..." : "Re-Index Group Faces"}
                  </Button>
                )}
                {(proc?.failed ?? 0) > 0 && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => retryMutation.mutate()}
                    disabled={retryMutation.isPending}
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Retry Failed ({proc?.failed})
                  </Button>
                )}
              </div>
            </div>

            <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-5">
              {[
                { label: "Uploaded", val: proc?.total_uploaded ?? 0 },
                { label: "Queued", val: proc?.queued ?? 0 },
                { label: "Processing", val: proc?.processing ?? 0 },
                { label: "Indexed", val: proc?.completed ?? 0 },
                { label: "Faces Found", val: proc?.total_faces ?? 0 },
              ].map((stat) => (
                <div key={stat.label} className="rounded-xl border border-border/70 bg-background/60 p-3">
                  <div className="text-[11px] text-muted-foreground">{stat.label}</div>
                  <div className="mt-1 font-display text-2xl font-bold">{stat.val}</div>
                </div>
              ))}
            </div>
          </Card>
        </div>

        {/* Bulk Dropzone */}
        <Card className="p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="font-display text-lg font-bold">Bulk Photo Uploader</h2>
              <p className="text-xs text-muted-foreground">
                Supports JPG, JPEG, PNG, and WebP up to 100 MB each &bull; Stream 2,000&ndash;3,000+ photos with SHA-256 duplicate detection.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <label className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-xl border border-input bg-background px-3 text-xs font-medium hover:bg-muted/60">
                <FolderPlus className="h-3.5 w-3.5 text-primary" />
                Select Folder (2k&ndash;3k+)
                <input
                  type="file"
                  multiple
                  ref={(el) => {
                    if (el) el.webkitdirectory = true;
                  }}
                  accept="image/jpeg,image/png,image/webp"
                  className="hidden"
                  onChange={(e) => {
                    handleFilesSelected(e.target.files);
                    e.currentTarget.value = "";
                  }}
                />
              </label>
              <select
                value={selectedAlbumId}
                onChange={(e) => {
                  setSelectedAlbumId(e.target.value);
                  setGalleryPage(1);
                }}
                className="h-9 rounded-xl border border-input bg-background px-3 text-xs"
              >
                <option value="">Default Album</option>
                {(albumsQuery.data?.albums ?? []).map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {uploadError && (
            <div className="mb-4 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-2.5 text-xs text-destructive">
              {uploadError}
            </div>
          )}

          <label
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              handleFilesSelected(e.dataTransfer.files);
            }}
            className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-primary/40 bg-primary/5 px-6 py-12 text-center transition-colors hover:border-primary hover:bg-primary/10"
          >
            <UploadCloud className="h-10 w-10 text-primary" />
            <span className="mt-3 font-medium">
              Drag &amp; drop thousands of event photos here, or click to browse
            </span>
            <span className="mt-1 text-xs text-muted-foreground">
              2,000&ndash;3,000+ photos supported &bull; Max 100 MB per photo &bull; Automatic chunked cloud streaming
            </span>
            <input
              type="file"
              multiple
              accept="image/jpeg,image/png,image/webp"
              className="hidden"
              onChange={(e) => {
                handleFilesSelected(e.target.files);
                e.currentTarget.value = "";
              }}
            />
          </label>

          {batchStats && (
            <div className="mt-4 rounded-xl border border-border/70 bg-background/60 p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-medium">
                  {batchStats.active
                    ? `Uploading batch: ${batchStats.uploaded + batchStats.duplicates} / ${batchStats.total} processed`
                    : batchStats.cancelled
                    ? `Upload cancelled (${batchStats.uploaded} uploaded before cancel)`
                    : `Batch complete: ${batchStats.uploaded} uploaded, ${batchStats.duplicates} skipped duplicates, ${batchStats.failed} failed`}
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-muted-foreground">
                    {formatBytes(batchStats.bytesDone)} / {formatBytes(batchStats.bytesTotal)}
                  </span>
                  {batchStats.active && (
                    <Button variant="outline" size="sm" onClick={handleCancelUploads}>
                      Cancel Upload
                    </Button>
                  )}
                  {!batchStats.active && failedFiles.length > 0 && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => processUploadFiles(failedFiles)}
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      Retry Failed ({failedFiles.length})
                    </Button>
                  )}
                </div>
              </div>
              <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full bg-primary transition-all"
                  style={{
                    width: `${Math.min(
                      100,
                      Math.round(
                        ((batchStats.uploaded + batchStats.duplicates + batchStats.failed) /
                          Math.max(1, batchStats.total)) *
                          100
                      )
                    )}%`,
                  }}
                />
              </div>
            </div>
          )}

          {uploadQueue.length > 0 && (
            <div className="mt-4 max-h-56 space-y-2 overflow-y-auto">
              {uploadQueue.map((row) => (
                <div
                  key={row.localId}
                  className="flex items-center justify-between rounded-xl border border-border/60 px-3 py-2 text-xs"
                >
                  <div className="truncate pr-3">
                    <span className="font-medium">{row.filename}</span>{" "}
                    <span className="text-muted-foreground">({formatBytes(row.size)})</span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {row.status === "queued_ai" && (
                      <Badge variant="success">
                        <CheckCircle2 className="h-3 w-3" /> Uploaded &amp; Queued
                      </Badge>
                    )}
                    {row.status === "duplicate" && (
                      <Badge variant="warning">Skipped Duplicate</Badge>
                    )}
                    {row.status === "failed" && (
                      <Badge variant="outline" className="text-destructive">
                        <XCircle className="h-3 w-3" /> {row.error || "Failed"}
                      </Badge>
                    )}
                    {(row.status === "hashing" || row.status === "uploading") && (
                      <Badge variant="default">
                        <Loader2 className="h-3 w-3 animate-spin" /> {row.status}
                      </Badge>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* Gallery Grid + Albums + Collaborators */}
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-8">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-lg font-bold">
                Event Gallery ({photosQuery.data?.total ?? 0})
              </h2>
              {selectedPhotoIds.length > 0 && (
                <Button
                  variant="destructive"
                  size="sm"
                  onClick={() => bulkDeleteMutation.mutate(selectedPhotoIds)}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Delete Selected ({selectedPhotoIds.length})
                </Button>
              )}
            </div>

            {photos.length === 0 ? (
              <Card className="p-10 text-center text-sm text-muted-foreground">
                No photographs uploaded to this event yet.
              </Card>
            ) : (
              <>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
                  {photos.map((p) => {
                    const selected = selectedPhotoIds.includes(p.id);
                    return (
                      <div
                        key={p.id}
                        className={`group relative overflow-hidden rounded-xl border bg-card ${
                          selected ? "border-primary ring-2 ring-primary" : "border-border/70"
                        }`}
                      >
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={p.thumbnail_url}
                          alt={p.original_filename}
                          onClick={() => setLightboxPhoto(p)}
                          className="aspect-square w-full cursor-pointer object-cover transition-transform hover:scale-[1.02]"
                        />
                        <div className="absolute left-2 top-2">
                          <input
                            type="checkbox"
                            checked={selected}
                            onChange={(e) => {
                              setSelectedPhotoIds((prev) =>
                                e.target.checked
                                  ? [...prev, p.id]
                                  : prev.filter((id) => id !== p.id)
                              );
                            }}
                            className="h-4 w-4 rounded"
                          />
                        </div>
                        <div className="flex items-center justify-between px-2.5 py-2 text-[11px]">
                          <span className="flex items-center gap-1 text-muted-foreground">
                            <ScanFace className="h-3 w-3 text-sky-400" />
                            {p.faces_detected_count}
                          </span>
                          <span
                            className={`font-medium ${
                              p.processing_status === "completed"
                                ? "text-emerald-400"
                                : p.processing_status === "failed"
                                ? "text-destructive"
                                : "text-amber-400"
                            }`}
                          >
                            {p.processing_status}
                          </span>
                          <a href={p.original_url} target="_blank" rel="noreferrer">
                            <Download className="h-3.5 w-3.5 text-muted-foreground hover:text-foreground" />
                          </a>
                        </div>
                      </div>
                    );
                  })}
                </div>
                {(photosQuery.data?.total ?? 0) > GALLERY_PAGE_SIZE && (
                  <div className="flex items-center justify-between pt-2 text-xs text-muted-foreground">
                    <span>
                      Page {galleryPage} of{" "}
                      {Math.max(1, Math.ceil((photosQuery.data?.total ?? 0) / GALLERY_PAGE_SIZE))}
                    </span>
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={galleryPage <= 1}
                        onClick={() => setGalleryPage((p) => Math.max(1, p - 1))}
                      >
                        Previous
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={galleryPage * GALLERY_PAGE_SIZE >= (photosQuery.data?.total ?? 0)}
                        onClick={() => setGalleryPage((p) => p + 1)}
                      >
                        Next
                      </Button>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>

          <div className="space-y-6 lg:col-span-4">
            {/* Albums */}
            <Card className="p-5">
              <div className="flex items-center gap-2">
                <FolderPlus className="h-4 w-4 text-primary" />
                <h3 className="font-display text-base font-bold">Albums</h3>
              </div>
              <div className="mt-3 flex gap-2">
                <Input
                  placeholder="New album name"
                  value={newAlbumName}
                  onChange={(e) => setNewAlbumName(e.target.value)}
                  className="h-9 text-xs"
                />
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={!newAlbumName.trim()}
                  onClick={() => createAlbumMutation.mutate()}
                >
                  Add
                </Button>
              </div>
              <ul className="mt-3 space-y-1.5 text-xs">
                {(albumsQuery.data?.albums ?? []).map((a) => (
                  <li
                    key={a.id}
                    className="flex items-center justify-between rounded-lg border border-border/50 px-3 py-2"
                  >
                    <span>{a.name}</span>
                  </li>
                ))}
              </ul>
            </Card>

            {/* Collaborators */}
            <Card className="p-5">
              <div className="flex items-center gap-2">
                <UserPlus className="h-4 w-4 text-sky-400" />
                <h3 className="font-display text-base font-bold">Team Collaborators</h3>
              </div>
              <div className="mt-3 space-y-2">
                <Input
                  type="email"
                  placeholder="assistant@studio.com"
                  value={collabEmail}
                  onChange={(e) => setCollabEmail(e.target.value)}
                  className="h-9 text-xs"
                />
                <div className="flex gap-2">
                  <select
                    value={collabRole}
                    onChange={(e) => setCollabRole(e.target.value)}
                    className="h-9 flex-1 rounded-xl border border-input bg-background px-2 text-xs"
                  >
                    <option value="co_owner">Co-Owner</option>
                    <option value="editor">Editor</option>
                    <option value="uploader">Uploader</option>
                    <option value="viewer">Viewer</option>
                  </select>
                  <Button
                    size="sm"
                    variant="accent"
                    disabled={!collabEmail.trim()}
                    onClick={() => addCollabMutation.mutate()}
                  >
                    Invite
                  </Button>
                </div>
              </div>
              <ul className="mt-3 space-y-1.5 text-xs">
                {(collabsQuery.data?.collaborators ?? []).map((c) => (
                  <li
                    key={c.id}
                    className="flex items-center justify-between rounded-lg border border-border/50 px-3 py-2"
                  >
                    <span className="truncate">{c.email}</span>
                    <Badge variant="secondary">{c.role_label}</Badge>
                  </li>
                ))}
              </ul>
            </Card>

            {/* Event Settings */}
            <Card className="p-5">
              <h3 className="font-display text-base font-bold">Delivery &amp; Access Controls</h3>
              <div className="mt-3 space-y-2.5 text-xs">
                <label className="flex items-center justify-between rounded-lg border border-border/50 px-3 py-2">
                  <span>Allow single downloads</span>
                  <input
                    type="checkbox"
                    checked={event.allow_downloads}
                    onChange={(e) =>
                      updateEventMutation.mutate({ allow_downloads: e.target.checked })
                    }
                  />
                </label>
                <label className="flex items-center justify-between rounded-lg border border-border/50 px-3 py-2">
                  <span>Allow batch ZIP downloads</span>
                  <input
                    type="checkbox"
                    checked={event.allow_zip_downloads}
                    onChange={(e) =>
                      updateEventMutation.mutate({ allow_zip_downloads: e.target.checked })
                    }
                  />
                </label>
                <label className="flex items-center justify-between rounded-lg border border-border/50 px-3 py-2">
                  <span>Watermark attendee downloads</span>
                  <input
                    type="checkbox"
                    checked={event.watermark_enabled}
                    onChange={(e) =>
                      updateEventMutation.mutate({ watermark_enabled: e.target.checked })
                    }
                  />
                </label>
                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <span className="text-muted-foreground">Status: {event.status}</span>
                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        setEditTitle(event.title);
                        setEditLocation(event.location ?? "");
                        setEditDescription(event.description ?? "");
                        setEditWatermarkText("");
                        setEditOpen(true);
                      }}
                    >
                      <Edit3 className="h-3.5 w-3.5" />
                      Edit Details
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        updateEventMutation.mutate({
                          status: event.status === "archived" ? "active" : "archived",
                        })
                      }
                    >
                      {event.status === "archived" ? "Reactivate Event" : "Archive Event"}
                    </Button>
                  </div>
                </div>
              </div>
            </Card>
          </div>
        </div>
      </main>

      {lightboxPhoto && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/90 p-4">
          <div className="relative w-full max-w-4xl space-y-3">
            <div className="flex items-center justify-between text-white">
              <div className="truncate pr-4 text-sm font-medium">
                {lightboxPhoto.original_filename} &bull; {lightboxPhoto.faces_detected_count} face(s)
              </div>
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
              src={lightboxPhoto.original_url || lightboxPhoto.thumbnail_url}
              alt={lightboxPhoto.original_filename}
              className="max-h-[75vh] w-full rounded-2xl object-contain"
            />
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-300">
              <div className="flex flex-wrap items-center gap-2">
                <span>Status: {lightboxPhoto.processing_status}</span>
                {lightboxPhoto.quality_score !== null && (
                  <span>&bull; Quality: {Math.round(lightboxPhoto.quality_score * 100)}%</span>
                )}
                {lightboxPhoto.ai_tags.map((t) => (
                  <Badge key={t} variant="secondary">
                    {t}
                  </Badge>
                ))}
              </div>
              <a
                href={lightboxPhoto.original_url}
                download={lightboxPhoto.original_filename}
                target="_blank"
                rel="noreferrer"
              >
                <Button variant="accent" size="sm">
                  <Download className="h-4 w-4" />
                  Download Original
                </Button>
              </a>
            </div>
          </div>
        </div>
      )}

      {editOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <Card className="w-full max-w-md space-y-4 p-6">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-lg font-bold">Edit Event Details</h2>
              <Button variant="ghost" size="icon" onClick={() => setEditOpen(false)}>
                <X className="h-4 w-4" />
              </Button>
            </div>
            <div className="space-y-3 text-xs">
              <div>
                <label className="mb-1 block font-medium">Event Name</label>
                <Input value={editTitle} onChange={(e) => setEditTitle(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block font-medium">Location</label>
                <Input value={editLocation} onChange={(e) => setEditLocation(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block font-medium">Description</label>
                <Input value={editDescription} onChange={(e) => setEditDescription(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block font-medium">Watermark Text Override (Optional)</label>
                <Input
                  placeholder="Overrides default studio watermark"
                  value={editWatermarkText}
                  onChange={(e) => setEditWatermarkText(e.target.value)}
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="ghost" size="sm" onClick={() => setEditOpen(false)}>
                Cancel
              </Button>
              <Button
                variant="accent"
                size="sm"
                disabled={updateEventMutation.isPending || editTitle.trim().length < 2}
                onClick={async () => {
                  await updateEventMutation.mutateAsync({
                    title: editTitle.trim(),
                    location: editLocation.trim() || undefined,
                    description: editDescription.trim() || undefined,
                    watermark_text_override: editWatermarkText.trim() || undefined,
                  });
                  setEditOpen(false);
                }}
              >
                {updateEventMutation.isPending ? "Saving..." : "Save Changes"}
              </Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
