# MOMENTRA AI — System Architecture

## 1. Service Topology

- **Frontend (`apps/web`)**: Next.js 15 App Router, React 19, TypeScript, Tailwind CSS, TanStack Query. Hosted on Vercel or containerized Node.js.
- **Backend API (`apps/api`)**: FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic. Serves REST APIs under `/api/v1`, enforces RBAC and event isolation, issues presigned storage URLs, and dispatches background jobs.
- **AI & Background Worker (`apps/worker`)**: Celery worker consuming Redis queues to validate images, extract EXIF, generate 640px JPEG thumbnails, detect faces, score quality, and index 512-D embeddings.
- **Primary Database**: PostgreSQL 16+ with `pgvector` extension (`Vector(512)` cosine similarity queries). Local development supports persistent SQLite fallback when `DATABASE_URL` is not pointed at PostgreSQL yet.
- **Object Storage**: AWS S3 / Cloudflare R2 / MinIO via `boto3` presigned PUT/GET URLs, with signed local persistent storage fallback (`STORAGE_PROVIDER=local`).

## 2. Database Schema (24 Normalized Tables)

Core tables in `apps/api/app/models/`:
`users`, `photographer_profiles`, `otp_verifications`, `user_sessions`, `events`, `event_collaborators`, `event_permissions`, `albums`, `event_memberships`, `photos`, `favorites`, `downloads`, `face_records`, `face_embeddings`, `consent_records`, `search_sessions`, `search_results`, `data_deletion_requests`, `subscription_plans`, `subscriptions`, `payments`, `notifications`, `activity_logs`, `support_requests`.

## 3. Event-Level Isolation

- Every `Photo`, `FaceRecord`, `FaceEmbedding`, `SearchSession`, and `SearchResult` carries a foreign-keyed `event_id`.
- Attendee vector similarity queries filter strictly with `WHERE event_id = :confirmed_event_id`.
- Photographer routes verify ownership (`event.owner_id == user.id`) or explicit `EventCollaborator` + `EventPermission` records.
